# Extending SimBlend

The core moves energy, fluids and chemicals between meshes. There are two ways to add to it.

## 1. Configuration files, no code

Give a tank Sources under Selected Part in the Sim Config tab, then press Save. The file is plain JSON:

```json
{
  "format": 1,
  "name": "Goldfish",
  "sources": [
    {"chemical": "NH3", "amount": 0.05, "kind": "GRAMS"},
    {"chemical": "O2", "amount": -5, "kind": "PERCENT"}
  ],
  "reactions": [
    {"equation": "NH3 + 2 O2 -> HNO3 + H2O", "rate": 0.01, "instant": false}
  ]
}
```

`GRAMS` is grams per hour and `PERCENT` is percent of what is there per hour. Negative amounts
remove. Load adds the file's sources to the selected tank and its reactions to the scene.

## 2. Packs, written in Python

A pack is an extension for SimBlend (see Extensions in `API.md`) or a normal Blender add-on. It puts one object in a shared dict when it registers, and
removes it when it unregisters. Load order does not matter. `extensions/flow_aquaponics` is a full example.

```python
packs = getattr(bpy.types.WindowManager, 'flow_packs', None)
if packs is None:
    packs = bpy.types.WindowManager.flow_packs = {}
packs['my_pack'] = MyPack()
```

The object needs:

| Name | What it is |
| --- | --- |
| `api` | `1` |
| `name` | Name shown to people |
| `behaviors` | List of `(key, label, description)`, the things a tank can become |
| `assigned(obj, key)` | Called when a tank gets one of them, to set starting values |
| `open_share(obj)` | Share of the tank that fluid can fill, 1 for all of it |
| `draw(layout, context, obj)` | Draws settings for a tank or supply. Draw nothing if none apply |
| `engine(sim, parts)` | An engine for this run, or `None` when the scene does not use the pack |

Optional: `examples`, a list of `(key, label, build)` where `build(context, tools)` makes objects and
returns them; `color(name)`, a linear RGB colour for a chemical or `None`; `copy(source, target)`; and
`starting`, paths such as `"flow_aqua.water"` of settings that say how a tank starts. While it runs live, a
change to one of those starts the tank again.
Keep settings in your own property group. A tank's `flow_part.behavior` reads `pack_id.key`.

An engine takes over the chemistry of every tank in the scene. Only one can run at a time:

| Name | What it is |
| --- | --- |
| `names`, `mass` | Chemicals that travel with the fluid, and g per unit of concentration |
| `starting(part)` | Array of what a tank or supply starts with, per litre |
| `kept(part)` | Array of the share of each chemical that stays when fluid leaves |
| `one_gram(name)` | Array that adds one gram of a chemical, or `None` if unknown |
| `advance(part, volume, dt)` | Change `sim.conc[part.nodes[0]]` over dt seconds, return the volume in m3 |
| `readouts` | List of `(key, label, unit)` |
| `report(parts)` | One row of readout values per part, NaN where none apply |
| `main` | Chemicals to show for pipes and to bake as attributes |
| `alerts()` | List of warnings after the run |

`part` has `obj`, `role`, `nodes`, `volume`, `capacity`, `mesh_volume` (m3), `footprint_mesh` (m2)
and `start_volume`. Keep what a tank must remember between steps in `part.still`, a dict of plain
values, so that live mode can go back to an earlier frame. `sim` has `conc`, `clock` (seconds since the start), `net` and `notes`.

## Fluid styles

A pack can add styles to the gallery. Give the pack object a `styles` dict, and a `power_styles` dict
for electricity:

    styles = {'Swamp': {'contents': 'LIQUID', 'movers': 'BUBBLES', 'tint': 1.0,
                        'tint_color': (0.1, 0.2, 0.05), 'waves': 0.6}}

The settings and their defaults are in `DEFAULTS` in `look.py`. What you leave out keeps its default.
`'picture': 'Slime'` borrows the picture of that ready-made style.
