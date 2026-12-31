# The API of SimBlend

Other add-ons, scripts and AI helpers use this to build, run and check circuits and fluid networks. It works on the same scene that
you see: what a script builds shows up in the Breadboard, the Network and the 3D view, because all three show one simulation.

```python
import bpy
api = bpy.types.WindowManager.flow_api      # there while SimBlend is turned on
```

Everything goes in and out as plain values that fit into JSON. An add-on needs no import, and should use
`getattr(bpy.types.WindowManager, 'flow_api', None)` when it starts, because SimBlend may be off.
`api.VERSION` is 1. It goes up only when something that worked before stops working.

## A first circuit

```python
led = {
  "breadboard": [
    {"kind": "UNO", "name": "Uno", "pins": {"13": {"mode": "BLINK", "seconds": 1}}},
    {"kind": "RESISTOR", "name": "R1", "settings": {"resistance": 220}},
    {"kind": "LED", "name": "L1"}
  ],
  "connections": [["Uno.13", "R1.1"], ["R1.2", "L1.+"], ["L1.-", "Uno.GND"]]
}
print(api.validate(led))        # [] means that it can be built
api.build(led)                  # places the parts, the breadboard and the jumper wires
result = api.simulate(3, series=["L1"], points=6)
print(result['parts']['L1']['amps']['max'])     # 0.0125
print(api.examine())            # the circuit check: [] means that nothing is wrong
```

Simulation in the Sim Config tab has **Save Setup as JSON** and **Load Setup from JSON**, for the same without a script.

## Functions

| Function | What it does |
|---|---|
| `describe(only=None)` | All parts, boards, settings and limits. `'index'` gives one line for each. Or `'network'`, `'breadboard'`, `'boards'`, `'settings'`, `'pin_rules'`, `'programs'`, or the name of a part such as `'LED'` |
| `validate(spec, clear=False)` | List of what is wrong with a description, with the place of each problem. Changes nothing |
| `build(spec, clear=False)` | Builds it, and returns `{name: object}`. With `clear` it takes the place of everything there |
| `read(layout=True, meshes=False, only=None)` | The scene as a description that `build` takes. Without layout it leaves out places and jumper wires. With `meshes`, parts with a shape of their own carry it. `only` takes a list of objects |
| `change(name, settings=…, pins=…, program=…, usb=…)` | Changes one part |
| `remove(names)` | Deletes parts, and jumper wires that then lead nowhere |
| `connect(a, b)`, `disconnect(a, b)` | Join or part two ends |
| `simulate(seconds=10, series=(), points=50)` | Runs the scene in memory, apart from the timeline |
| `examine(seconds=None, fixes=True)` | The circuit check. Its fixes were tried on a copy first |
| `repair(number)` | Carries out a fix that `examine` offered |
| `chemistry(find="")` | The chemicals and reactions of the library with these words or this formula, each with what it does and an example |
| `mix(contents, seconds=None, celsius=20)` | Tries `{chemical: grams}` in one liter of water, apart from the scene: pH, heat, gases, solids, and `known`, which is false when there is no known reaction |
| `look(names=None, find="", start=0, near=None)` | What stands where: every visible object with its place, size and turn. With `names`, also corners in the world, origin, materials, modifiers and parent. With `near` in meters, also which pieces touch, overlap or leave a gap, in mm. Meters and degrees, and it changes nothing |
| `fasten(first, second, what='NAIL', count=None)` | Joins two pieces of the structure that touch. `what` is a kind (`NAIL`, `SCREW`, `LAG`, `BOLT`) for the fewest that hold, a size such as `NAIL:16d`, `SCREW:10x3`, `LAG:0.5x4` or `BOLT:0.5` with a count, or `None` to take them out. Returns what the joint carries |
| `structure()` | How hard the beams, columns, slabs and walls of the scene work. `joints` lists where pieces touch, with their fasteners, the share of the allowed strength that they use, what gives way first and the risk of splitting. `use` is the share of the allowed strength for each piece, 1 is the limit. Also bending, stress, what is not held, and `buckles_at`, how many times the present load would make it buckle. SI units. A mesh joins the structure with `obj.flow_load.use = 'AUTO'`, and `obj.flow_load.material` is one of STEEL, MILD, HIGH, HSS, PIPE, STAINLESS, ALUMINIUM, FIR, PINE, SPF, GLULAM, CONCRETE3, CONCRETE, CONCRETE6, BRICK, BLOCK, or a printed plastic: PLA, PETG, PLANT. For plastics `flow_load.way` is how it is printed (0 along the layers), `use` is the share of the breaking strength, and `use_weak_print` and `use_strong_print` are both ends of the range |
| `modules(find="")` | Saved and ready-made modules, or those with these words in them, as `key`, `name`, `line`, `about`, `notes`, `ports`, `own`, `kinds` and `contains` |
| `add_module(name, at=None)` | Adds one, by its name or key. `at` is the place of its middle, or None for a free one. Returns `{name: object}` |
| `save_module(name, line="", about="", notes="", author="", names=None)` | Keeps the named parts, or all, as a module. Returns its key |

All of them take a `scene`, and those that change something take `undo=False` to leave out the undo step.

**All or nothing:** when a description has a mistake, `build` changes nothing and raises `api.SpecError`. Its `problems` list names
every mistake at once, such as:

    breadboard[0].kind: 'LEDD' is not known. Did you mean LED?
    connections[0][0]: Uno has no leg '77'. It has SCL, SDA, AREF, GND, 13, 12, …

Use these functions on Blender's main thread. From another thread, pass the work on with `bpy.app.timers`.

## The JSON format

```json
{
  "format": "simblend", "version": 1,
  "about": "Any note",
  "settings": {"time_scale": 5},
  "parts": [
    {"name": "Low", "type": "TANK", "size": [1, 1, 0.8], "location": [0, 0, 0.4], "settings": {"fill": 90}},
    {"name": "Pump", "type": "PUMP", "size": 0.4, "location": [1.5, 0, 0.2], "settings": {"volts": 12}},
    {"name": "High", "type": "TANK", "size": [0.5, 0.5, 0.5], "location": [3, 0, 1.5], "settings": {"fill": 10}},
    {"name": "Bat", "type": "BATTERY", "settings": {"volts": 12, "technology": "LFP"}},
    {"name": "Relay", "type": "RELAY", "settings": {"coil_volts": 5, "coil_watts": 0.1}}
  ],
  "breadboard": [
    {"name": "Uno", "kind": "UNO", "pins": {"7": {"mode": "RULE", "source": "A0", "when": "BELOW", "volts": 2.9}}},
    {"name": "Lvl", "kind": "LEVEL", "watch": "High"}
  ],
  "connections": [
    ["Low", "Pump.IN"], ["Pump.OUT", "High"], ["Bat", "Relay.IN"], ["Relay.OUT", "Pump.POWER"], ["Uno.7", "Relay.COIL"],
    ["Uno.5V", "Lvl.+"], ["Uno.GND", "Lvl.-"], ["Uno.A0", "Lvl.Out"]
  ]
}
```

This one keeps a tank full: the board reads the level sensor and switches the pump through a relay.

- **`parts`** are those of the Network, each with a `type`. All but the type is optional. `location` is in meters, `rotation` in
  degrees, and `size` is three lengths in meters or one factor. `model` picks one of the simple models. Tanks and supplies take
  `contents`, in grams per liter: `{"NaCl": 5}`. Electrodes, type `CELL`, take `tank` and `second_tank`, and a load or resistor takes `heats`, each the name of a tank. Cables and pipes have `points` and a `radius` instead of a place.
- **`breadboard`** lists what stands on the bench, each with a `kind`. Boards have a short form: `"UNO"` for a controller with that board.
  `at` counts steps of 2.54 mm. Leave it out and the add-on finds a place, adds a breadboard and lays the wires.
  Boards take `pins` (rules), `program` and `usb`. The liquid sensors take `watch`, the tank or pipe that they measure.
- **`connections`** join two ends. An end is `"name.leg"` on the breadboard and `"name.SIDE"` in the network, with the sides `IN`,
  `OUT`, `COIL`, `BASE`, `GATE` and `POWER`. The name alone is enough where there is one way to connect. A breadboard leg can go straight to a part
  of the network. Two network parts that need a cable or pipe between them get one.
- **`settings`** at the top belong to the whole network.

`describe` tells the names, limits and defaults of everything. It is made from the add-on itself, so it is always up to date.

### A shape of its own

A network part can carry its mesh in place of `size` and `model`. `location` is then where the mesh has its origin. A mesh can have up to 20,000 faces.

```json
{"type": "TANK", "name": "Wedge", "location": [0, 0, 0], "mesh": {
  "points": [[0,0,0], [1,0,0], [0,1,0], [0,0,1]],
  "faces": [[0,2,1], [0,1,3], [1,2,3], [2,0,3]],
  "colors": [[0.2, 0.5, 0.8]], "paint": [0, 0, 0, 0]}}
```

`colors` are red, green and blue from 0 to 1, and `paint` tells which of them each face has. Both can be left out.

### Module files

A module is a JSON file with such a description under `circuit`:

```json
{"format": "flow_module", "version": 1, "name": "My Lamp", "line": "One line about it", "about": "...", "notes": "...", "author": "...",
 "ports": [{"name": "Input", "end": "R1.1", "about": "3 to 5 V"}], "circuit": {"breadboard": [...], "connections": [...]}}
```

Import takes this, and a plain description too.

## What simulate returns

    {"seconds": 3.0, "step": 0.0208,
     "parts": {"L1": {"amps": {"min": 0.0, "max": 0.0125, "last": 0.0}, "volts": {…}, "watts": {…}}, …},
     "pins": {"Uno": {"13": {"volts": {…}, "amps_out": 0.0}, …}},
     "findings": ["…"],
     "series": {"seconds": [0, 0.58, …], "L1": {"amps": [0.0125, 0, …], …}}}

Tanks also have `ph`, `celsius`, `ms_per_cm`, `gas_liters_per_minute`, `grams_per_liter`, `grams_settled`, `solids_afloat_g_per_liter` and `solids_settled_g`, as far as they apply.
A number that the chemistry keeps for itself, such as energy, is not part of the file format, so files stay valid when more states of matter come.

`seconds` counts simulated time. One run takes at most 20,000 steps, so a long run takes longer steps.

## Extensions

An extension adds to SimBlend and is managed in its Sim Config tab. It is a folder, or a zip of it, with two files or more:

`flow_extension.toml` says what it is:

```toml
id = "rain_meter"               # also the name of its folder: small letters, digits and _
name = "Rain Meter"
version = "1.0.0"
api = 1                         # what it needs. This version of SimBlend offers 1
line = "Fills tanks when it rains"
about = """
More about it, for its page. Each line is a paragraph.
"""
author = "Your name"
icon = "TANK"                   # a symbol of the Parts Guide, such as TANK, PUMP, MCU or SENSOR
```

`__init__.py` has `register()` and `unregister()`, as an add-on does, and works on `bpy.types.WindowManager.flow_api`:

```python
import bpy

KEY = "rain_meter"


class Settings(bpy.types.PropertyGroup):        # optional. SimBlend registers it, saves it and shows it on the page
    speed: bpy.props.FloatProperty(name="Speed", default=1.0, description="Liters per minute")

    def page(self):                             # optional. Without it the page lists all settings
        return [('TITLE', "Rain"), ('SET', "speed"), ('TEXT', "It rains in all tanks."),
                ('BUTTON', "Read the Manual", "wm.url_open", {'url': "https://example.org"})]


def register():
    api = bpy.types.WindowManager.flow_api
    print(api.settings(KEY).speed)              # the settings, or None while it is off
    print(api.folder(KEY))                      # a folder for its files, which updates leave alone


def unregister():
    pass
```

- A page has rows of `('TITLE', text)`, `('SET', name of a setting)`, `('TEXT', text)`, `('GOOD', text)`, `('WARN', text)` and
  `('BUTTON', text, operator, properties, what to say afterwards)`. Each title begins a panel. `page` runs often, so it has to be quick.
- `unregister()` has to undo everything that `register()` did. Import your own files with `from . import other`. Python packages from elsewhere are not
  installed for you.
- While you write it, press **Load Again** on its page. New files wait for your yes each time, and the files are in the folder that **Look at Its Files** opens.
- An extension can add pages to the tabs of SimBlend, as described below.
- `api.extensions()` lists the extensions, and `api.show_extension(id)` opens the page of one. Only the user can turn one on.

`extensions/flow_controller` and `extensions/flow_aquaponics` in the zip are full examples.

### Pages and panels in the tabs

An extension can add pages to every tab, and panels to some pages that are there already. Call this in `register()`. SimBlend takes them out again when the
extension is turned off.

```python
def rows(context):                              # what the page shows. It runs often, so it has to be quick
    return [('TITLE', "Rain"), ('BIG', "12 mm", "Today", "Measured at noon"), ('FIELD', "speed"),
            ('ITEM', "Tank 1", "Half full", "6 L", ('TANK', 1)), ('DO', [("Start", 'PLAY', 'START')])]


def click(context, what):                       # what is the last value of the button or line that was clicked
    if what == 'START':
        return "It rains"                       # optional: a text to show. (text, True) shows it as a problem


def register():
    api = bpy.types.WindowManager.flow_api
    api.add_page(KEY, 'CHEMISTRY', "rain", "Rain", rows, line="How much it rained", icon='FLOW', click=click,
                 buttons=lambda context: [("Stop", 'PAUSE', 'STOP', True)])
    api.add_panel(KEY, 'STRUCTURE', 'SETUP', rows, click=click)
```

- The tabs are `NETWORK`, `SCHEMATIC`, `BREADBOARD`, `OSCILLOSCOPE`, `PARTS_GUIDE`, `CHEMISTRY`, `STRUCTURE` and `MODULES`.
- Panels can stand in `STRUCTURE` at `EDIT` (the selected piece) or `SETUP` (its settings), and in `CHEMISTRY` at `PART` (the selected part).
- `line` is the text below the title, and `buttons` are at the top right: `(text, icon, what, whether it is the main one)`. `line` can be a function too.
- `add_page` returns the name of the page. `api.show_page(name)` opens it, `api.refresh()` draws all of them again, and `api.remove_pages(KEY)` takes them out.
- The icons are those of `canvas.py`, such as `VOLTS`, `HEAT`, `FLOW`, `VOLUME`, `CHEMICAL`, `STATE`, `BUILD`, `TUNE`, `BOOK`, `TARGET`, `UPDATE`, `COPY`, `CHECK` and `PLUS`.
- An error in one of these functions is shown on the page and printed once. SimBlend goes on.

| Line | What it is |
|---|---|
| `('TITLE', text, icon, small text)` | Begins a panel. Icon and small text are optional |
| `('TEXT', text)`, `('GOOD', text)`, `('WARN', text)` | A paragraph |
| `('FACT', name, value)` | A name and its value |
| `('BIG', value, name, note)` | One large value |
| `('SHARE', name, 0 to 1, value)` | A part of a whole, as a bar |
| `('ITEM', title, note, value, what)` | A line of a list. With `what` it can be clicked |
| `('DO', [(text, icon, what)])` | Buttons |
| `('CHOICE', title, [(text, on, what)])` | Choices |
| `('SET', setting, owner, name)` | A setting with its description |
| `('SLIDE', setting, owner)` | A number to drag |
| `('FIELD', setting, owner, name, note, shown)` | A setting in one line, with a small field. `shown` stands in the field, in gray, while the setting is 0 |
| `('BUTTON', text, operator, properties, what to say afterwards)` | Runs an operator |

Settings belong to the extension's own `Settings`. For others, such as properties that you put on the scene, give `own=function` to `add_page` or `add_panel`: it gets the
name that a line has as `owner`, and returns the property group. Changes to the scene can be undone.

`api.pieces()` gives the pieces of the structure with material, size, volume and weight, without solving anything. `extensions/flow_prices` is a full example.

## Extensions and add-ons that run a board

SimBlend Controller, which runs Arduino and MicroPython programs, uses only what is described here. Another add-on can do the same for
another language. It adds a **maker** under a key of its own, in any order of loading:

```python
table = getattr(bpy.types.WindowManager, 'flow_brains', None)
if table is None:
    table = bpy.types.WindowManager.flow_brains = {}
table['MY_KEY'] = Maker()           # and table.pop('MY_KEY', None) when it is turned off
```

A board uses it once `obj.flow_bench.brain` is `'MY_KEY'`.

| A maker has | For |
|---|---|
| `label`, `text` | Its name and a short line about it |
| `key(obj)` | A value that changes whenever the program does, so that Live takes the new one |
| `make(obj, board)` | Returns the brain that runs the board. `board` has `logic` (volts) and `pins` |
| `languages` | Optional: the names that `"program": {"language": …, "code": …}` can use |
| `problems(row, board)`, `write(obj, row)`, `read(obj)` | With languages: check, store and return such a program |
| `prepare(obj)` | Optional: wait until the program is ready, before a Calculate or `simulate` |
| `ready(obj)`, `allowed(obj)`, `permit(obj)` | Optional: whether it is ready, whether the user allowed it, and the user allowing it now |
| `restart(obj)` | Optional: everything begins again |
| `adopt(obj)` | Optional: a ready-made circuit was placed, so give this board the program that does what its pin rules say |
| `follows(obj)` | Optional: whether the program is the one that the pin rules make. Then the rules stay visible and can be changed |
| `open(context, obj)`, `draw(layout, context, obj)` | What the Program button does, and the settings on the Selected Part page |
| `panel(pen, box, ui, scene, obj, pick)`, `click(context, obj, what)`, `scroll(obj, move, spot, ui)` | Its panel in the Breadboard, drawn with the add-on's own pen |

| A brain has | For |
|---|---|
| `think(clock, read)` | Called at every step. `clock` is in seconds, `read('A0')` gives the volts of a pin. Returns `{label: (how, share)}` for the pins it uses. `how` is `'IN'`, `'UP'` (pull-up) or `'OUT'`, and `share` is 0 to 1 of the time on |
| `findings()` | List of `(serious, text)` for the circuit check |
| `off(clock)` | Optional: the board lost its power |
| `state()`, `adopt(state)` | Optional: what it needs to go on from an earlier frame. Without them a brain must not remember anything between steps |

The smallest brain that does something:

```python
class Thermostat:
    def think(self, clock, read):
        volts = read('A0')
        return {'A0': ('IN', 0.0), '8': ('OUT', float(volts > 0.75))}

    def findings(self):
        return []
```

A program can come with a file from someone else. **Do not run code from a .blend file before the user has said yes**, as SimBlend Controller does.
