# SPDX-License-Identifier: GPL-3.0-or-later
"""SimBlend Controller: MicroPython and Arduino programs for the boards of SimBlend.

A program runs beside Blender, never in it, and only after someone pressed Run for exactly this code on this computer.
So a file from somebody else can hold programs, but they stay still until then.
"""
import hashlib
import json
import os
import re
import time

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, PointerProperty, StringProperty

from . import compiler, editor, lint, pinjobs, runner, sketch

KEY = "flow_controller"
LANGUAGES = (('ARDUINO', "Arduino C++", "A sketch with setup() and loop(), compiled on this computer"),
             ('MICROPYTHON', "MicroPython", "A Python program with machine.Pin, ADC, PWM and timers"))
STARTERS = {
    'ARDUINO': '''// Blinks a light and tells what pin A0 measures
const int LIGHT = {led};

void setup() {{
  pinMode(LIGHT, OUTPUT);
  Serial.begin(9600);
}}

void loop() {{
  digitalWrite(LIGHT, HIGH);
  delay(500);
  digitalWrite(LIGHT, LOW);
  delay(500);
  Serial.print("{analog} reads ");
  Serial.println(analogRead({analog_c}));
}}
''',
    'MICROPYTHON': '''# Blinks a light and tells what pin {analog} measures
from machine import ADC, Pin
import time

light = Pin({led}, Pin.OUT)
knob = ADC(Pin({analog_py}))

while True:
    light.on()
    time.sleep(0.5)
    light.off()
    time.sleep(0.5)
    print("{analog} reads", knob.read_u16())
'''}
AVR = {'UNO', 'NANO', 'MEGA'}
_trusted, _files, _lints, _state = set(), {}, {}, {'folder': "", 'command': None, 'looked': 0.0, 'scroll': {}, 'most': {}, 'said': {}, 'seen': None, 'tab': 'CODE', 'quiet': False, 'old': True, 'rules': {}}


def api():
    return getattr(bpy.types.WindowManager, 'flow_api', None)


def prefs():
    core = api()
    return core.settings(KEY) if core else None


def folder(name=""):
    """A folder of our own that stays when SimBlend is updated."""
    if not _state['folder']:
        _state['folder'] = api().folder(KEY)
    path = os.path.join(_state['folder'], name) if name else _state['folder']
    os.makedirs(path, exist_ok=True)
    return path


# ---- what may run

def digest(language, code):
    return hashlib.sha256(f"{language}\0{code}".encode()).hexdigest()


def _load_trust():
    _trusted.clear()
    try:
        with open(os.path.join(folder(), "allowed.json"), encoding="utf-8") as file:
            _trusted.update(x for x in json.load(file) if isinstance(x, str))
    except (OSError, ValueError):
        pass


def allow(language, code):
    """The user has said that this code may run on this computer."""
    _trusted.add(digest(language, code))
    try:
        with open(os.path.join(folder(), "allowed.json"), "w", encoding="utf-8") as file:
            json.dump(sorted(_trusted), file)
    except OSError as err:
        print("SimBlend Controller could not note what may run:", err)


# ---- the program of a board

def _tell(self, _context):
    redraw()


def _retyped(_self, context):
    """Somebody changed a text or its time by hand."""
    if not _state['quiet'] and api():
        api().live.redo(context.scene, 0)


class FlowTyped(bpy.types.PropertyGroup):
    when: FloatProperty(name="At", min=0.0, precision=2, subtype='TIME_ABSOLUTE', unit='TIME_ABSOLUTE', update=_retyped, description="Simulated seconds since the start")
    text: StringProperty(name="Text", update=_retyped, description="What Serial gets. \\n stands for the Enter key")
    once: BoolProperty(description="Typed during an endless run, so Restart forgets it")


class FlowProgram(bpy.types.PropertyGroup):
    language: EnumProperty(name="Language", items=LANGUAGES, default='ARDUINO', update=_tell)
    sketch: PointerProperty(name="Sketch", type=bpy.types.Text)
    script: PointerProperty(name="Script", type=bpy.types.Text)
    typed: CollectionProperty(type=FlowTyped)
    # What is on the board now. The texts are what is being written
    runs: EnumProperty(items=LANGUAGES, default='ARDUINO')
    code: StringProperty()
    made: StringProperty()      # digest of the program that its pin rules made, so that an untouched one follows a change of the rules


def text_of(obj, language=None, make=False):
    """The text that the user edits."""
    p = obj.flow_program
    key = "sketch" if (language or p.language) == 'ARDUINO' else "script"
    text = getattr(p, key)
    if text is None and make:
        text = bpy.data.texts.new(f"{obj.name}.{'ino' if key == 'sketch' else 'py'}")
        setattr(p, key, text)
    return text


def draft(obj):
    text = text_of(obj)
    return text.as_string() if text else ""


def starter(obj, language):
    """A program to begin with, for the pins of this very board: what its pin rules say, or else one that blinks."""
    core = api()
    return pinjobs.write(core, obj, language, obj.flow_bench.board in AVR) or _blinks(core, obj, language)


def _blinks(core, obj, language):
    board = core.boards.BOARDS[obj.flow_bench.board]
    led = core.boards.pin_of(obj.flow_bench.board, board.led) if board.led else None
    led = led or next(p for p in board.pins if p.gpio is not None and 'D' in p.caps and not set('SF') & set(p.caps))
    analog = next(p for p in board.pins if 'A' in p.caps and 'F' not in p.caps)
    avr = obj.flow_bench.board in AVR
    label = analog.label if avr or analog.label.startswith("A") else f"pin {analog.gpio}"
    return STARTERS[language].format(led=led.gpio, analog=label, analog_c=analog.label if avr or analog.label == "A0" else analog.gpio,
                                     analog_py=f'"{analog.label}"' if avr or analog.label == "A0" else analog.gpio)


def ours(obj):
    """Whether the program on the board is the one that its pin rules make. We wrote it ourselves, so it may run, and the rules can stand in for it."""
    p = obj.flow_program
    return bool(p.code) and p.code == pinjobs.write(api(), obj, p.runs, obj.flow_bench.board in AVR)


def may_run(obj):
    return digest(obj.flow_program.runs, obj.flow_program.code) in _trusted or ours(obj)


def follow(obj):
    """Write the program again after a pin rule was changed, as long as nobody has edited it."""
    p = obj.flow_program
    if obj.flow_bench.brain != KEY or not p.made or ours(obj) or p.made != digest(p.runs, p.code) or p.language != p.runs or draft(obj) != p.code:
        return
    code = pinjobs.write(api(), obj, p.runs, obj.flow_bench.board in AVR)
    if code:
        text_of(obj).from_string(code)
        upload(obj, False)


class StandIn:
    """Follows the pin rules while the program that says the same is compiled, or has no compiler."""

    def __init__(self, obj, board):
        self.rules, self.linked = api().brain.Rules(obj.flow_bench.pins, board.logic), None

    def think(self, clock, read):
        self.rules.linked = self.linked
        return self.rules.think(clock, read)


def upload(obj, trust=True):
    """Put the text on the board. trust: the user asked for it with a click of their own."""
    p, code = obj.flow_program, draft(obj)
    if trust:
        allow(p.language, code)
    runner.forget(digest(p.language, code))
    p.runs, p.code = p.language, code
    p.made = digest(p.runs, code) if ours(obj) else ""
    if obj.flow_bench.brain != KEY:
        obj.flow_bench.brain = KEY
    _state['scroll'].pop(('SAID', obj.name), None)
    redraw()


def send(scene, obj, text):
    """Give the program a line of text at this moment."""
    core = api()
    row = obj.flow_program.typed.add()
    _state['quiet'] = True
    row.text, row.once = text.replace("\n", "\\n") + "\\n", scene.flow_net.run_length == 'ENDLESS'
    row.when = core.live.seconds(scene) + 1e-4
    rows = sorted(((r.when, r.text, r.once) for r in obj.flow_program.typed), key=lambda r: r[0])
    _state['quiet'] = True
    for r, (when, words, once) in zip(obj.flow_program.typed, rows):
        r.when, r.text, r.once = when, words, once
    _state['quiet'] = False
    core.live.redo(scene)
    redraw()


def _typed(obj):
    return [(r.when, r.text.replace("\\n", "\n")) for r in sorted(obj.flow_program.typed, key=lambda r: r.when)]


def command():
    """The compiler to use, looked up again every few seconds."""
    if time.monotonic() - _state['looked'] > 5 or _state['command'] is None and not compiler.now['busy'] and time.monotonic() - _state['looked'] > 1:
        own = prefs()
        _state.update(looked=time.monotonic(), command=sketch.find(bpy.path.abspath(own.compiler) if own and own.compiler else "", folder("compiler")))
    return _state['command']


def _facts(obj):
    """{number of a GPIO: (caps, [labels])} of a board."""
    out = {}
    for pin in api().boards.BOARDS[obj.flow_bench.board].pins:
        if pin.gpio is not None:
            out.setdefault(pin.gpio, (pin.caps, []))[1].append(pin.label)
    return out


class Maker:
    """What SimBlend asks of an add-on that runs boards. API.md of SimBlend describes it."""

    label, text = "Program", "MicroPython or Arduino C++ code"
    languages = {'arduino': 'ARDUINO', 'micropython': 'MICROPYTHON'}

    # ---- running

    def _built(self, obj):
        """The compiled sketch, which may not be ready yet, or None where nothing is to be compiled."""
        p, how = obj.flow_program, command()
        if p.runs != 'ARDUINO' or how is None or not may_run(obj) or lint.quick('ARDUINO', p.code):
            return None
        return sketch.build(p.code, obj.flow_bench.board, how, folder("built"))

    def key(self, obj):
        p = obj.flow_program
        mark = digest(p.runs, p.code)
        built = self._built(obj)
        return mark, obj.flow_bench.board, may_run(obj), built.ready if built else command() is None and p.runs == 'ARDUINO', \
            tuple(_typed(obj))

    def restart(self, obj):
        rows = obj.flow_program.typed
        for k in reversed(range(len(rows))):
            if rows[k].once:
                rows.remove(k)

    def prepare(self, obj):
        """Wait until the program can run."""
        built = self._built(obj)
        if built:
            built.done.wait(300)

    def make(self, obj, board):
        brain = self._make(obj, board)
        brain.typed = _typed(obj)
        if ours(obj) and isinstance(brain, runner.Program):
            brain.rules = api().brain.Rules(obj.flow_bench.pins, board.logic)
        return brain

    def _make(self, obj, board):
        p, mark, place = obj.flow_program, digest(obj.flow_program.runs, obj.flow_program.code), obj.flow_bench.board
        if not p.code.strip():
            return runner.Waiting("has no program yet. Write one and press Run")
        if not may_run(obj):
            return runner.Waiting("has a program that waits for you. Look at it, then press Allow and Run")
        wrong = [row for row in lint.quick(p.runs, p.code) if row[1] == "error"] if p.runs == 'ARDUINO' else []
        if wrong:
            return runner.Waiting(f"has a mistake in line {wrong[0][0]} of its program: {wrong[0][2]}", True)
        facts = _facts(obj)
        pins = {label: n for n, (_caps, labels) in facts.items() for label in labels}
        if p.runs == 'ARDUINO':
            built = self._built(obj)
            if (built is None or not built.path) and ours(obj):
                return StandIn(obj, board)
            if built is None:
                return runner.Waiting("needs a C++ compiler for its sketch. Press Get a Compiler beside the program")
            if not built.ready:
                return runner.Waiting("is waiting for its sketch to be compiled")
            if not built.path:
                row = next((r for r in built.found if r[1] == "error"), None)
                return runner.Waiting(f"has a mistake in line {row[0]} of its program: {row[2]}" if row else built.text, True)
            how = [built.path, f"{board.logic:g}", str(int(place in AVR)), *(f"{n}:{caps}" for n, (caps, _labels) in facts.items())]
            return runner.Program((mark, place), how, pins)
        python = runner.python()
        if python is None:
            return runner.Waiting("can't run Python, because the one that comes with Blender was not found", True)
        path = os.path.join(folder("built"), f"{mark[:24]}.py")
        if not os.path.isfile(path):
            with open(path, "w", encoding="utf-8", newline="\n") as file:
                file.write(p.code)
        told = json.dumps(dict(path=path, name="main.py", logic=board.logic, chip=board.chip, led=board.led and pins.get(board.led), pwm=board.pwm,
                               pins=[[n, caps, labels] for n, (caps, labels) in facts.items()]))
        notes = [(False, "runs MicroPython here, but the real board has too little memory for it. An ESP board can do both")] if place in AVR else []
        return runner.Program((mark, place), [python, "-s", "-E", "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)), "micropython", "_board.py"), told],
                              pins, notes)

    # ---- ready-made circuits

    def adopt(self, obj):
        """Put the program on a board that does what its pin rules say, so what its code shows is what it runs."""
        if obj.flow_bench.brain:
            if obj.flow_bench.brain == KEY:
                _heal(obj)
                follow(obj)
            return
        if not pinjobs.has_jobs(api(), obj):
            return
        p = obj.flow_program
        text_of(obj, make=True).from_string(starter(obj, p.language))
        upload(obj, False)

    def follows(self, obj):
        """Whether the program is the one that the pin rules make, so that both can be shown and changed."""
        return ours(obj)

    # ---- descriptions

    def problems(self, row, _board):
        language = self.languages.get(row['language'])
        typed = row.get('typed', [])
        if not isinstance(typed, list) or not all(isinstance(r, (list, tuple)) and len(r) == 2 and isinstance(r[0], (int, float))
                                                  and r[0] >= 0 and isinstance(r[1], str) for r in typed):
            return ['"typed" has to be a list of [seconds, text]']
        return [f"line {line}: {text}" for line, kind, text in lint.quick(language, row['code']) if kind == "error"]

    def write(self, obj, row):
        """Put a program from a description on a board. It does not run before the user allows it."""
        p = obj.flow_program
        p.language = self.languages[row['language']]
        text_of(obj, make=True).from_string(row['code'])
        p.runs, p.code = p.language, row['code']
        p.made = digest(p.runs, p.code) if ours(obj) else ""
        p.typed.clear()
        for when, text in row.get('typed', ()):
            new = p.typed.add()
            new.when, new.text = when, text.replace("\n", "\\n")
        self._to_file(obj)
        redraw()

    def read(self, obj):
        p = obj.flow_program
        out = {'language': next(k for k, v in self.languages.items() if v == p.runs), 'code': p.code}
        typed = [[round(when, 4), text] for when, text in _typed(obj)]
        return {**out, 'typed': typed} if typed else out

    def allowed(self, obj):
        return may_run(obj)

    def permit(self, obj):
        """The user allowed the program that is on the board, on a question of another add-on."""
        p = obj.flow_program
        allow(p.runs, p.code)
        runner.forget(digest(p.runs, p.code))
        redraw()

    def ready(self, obj):
        """Whether the program is done compiling, or has nothing to wait for."""
        built = self._built(obj)
        return built is None or built.ready

    @staticmethod
    def _to_file(obj):
        path = _files.get(obj.name)
        if path and path == _path(obj):
            editor.save(path, draft(obj))

    # ---- what the user sees

    def open(self, _context, obj):
        fresh = text_of(obj) is None
        if fresh:
            text_of(obj, make=True).from_string(obj.flow_program.code or starter(obj, obj.flow_program.language))
        if obj.flow_bench.brain != KEY:
            obj.flow_bench.brain = KEY
            if fresh and not obj.flow_program.code:     # the starter is our own, so it may run
                upload(obj, pinjobs.write(api(), obj, obj.flow_program.language, obj.flow_bench.board in AVR) is None)

    def draw(self, layout, _context, obj):
        col = layout.column(align=True)
        col.prop(obj.flow_program, "language", text="Language")
        row = layout.row(align=True)
        for idname, icon in (("flow_controller.run", 'PLAY'), ("flow_controller.edit", 'TEXT'), ("flow_controller.external", 'FILE_SCRIPT')):
            row.operator(idname, icon=icon).name = obj.name
        if len(obj.flow_program.typed):
            col = layout.column(align=True)
            col.label(text="Text sent to it")
            for k, entry in enumerate(obj.flow_program.typed):
                row = col.row(align=True)
                row.prop(entry, "when", text="")
                row.prop(entry, "text", text="")
                op = row.operator("flow_controller.typed", text="", icon='X')
                op.name, op.index = obj.name, k
        op = layout.operator("flow_controller.typed", text="Add Text at a Time", icon='ADD')
        op.name, op.index = obj.name, -1

    def panel(self, pen, box, ui, scene, obj, pick):
        from . import panel
        return panel.draw(pen, box, ui, scene, obj, pick)

    def scroll(self, obj, move, spot, _ui):
        what = 'SAID' if spot[1] < _state['said'].get(obj.name, 0) else 'CODE'
        now = _state['scroll'].get((what, obj.name), 0.0)
        # The code moves from its top, and what was printed from its end
        _state['scroll'][what, obj.name] = min(max(now + (move if what == 'CODE' else -move), 0.0), _state['most'].get((what, obj.name), 0.0))
        redraw()

    def click(self, _context, obj, what):
        action, value = what
        if action == 'LANGUAGE':
            obj.flow_program.language = value
            if text_of(obj) is None:
                text_of(obj, make=True).from_string(starter(obj, value))
        elif action == 'RUN':
            bpy.ops.flow_controller.run('EXEC_DEFAULT', True, name=obj.name)
        elif action == 'EDIT':
            bpy.ops.flow_controller.edit('INVOKE_DEFAULT', name=obj.name, line=value or 0)
        elif action == 'FILE':
            bpy.ops.flow_controller.external('INVOKE_DEFAULT', name=obj.name)
        elif action == 'TYPE':
            name = obj.name
            api().field.begin(('SERIAL', name), lambda text: send(bpy.context.scene, bpy.context.scene.objects[name], text))
        elif action == 'TAB':
            _state['tab'] = value
        elif action == 'GET':
            bpy.ops.flow_controller.compiler('INVOKE_DEFAULT')
        redraw()


maker = Maker()


# ---- mistakes in what is being written

def mistakes(obj):
    """[(line, kind, message)] of the text as it is now. A compiler has a look too, a moment after the last change."""
    language, code = obj.flow_program.language, draft(obj)
    if not code.strip():
        return []
    found = lint.quick(language, code)
    if language != 'ARDUINO' or any(kind == "error" for _line, kind, _text in found):
        return found
    row = _lints.get(obj.name)
    if row is None or row['code'] != code or row['board'] != obj.flow_bench.board:
        old = row['found'] if row else []
        _lints[obj.name] = dict(code=code, board=obj.flow_bench.board, at=time.monotonic(), found=old, work=None, done=False)
        return old
    return row['found']


def _lint_step():
    """Start and collect the compiler's look at texts that changed."""
    how = command()
    for name, row in list(_lints.items()):
        if row['done'] or how is None:
            continue
        if row['work'] is None:
            if time.monotonic() - row['at'] > 0.7:
                row['work'] = sketch.inspect(row['code'], row['board'], how, folder("built"))
        elif row['work'].ready:
            row.update(found=row['work'].found, done=True)
            redraw()


# ---- buttons

def _board(context, name):
    obj = context.scene.objects.get(name)
    return obj if obj and obj.flow_bench.kind == 'CONTROLLER' else None


class OnBoard:
    name: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return api() is not None and context.mode == 'OBJECT'


class FLOWC_OT_run(OnBoard, bpy.types.Operator):
    bl_idname = "flow_controller.run"
    bl_label = "Run"
    bl_description = "Put this program on the board and start it. It runs on this computer, so look at code from others first"
    bl_options = {'UNDO'}

    def execute(self, context):
        obj = _board(context, self.name)
        if obj is None:
            return {'CANCELLED'}
        if text_of(obj) is None:
            maker.open(context, obj)
        sketch.forget()
        upload(obj)
        maker._to_file(obj)
        return {'FINISHED'}


class FLOWC_OT_typed(OnBoard, bpy.types.Operator):
    bl_idname = "flow_controller.typed"
    bl_label = "Text for the Program"
    bl_description = "Add or remove a text that Serial gets at a moment of the run"
    bl_options = {'UNDO', 'INTERNAL'}
    index: bpy.props.IntProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        obj = _board(context, self.name)
        if obj is None:
            return {'CANCELLED'}
        rows = obj.flow_program.typed
        if self.index < 0:
            row = rows.add()
            row.when, row.text = round(api().live.seconds(context.scene), 2), "hello\\n"
        else:
            rows.remove(self.index)
            api().live.redo(context.scene, 0)
        redraw()
        return {'FINISHED'}


class FLOWC_OT_edit(OnBoard, bpy.types.Operator):
    bl_idname = "flow_controller.edit"
    bl_label = "Edit Here"
    bl_description = "Write the program in a window of Blender"
    bl_options = {'INTERNAL'}
    line: bpy.props.IntProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        obj = _board(context, self.name)
        if obj is None:
            return {'CANCELLED'}
        maker.open(context, obj)
        text = text_of(obj, make=True)
        area = next((a for w in context.window_manager.windows for a in w.screen.areas if a.type == 'TEXT_EDITOR'), None)
        if area is None:
            before = {w.as_pointer() for w in context.window_manager.windows}
            bpy.ops.wm.window_new()
            window = next((w for w in context.window_manager.windows if w.as_pointer() not in before), None)
            if window is None:
                return {'CANCELLED'}
            area = window.screen.areas[0]
            area.type = 'TEXT_EDITOR'
        space = area.spaces.active
        space.text = text
        space.show_line_numbers = space.show_syntax_highlight = space.show_line_highlight = True
        space.show_region_ui = True
        text.cursor_set(max(self.line - 1, 0))
        space.top = max(self.line - 12, 0)
        return {'FINISHED'}


def _path(obj):
    blend = re.sub(r"\W+", "_", os.path.splitext(os.path.basename(bpy.data.filepath))[0]) or "unsaved"
    return editor.path_for(os.path.join(folder("programs"), blend), obj.name, obj.flow_program.language)


class FLOWC_OT_external(OnBoard, bpy.types.Operator):
    bl_idname = "flow_controller.external"
    bl_label = "Open in Editor"
    bl_description = "Open the program in VS Code or another editor. Each time that you save it there, it goes on the board and runs"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        obj = _board(context, self.name)
        if obj is None:
            return {'CANCELLED'}
        maker.open(context, obj)
        own, path = prefs(), _path(obj)
        try:
            editor.write(path, draft(obj), obj.flow_program.language, obj.flow_bench.board)
            editor.start(path, bpy.path.abspath(own.editor) if own and own.editor else "")
        except OSError as err:
            self.report({'ERROR'}, f"No editor could be opened: {err}. The file is {path}")
            return {'CANCELLED'}
        _files[obj.name] = path
        self.report({'INFO'}, f"Saving {os.path.basename(path)} in your editor runs it here")
        return {'FINISHED'}


class FLOWC_OT_compiler(bpy.types.Operator):
    bl_idname = "flow_controller.compiler"
    bl_label = "Get a Compiler"
    bl_description = "Download Zig, a free C++ compiler, from the Python package index. About 100 MB, kept in a folder of this extension"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, _context):
        if not bpy.app.online_access:
            cls.poll_message_set("Turn on Allow Online Access in Preferences, System first")
            return False
        return not compiler.now['busy']

    def execute(self, _context):
        compiler.fetch(folder())
        return {'FINISHED'}


class FLOWC_PT_text(bpy.types.Panel):
    bl_label = "SimBlend Controller"
    bl_idname = "FLOWC_PT_text"
    bl_space_type = 'TEXT_EDITOR'
    bl_region_type = 'UI'
    bl_category = "SimBlend"

    @classmethod
    def poll(cls, context):
        return owner(context) is not None

    def draw(self, context):
        obj, layout = owner(context), self.layout
        layout.label(text=obj.name, icon='MESH_GRID')
        row = layout.row()
        row.scale_y = 1.5
        row.operator("flow_controller.run", icon='PLAY').name = obj.name
        layout.operator("flow_controller.external", icon='FILE_SCRIPT').name = obj.name
        found = mistakes(obj)
        if not found:
            layout.label(text="No mistakes found", icon='CHECKMARK')
        for line, kind, text in found[:12]:
            op = layout.operator("flow_controller.edit", text=f"{line}: {text}", icon='CANCEL' if kind == "error" else 'ERROR', emboss=False)
            op.name, op.line = obj.name, line


def owner(context):
    """The board whose program a text editor shows."""
    text = getattr(context.space_data, 'text', None)
    if text is None or api() is None:
        return None
    for obj in context.scene.objects:
        if obj.type == 'MESH' and obj.flow_bench.kind == 'CONTROLLER' and text in (obj.flow_program.sketch, obj.flow_program.script):
            if text_of(obj) != text:
                continue
            return obj
    return None


class Settings(bpy.types.PropertyGroup):
    editor: StringProperty(name="Editor", subtype='FILE_PATH', description="The program to write code in. Empty looks for VS Code, then takes what opens such files")
    compiler: StringProperty(name="C++ Compiler", subtype='FILE_PATH', description="A g++, clang++ or zig. Empty looks for one")
    autorun: BoolProperty(name="Run When Saved Elsewhere", default=True, description="What you save in your own editor goes on the board at once")

    def page(self):
        """What the Sim Config tab shows."""
        how, busy = command(), compiler.now['busy']
        out = [('TITLE', "Editor"), ('SET', "editor"), ('TEXT', f"Uses {editor.find(self.editor) or 'what your computer opens such files with'}"), ('SET', "autorun"),
               ('TITLE', "Compiler for Arduino Sketches"), ('SET', "compiler"),
               ('GOOD', f"Uses {how[0]}") if how else ('WARN', "No C++ compiler found, so Arduino sketches can't run yet. MicroPython works without one.")]
        if compiler.now['text']:
            out.append(('TEXT', compiler.now['text'] + (f" {100 * compiler.now['share']:.0f}%" if busy else "")))
        if how is None and not busy:
            out.append(('BUTTON', "Get a Compiler", "flow_controller.compiler", {}))
        return out + [('TITLE', "Allowed Programs"), ('TEXT', f"{len(_trusted)} programs are allowed to run on this computer."),
                      ('BUTTON', "Forget Them", "flow_controller.distrust", {}, "Every program needs a click on Run again")]


class FLOWC_OT_distrust(bpy.types.Operator):
    bl_idname = "flow_controller.distrust"
    bl_label = "Forget Them"
    bl_description = "Every program needs a click on Run again"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        _trusted.clear()
        try:
            os.remove(os.path.join(folder(), "allowed.json"))
        except OSError:
            pass
        redraw()
        return {'FINISHED'}


# ---- in the background

def redraw():
    core = api()
    if core is not None:
        core.redraw()
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'TEXT_EDITOR':
                area.tag_redraw()


def _watch():
    """Bring back what was saved in another editor, and keep that file like the text in Blender."""
    scene, own = bpy.context.scene, prefs()
    for name, path in list(_files.items()):
        obj = scene.objects.get(name)
        if obj is None or path != _path(obj):
            continue
        code = editor.changed(path)
        if code is not None:
            text_of(obj, make=True).from_string(code)
            if own is None or own.autorun:
                upload(obj)
            bpy.ops.ed.undo_push(message="Save Program")
        elif editor._open.get(path, (0, None))[1] != draft(obj):
            editor.save(path, draft(obj))


def _keep_up():
    """Programs that pin rules made follow their rules."""
    for obj in api().bench.items(bpy.context.scene):
        if obj.flow_bench.kind == 'CONTROLLER' and obj.flow_program.made:
            seen = tuple((r.name, r.mode, r.duty, r.seconds, r.source, r.when, r.volts, r.flipped) for r in obj.flow_bench.pins)
            if _state['rules'].get(obj.name) != seen:
                _state['rules'][obj.name] = seen
                follow(obj)


def _tick():
    try:
        if api() is not None and bpy.context.scene:
            if _state['old']:
                _renew()
            _watch()
            _keep_up()
            _lint_step()
            mark = compiler.now['busy'], round(compiler.now['share'], 2), compiler.now['text'], bool(sketch.busy())
            if mark != _state['seen']:
                if not mark[0]:
                    _state['looked'] = 0.0
                _state['seen'] = mark
                redraw()
    except (ReferenceError, AttributeError, RuntimeError) as err:
        print("SimBlend Controller:", err)
    return 0.4


def _heal(obj):
    p = obj.flow_program
    if not pinjobs.has_jobs(api(), obj):
        return
    ran = obj.flow_bench.brain == KEY and p.code == _blinks(api(), obj, p.runs) == draft(obj) and p.language == p.runs
    for language, _name, _about in LANGUAGES:       # also one that was only opened, while the pin rules ran the board
        text = text_of(obj, language)
        if text and text.as_string() == _blinks(api(), obj, language):
            text.from_string(starter(obj, language))
            ran = ran or not obj.flow_bench.brain and language == p.language
    if ran:
        upload(obj, False)


def _renew():
    """Boards of ready-made circuits got a blinking light in place of their own program up to 0.41.0. Untouched ones get the right one."""
    _state['old'] = False
    _state['rules'].clear()
    for obj in bpy.data.objects:
        if obj.type != 'MESH' or obj.flow_bench.kind != 'CONTROLLER' or obj.flow_bench.brain not in {"", KEY}:
            continue
        _heal(obj)


@persistent
def _on_load(*_):
    _state['old'] = True
    _files.clear()
    _lints.clear()
    _state['scroll'].clear()
    runner.close_all()


CLASSES = (FlowTyped, FlowProgram, FLOWC_OT_run, FLOWC_OT_typed, FLOWC_OT_edit, FLOWC_OT_external, FLOWC_OT_compiler, FLOWC_OT_distrust, FLOWC_PT_text)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.flow_program = PointerProperty(type=FlowProgram)
    table = getattr(bpy.types.WindowManager, 'flow_brains', None)
    if table is None:
        table = bpy.types.WindowManager.flow_brains = {}
    table[KEY] = maker
    _state.update(folder="", command=None, looked=0.0)
    _load_trust()
    sketch.sweep(folder("built"))
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(_tick, first_interval=0.5, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    getattr(bpy.types.WindowManager, 'flow_brains', {}).pop(KEY, None)
    runner.close_all()
    compiler.now['stop'] = True
    del bpy.types.Object.flow_program
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
