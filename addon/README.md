# Flow Through Mediums 0.1.0

A Blender add-on that animates electricity, chemicals or fluids moving inside a mesh.
It is made to look convincing. It is not a physically accurate simulation.

## Install

1. In Blender 4.5 or newer, open Edit > Preferences > Add-ons.
2. Open the small arrow menu at the top right and choose Install from Disk.
3. Pick `flow_sim-0.1.0.zip`. You can also drag the zip into the Blender window.

The controls are in the 3D view sidebar (press N), in the Flow tab.

## Try the examples

In the Flow tab, open Examples and press Electricity, Chemical or Fluid. Each one builds
a medium at the 3D cursor and runs it. Press Space to play. They are 120 frames long.

## Use your own mesh

1. Select a closed mesh. It becomes the medium.
2. Choose the Unit.
3. Place the 3D cursor where the flow should enter (Shift + right-click) and press Source.
   Do the same for Sink. Move or scale the spheres so they cover the part you want.
4. Press Run Simulation, then Space. Run again after any change.

If a colour does not show, set the viewport to Material Preview or Rendered.

| Setting | What it does |
| --- | --- |
| Conductivity, Diffusivity, Permeability | How easily it moves. 2 is twice as fast as 1 |
| Unevenness | Random patches that let more or less through |
| Decay | Chemicals only: share that breaks down each frame |
| Pulse Spacing | Electricity only: frames between pulses |
| Resolution | Cells along the longest side. Raise it for thin shapes |
| Strength | A source's voltage, concentration or pressure against the other sources |
| Region | Another mesh that overlaps the medium and multiplies its property. 0 blocks |

To use existing objects as a source, sink or region, select them, Shift-click the medium
last, and press the matching button. A source or sink uses a sphere around the object's
origin, not its exact shape. A region uses its exact shape. A chemical needs no sink. Without a sink,
electricity and fluids leave at the far end.

Clear Result removes the animation and gives the medium its own materials back.

## Data for other tools

The result is baked into two children of the medium. Playback uses geometry nodes, so a
saved file also plays and renders where the add-on is not installed.

`<medium> Flow Field` (custom property `flow_kind = "FIELD"`) has one vertex per interior cell:

| Attribute (point domain) | Type | Meaning |
| --- | --- | --- |
| `flow_value` | float, 0 to 1 | Charge activity, concentration or fluid fill now |
| `flow_speed` | float, 0 to 1 | Speed against the fastest 1% of the run |
| `flow_velocity` | vector | Movement in Blender units per frame |
| `flow_potential` | float, 0 to 1 | Steady voltage, concentration or pressure |
| `flow_medium` | float | Local multiplier of the medium |
| `flow_cell` | integer | Grid index, `(i * ny + j) * nz + k` |

`<medium> Flow Carriers` (`flow_kind = "CARRIERS"`) has the moving particles, with
`flow_speed`, `flow_velocity` and `flow_alive` (0 is hidden, 1 is fully shown).

Both have the custom properties `flow_unit_type`, `flow_points`, `flow_frames`,
`flow_frame_start`, `flow_dims` and `flow_spacing`. The original mesh holds every frame in
order, so an attribute reshapes to `(flow_frames, flow_points)`. The evaluated mesh holds
only the current frame.

## What is simplified

- Electricity and fluid follow the steady field between sources and sinks. Speeds are
  evened out so slow areas still move, and electricity is slowed down enough to see.
- Times are in frames chosen for looks, not in seconds from real materials.
- Units do not push on, heat or change the medium, and different units do not interact.
- The medium is sampled once at the current frame. It should not deform during the flow.
