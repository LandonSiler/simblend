# Flow Network 0.2.0

A Blender add-on for networks of many meshes. Each mesh is a part, such as a cable,
battery, pipe, tank or pump. The add-on calculates electricity, fluids and dissolved
chemicals moving between the parts in real units, then plays the result on the timeline.

This replaces version 0.1.0, which worked inside a single mesh.

## Install

1. In Blender 4.5 or newer, open Edit > Preferences > Add-ons.
2. Open the small arrow menu at the top right and choose Install from Disk.
3. Pick `flow_sim-0.2.0.zip`. It replaces 0.1.0 if you have it.

The controls are in the 3D view sidebar (press N), in the Flow tab.

## Try the examples

Use a new, empty scene, because every part in a scene belongs to the same calculation.

- **Electricity:** a generator and a battery feed a lamp and a heater. A switch closes at frame 41.
- **Water:** a battery runs a pump that fills a high tank, which drains through a valve.
- **Chemicals:** an acid and a base meet in a pipe and turn into salt water.

## Build your own

1. Select a mesh and choose its Type under Selected Part. Fill in its values.
2. Connect the parts (see below).
3. Press Calculate, then Space. Calculate again after any change.
4. Select a part to read its values at the current frame. Save Numbers as CSV writes all of them.

| Part | You set | You read |
| --- | --- | --- |
| Generator, Battery | Volts, largest amps, inner resistance, watt hours | V, A, W, charge |
| Cable | Metal, wire diameter, length, amp rating | V, A, watts lost |
| Switch | Open or closed | V, A |
| Electric Load | Rated volts and watts | V, A, W |
| Fluid Supply | psi, largest gpm, chemicals | psi, gpm |
| Tank | Fill, capacity, gas pressure, chemicals | psi at the bottom, gallons, g/L |
| Pipe | Wall, bore, length, bends, psi rating | psi, gpm, ft/s, g/L |
| Pump | Top psi, top gpm, direction, electric or not | psi, gpm, W |
| Valve | How far it is open | psi, gpm |
| Drain | Hole diameter | psi, gpm |

Length, bore and capacity come from the mesh when you leave them at 0. All settings can be
keyframed, for example a switch or a valve. A battery shows negative watts while it charges.
Type a wire diameter for cables, because a thick-looking cable mesh has almost no resistance.

### Connections

Connect By has three choices, for the whole network or for one part:

- **Touching:** meshes that touch or overlap connect.
- **Chosen Links:** only the links you add, which also work across a gap.
- **Both.**

To link, select the parts, Shift-click the one to link them to, and press Link Selected to
Active in Connections.

### Chemicals and reactions

Add chemicals to a tank or supply in grams per litre. They travel with the fluid and mix.
In Chemistry, write reactions such as `HCl + NaOH -> NaCl + H2O`. Formulas give the molar
mass, and you get a warning when an equation does not balance. A reaction is Instant or has
a rate, for amounts in mol/L and time in seconds. The starter rates are only illustrations.

## How it calculates

- Electricity uses Ohm's law and conservation of current. It is direct current, and the
  return path is assumed, so one cable per connection is enough. A load acts as a fixed resistor.
- Pipes use Darcy-Weisbach friction (Swamee-Jain, and laminar flow at low speed). Pumps
  follow a curve from top pressure at no flow to no pressure at top flow.
- The network solver is the kind used for water supply networks.

## What is simplified

- Pipes are always full, so they do not fill up or run dry. A pipe can show a negative pressure.
- One fluid per scene, at one temperature. Chemicals do not change its density or thickness.
- Reactions give no heat. Gases and solids they make stay in the fluid.
- No alternating current, capacitors, coils, pressure waves or bursting. Ratings only warn.
- Each tank is evenly mixed and treated as straight-sided between its bottom and top.
- A full tank spills, and what spills leaves the calculation.
- Particle speed is for looks. The numbers do not depend on it.

## Data for other tools

`Electric Network` and `Fluid Network` (`flow_kind = "FIELD"`) hold every frame in the mesh,
in order, so an attribute reshapes to `(flow_frames, flow_points)`. Geometry nodes keep the
current frame. Point attributes: `flow_value` (0 to 1, the shown quantity), `flow_potential`
(V or psi), `flow_rate` (A or gpm), `flow_part` (index into `flow_part_names`), `flow_size`,
`flow_color`, and `chem_<name>` in g/L.
