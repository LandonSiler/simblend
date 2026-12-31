# SPDX-License-Identifier: GPL-3.0-or-later
"""Carries out what an AI asks for. Requests come from other threads and are worked off here, on Blender's own."""
import json
import queue
import threading
import time
import traceback

import bpy

from .words import TOOLS, wrong

MOST = 60000            # letters of one answer
SCHEMAS = {t['name']: t['input_schema'] for t in TOOLS}
CHANGES = {'build', 'add_module', 'change', 'remove', 'connect', 'disconnect', 'repair'}
_queue = queue.Queue()
_held = []              # jobs that wait for a compiler or for the user
heard = []              # functions that hear of each finished job of an outside app
asked = []              # and of each new question to the user


def api():
    return getattr(bpy.types.WindowManager, 'flow_api', None)


class Job:
    """One use of a tool. patience: seconds that request_run waits for the user, or None for as long as it takes."""

    def __init__(self, name, values, source='CHAT', patience=None):
        self.name, self.values, self.source, self.patience = name, values, source, patience
        self.text, self.bad, self.short = "", False, ""
        self.card, self.since, self.gone, self.done = None, time.monotonic(), False, threading.Event()

    def end(self, text, bad=False, short=""):
        self.text, self.bad, self.short = text, bad, short
        self.done.set()


def submit(job):
    _queue.put(job)
    return job


def cancel(job):
    job.gone = True
    job.end("Stopped by the user", True)


def step():
    """Do what has come in. Called by a timer. Returns whether anything is going on."""
    jobs = _held[:]
    _held.clear()
    while True:
        try:
            jobs.append(_queue.get_nowait())
        except queue.Empty:
            break
    for job in jobs:
        if job.gone:
            continue
        try:
            if not _do(job):
                _held.append(job)
                continue
        except Exception as err:        # nothing that an AI sends may take the timer down
            if hasattr(err, 'problems'):
                job.end("It was not done:\n" + "\n".join(f"- {p}" for p in err.problems), True)
            else:
                traceback.print_exc()
                job.end(f"It failed: {type(err).__name__}: {err}", True)
        if job.source != 'CHAT':
            for hear in heard:
                hear(job)
    return bool(jobs)


def _json(value):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(text) > MOST:
        text = text[:MOST] + " ... (cut off here, because it is too long. Ask for less)"
    return text


def _busy(core, scene):
    """Whether a program that may run is still being compiled."""
    for obj in core.bench.items(scene):
        maker = core.brain.maker_of(obj) if obj.flow_bench.kind == 'CONTROLLER' else None
        if maker and hasattr(maker, 'ready') and not maker.ready(obj):
            return True
    return False


def _count(number, one):
    return f"{number} {one}" + ("" if number == 1 else "s")


def _glance(core, scene, key):
    """What describe answers about the scene itself. An app that still has the tools of an older version can ask for it this way."""
    word, _space, rest = key.partition(" ")
    word, names = word.lower(), [n.strip() for n in rest.split("+") if n.strip()]
    if word == 'scene':
        return core.look(find=rest, scene=scene)
    if word == 'object' and names:
        return core.look(names, near=0.05, scene=scene)
    if word == 'near':
        return core.look(names or None, near=0.05, scene=scene)['near']
    return core.structure(scene) if key.lower() == 'structure' else None


def _do(job):
    """Carry out a job. Returns False when it has to wait."""
    core, v, name = api(), job.values, job.name
    if core is None:
        job.end("SimBlend itself is not turned on in Blender's preferences", True)
        return True
    if name not in SCHEMAS:
        job.end(f"There is no tool {name!r}", True)
        return True
    faults = wrong(SCHEMAS[name], v)
    if faults:
        job.end("The input does not fit: " + "; ".join(faults), True)
        return True
    scene = bpy.context.scene
    if name in {'simulate', 'examine'} and _busy(core, scene) and time.monotonic() - job.since < 300:
        return False
    if name == 'describe':
        keys = [k.strip() for k in v['what'].split(",") if k.strip()]
        out = {}
        for key in keys:
            seen = _glance(core, scene, key)
            if seen is not None:
                out[key] = seen
                continue
            row = core.describe(key if key == key.upper() else key.lower())
            if not set(row) - {'format', 'version'} and key.lower() not in {'settings', 'pin_rules', 'programs'}:
                out[key] = "There is nothing of this name. Look at describe('index')"
            else:
                out[key] = {k: x for k, x in row.items() if k not in {'format', 'version'}}
        job.end(_json(out), short="Looked up " + ", ".join(keys[:4]))
    elif name == 'read':
        out = core.read(scene, layout=v.get('layout', False))
        count = len(out.get('parts', ())) + len(out.get('breadboard', ()))
        job.end(_json(out), short=f"Read the scene, {_count(count, 'part')}")
    elif name == 'look':
        out = core.look(v.get('names'), v.get('find', ""), v.get('start', 0), v.get('near'), scene)
        job.end(_json(out), short="Looked at " + (", ".join(v['names'][:3]) if v.get('names') else "the scene"))
    elif name == 'validate':
        found = core.validate(v['spec'], scene, v.get('clear', False))
        job.end(_json(found) if found else "Nothing is wrong with it", short="Checked a plan")
    elif name == 'build':
        made = core.build(v['spec'], scene, v.get('clear', False))
        job.end(_json({'built': list(made)}) + _wait(core, made.values()), short=f"Built {_count(len(made), 'part')}")
    elif name == 'modules':
        found = core.modules(v.get('find', ""))
        job.end(_json(found) if found else "There is none like that", short=f"Looked at {_count(len(found), 'module')}")
    elif name == 'chemistry':
        found = core.chemistry(v['find'])
        found = {k: rows[:40] for k, rows in found.items()}
        job.end(_json(found) if any(found.values()) else "The library has nothing like that", short=f"Looked up {v['find'][:30]}")
    elif name == 'structure':
        job.end(_json(core.structure(scene)), short="Looked at the structure")
    elif name == 'mix':
        job.end(_json(core.mix(v['contents'], v.get('seconds'), v.get('celsius', 20.0))), short="Tried a mixture: " + ", ".join(v['contents'])[:50])
    elif name == 'add_module':
        at = v.get('at')
        if at is not None and len(at) not in {2, 3}:
            job.end("at has to be [x, y]", True)
            return True
        made = core.add_module(v['name'], scene, None if at is None else (*at, 0)[:3])
        job.end(_json({'added': list(made)}) + _wait(core, made.values()), short=f"Added {v['name'].partition(':')[2] or v['name']}")
    elif name == 'save_module':
        core.save_module(v['name'], v.get('line', ""), v.get('about', ""), v.get('notes', ""), names=v.get('parts'), scene=scene)
        job.end("Saved in the user's modules", short=f"Saved the module {v['name']}")
    elif name == 'change':
        core.change(v['name'], scene, **v['to'])
        job.end("Done" + _wait(core, [scene.objects[v['name']]]), short=f"Changed {v['name']}")
    elif name == 'remove':
        core.remove(v['names'], scene)
        job.end("Done", short=f"Deleted {', '.join(v['names'][:3])}" + (" and more" if len(v['names']) > 3 else ""))
    elif name in {'connect', 'disconnect'}:
        getattr(core, name)(v['a'], v['b'], scene)
        job.end("Done", short=f"{name.capitalize()}ed {v['a']} and {v['b']}")
    elif name == 'simulate':
        out = core.simulate(v['seconds'], scene, series=v.get('series', ()))
        found = len(out['findings'])
        job.end(_json(out), short=f"Simulated {v['seconds']:g} s" + (f", {_count(found, 'finding')}" if found else ""))
    elif name == 'examine':
        found = core.examine(v.get('seconds'), scene)
        job.end(_json(found) if found else "The circuit check found nothing wrong", short="Circuit check: " + (_count(len(found), 'finding') if found else "all good"))
    elif name == 'repair':
        core.repair(v['number'])
        job.end("Done", short="Carried out a fix")
    elif name == 'request_run':
        return _request(core, scene, job)
    if name in CHANGES:
        core.redraw()
    return True


def _wait(core, objs):
    """A reminder about boards with a program that may not run yet."""
    names = [o.name for o in objs if o.flow_bench.kind == 'CONTROLLER' and (m := core.brain.maker_of(o)) and hasattr(m, 'allowed') and not m.allowed(o)]
    return f". The program of {', '.join(names)} can't run before the user allows it, so call request_run" if names else ""


# ---- asking the user

cards = []              # what the user is asked: dicts with board, why, code, language, state and source


def _request(core, scene, job):
    if job.card is None:
        obj = scene.objects.get(job.values['board'])
        maker = core.brain.maker_of(obj) if obj and obj.flow_bench.kind == 'CONTROLLER' else None
        if maker is None or not hasattr(maker, 'permit'):
            job.end(f"{job.values['board']} is not a board with a program", True)
            return True
        if maker.allowed(obj):
            job.end("The user has allowed this program. It can run", short=f"{obj.name} may run its program")
            return True
        row = maker.read(obj)
        same = next((c for c in cards if c['board'] == obj.name and c['code'] == row['code'] and c['language'] == row['language']
                     and c['state'] in {'OPEN', 'NO'}), None)
        if same and same['state'] == 'NO' and job.source != 'CHAT':
            job.end("The user has refused to run this program", True)
            return True
        if same is None or same['state'] == 'NO':
            for card in cards:      # an older program of this board is no longer the question
                if card['board'] == obj.name and card['state'] == 'OPEN':
                    card['state'] = 'OLD'
            same = {'board': obj.name, 'why': job.values['why'], 'code': row['code'], 'language': row['language'], 'state': 'OPEN', 'source': job.source}
            cards.append(same)
            for tell in asked:
                tell(same)
        job.card = same
        return False
    state = job.card['state']
    if state == 'YES':
        job.end("The user has allowed the program. It can run now", short=f"{job.card['board']} may run its program")
    elif state == 'NO':
        job.end("The user has refused to run this program. Ask what they would like to have changed", True)
    elif state == 'OLD':
        job.end("The program has changed since then, so this request is over", True)
    elif job.patience is not None and time.monotonic() - job.since > job.patience:
        job.end("The user has not decided yet. The question stays on their screen in Blender. Ask again later")
    else:
        return False
    return True


def decide(card, yes):
    """The user pressed a button on a card."""
    if card['state'] != 'OPEN':
        return
    core, obj = api(), bpy.context.scene.objects.get(card['board'])
    maker = core and obj and obj.flow_bench.kind == 'CONTROLLER' and core.brain.maker_of(obj)
    row = maker.read(obj) if maker else {}
    if (row.get('code'), row.get('language')) != (card['code'], card['language']):
        card['state'] = 'OLD'       # only what the card shows may run
    elif yes:
        maker.permit(obj)
        card['state'] = 'YES'
    else:
        card['state'] = 'NO'


def clear():
    for job in _held:
        cancel(job)
    _held.clear()
    while not _queue.empty():
        cancel(_queue.get_nowait())
    cards.clear()
