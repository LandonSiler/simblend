# Flow Network 0.7.0

A Blender add-on for networks of many meshes. Each mesh is a part, such as a cable,
battery, pipe, tank or pump. The add-on calculates electricity, fluids and dissolved
chemicals moving between the parts in real units, then plays the result on the timeline.

Scenes from earlier versions open, and their nodes are made for you. Batteries saved with 0.2.0 need their largest amps and inner
resistance set again, because those now come from the technology.

## Install

1. In Blender 4.5 or newer, open Edit > Preferences > Add-ons.
2. Open the small arrow menu at the top right and choose Install from Disk.
3. Pick `flow_sim-0.7.0.zip`. It replaces an older version if you have one.

New files, and files that already have parts, get a **Sim** tab at the top, next to Layout.
You can turn that off in the add-on's preferences. In other files, press Open Sim Workspace in the Sim page of the 3D view sidebar (press N).

## The Sim tab

- **Top:** the 3D view. Its sidebar is open on **Look**, which sets how the fluid and
  the electricity are drawn.
- **Bottom:** the node editor. Each node is one part and belongs to one mesh, and each wire is a
  connection. Its sidebar is open on **Sim**, with all settings of the network and the selected part.
- The same two sidebar pages, Sim and Look, are in the 3D view of every other tab too.

Selecting a node selects its mesh, and the other way around. After calculating, each node shows its
values at the current frame, also during playback.

## Try the examples

Use a new, empty scene, because every part in a scene belongs to the same calculation.

- **Electricity:** a generator and a battery feed a lamp and a heater. A switch closes at frame 41.
- **Water:** a battery runs a pump that fills a high tank, which drains through a valve.
- **Chemicals:** an acid and a base meet in a pipe and turn into salt water.

## Build your own

1. In the node editor, press Shift+A and add a part, for example a Generator. Click to put it down,
   and its simple model appears in the 3D view.
2. Drag a wire off it and let go in empty space to add what comes next, as described below. You can
   also wire existing nodes together. Blue wires carry fluid and yellow wires carry electricity.
3. Move and scale the models as you like, or use your own meshes. Meshes that touch are wired for you.
4. Press Calculate, then Space. Calculate again after any change to a part.

You can also work without nodes: use Add > Sim Part in the 3D view, or select any mesh and choose its
Type in the Sim page of the sidebar.
Save Numbers as CSV writes all values.

| Part | You set | You read |
| --- | --- | --- |
| Generator | Volts, largest amps, inner resistance | V, A, W |
| Battery | Technology, volts, charge | V, A, W, watt hours |
| Cable | Metal, wire diameter, length, amp rating | V, A, watts lost |
| Switch | Open or closed | V, A |
| Electric Load | Rated volts and watts | V, A, W |
| Fluid Supply | psi, largest gpm, chemicals | psi, gpm |
| Tank | Fill, capacity, gas pressure, chemicals, sources | psi at the bottom, gallons, g/L |
| Pipe | Wall, bore, length, bends, psi rating | psi, gpm, ft/s, gallons held, g/L |
| Pump | Top psi, top gpm, direction, electric or not | psi, gpm, W |
| Valve | How far it is open | psi, gpm |
| Drain | Hole diameter | psi, gpm |

All settings can be
keyframed, for example a switch or a valve. A battery shows negative watts while it charges.
Type a wire diameter for cables, because a thick-looking cable mesh has almost no resistance.

### Simple models

Every type of part has a low poly model: a generator, battery, switch, lamp, heater, hydrant (Fluid
Supply), round and square tank, pump, valve, spout (Drain), cable and pipe.

- To use your own mesh instead, clear the mesh field of a node. Then select your mesh in the 3D view
  and press Use Selected Mesh.
- To turn a mesh that is already a part into a model of the same size, use Simple Model under its
  Type. Parts that no longer touch it stay connected through a link.
- To turn several meshes into parts at once, select them and use Add > Selected Meshes As.
- With See-Through on, machines and frames stay solid, and only the walls of tanks, batteries, pipes
  and cables turn clear.
- Connections meet a model at its flanges or terminals. Pumps push toward their local X axis.
- Models are normal meshes with normal materials, so you can edit and recolor them.

### Drag to add the next part

Drag a wire off a node and let go in empty space. The part that belongs there is added and wired:

| Drag from | You get |
|---|---|
| Any electric part, or the Power input of a pump | A cable |
| The output of a cable | A menu: load, battery, switch, pump or another cable |
| The input of a cable | A menu: generator, battery, switch or another cable |
| Any fluid part | A pipe |
| The output of a pipe | A menu: tank, pump, valve, drain or another pipe |
| The input of a pipe | A menu: supply, tank, pump, valve or another pipe |

The new part gets a simple mesh that touches the one you dragged from. If that one had no mesh, it
gets one too. To add nodes without meshes, turn off **Make Meshes for New Parts**, at the top of the
Sim page beside the nodes and in the add-on's preferences.

### Size decides capacity

Leave a size at 0 and it comes from the mesh. You can choose less, but not more, unless you turn
on **Unrealistic Amounts** for that part. The refresh button next to the size measures the mesh
without a full calculation.

- **Tanks** hold the volume of the mesh. A 1 ft cube holds 7.5 gal (28 L), and a 1 m cube holds
  264 gal (1,000 L). Closed, hollow and open shapes such as cups work. Odd shapes are estimated.
- **Pipes** hold their inside volume, and their length and bore set the pressure loss. Flat ducts
  and narrow necks lose more. You get a warning above 10 ft/s, a common design limit for water.
- **Cables** get their resistance from metal, length and thickness. You get a warning above the
  current that such a wire usually carries safely.
- **Batteries** store volume times the energy density of their technology, and their largest
  charge and discharge currents follow from that:

| Technology | Wh per litre | Charge, C | Discharge, C | Efficiency |
| --- | --- | --- | --- | --- |
| Lithium Iron Phosphate | 200 | 0.5 | 1 | 90% |
| Lithium Nickel (NMC) | 250 | 0.7 | 1 | 90% |
| Lithium Titanate | 90 | 5 | 5 | 88% |
| Sodium-Ion | 100 | 0.5 | 1 | 90% |
| Lead-Acid (AGM) | 90 | 0.4 | 1 | 80% |
| Nickel-Metal Hydride | 160 | 0.4 | 1 | 66% |
| Nickel-Cadmium | 100 | 1 | 1 | 80% |
| Vanadium Flow | 15 | 0.25 | 0.25 | 68% |
| Supercapacitor | 3.6 | 70 | 70 | 95% |

1 C fills or empties the battery in one hour. Lead-acid also gives less energy when it is emptied
fast, about half at 1 C. Choose Custom to type your own values.

These are rough values for a finished battery with its case. Real products often differ by a factor
of two. Sources, read in December 2026:

- Lead-acid: size, capacity at three speeds and charge limit of the
  [Renogy AGM 12 V 100 Ah](https://www.renogy.com/template/files/Specifications/RNG-BATT-AGM12-100.pdf).
  Its 1 C continuous discharge is an estimate.
- Lithium types: charge and discharge rates from
  [Battery University](https://batteryuniversity.com/article/types-of-lithium-ion), LFP charge rate from
  [Battle Born](https://battlebornbatteries.com/cdn/shop/files/BB10012_Data_Sheet.pdf), cell densities
  from [Wikipedia](https://en.wikipedia.org/wiki/Comparison_of_battery_types). I took about half of the
  cell density for a full pack, in line with
  [this review of car packs](https://www.mdpi.com/2032-6653/16/9/484). A small LFP battery in a
  standard case can be nearer 100 Wh per litre.
- Sodium-ion: [cell density](https://www.ess-news.com/2026/04/07/cornex-unveils-new-165-ah-sodium-ion-prismatic-cell-for-stationary-energy-storage/).
  Its rates are estimates.
- Nickel-metal hydride: a [D cell data sheet](https://www.farnell.com/datasheets/2869229.pdf), less the
  gaps between round cells. Nickel-cadmium: [Wikipedia](https://en.wikipedia.org/wiki/NiCd), with an
  estimated discharge rate.
- Vanadium flow: [Wikipedia](https://en.wikipedia.org/wiki/Vanadium_redox_flow) for density and
  [PNNL](https://www.pnnl.gov/sites/default/files/media/file/RedoxFlow_Methodology.pdf) for efficiency.
- Supercapacitor: [Maxwell 48 V module](https://www.boser-tech.com/pdf-e3/BMOD0165-P048-C01.pdf). Its
  efficiency is an estimate.
- Voltage sag comes from the data sheets where they give a resistance, and is otherwise an estimate.

### Connections

Connect By has three choices, for the whole network or for one part:

- **Touching:** meshes that touch or overlap connect.
- **Chosen Links:** only the links you add, which also work across a gap.
- **Both.**

In the node editor, drag a wire to connect two parts, also across a gap. Cut a wire with Ctrl and the
right mouse button, and the parts stay apart even when their meshes touch. Draw it again to undo that.

- For a pump, valve or switch, the wires decide which side is In and which is Out. For other parts the
  direction of a wire has no meaning, because fluid and current go where the numbers send them.
- A wire to the Power socket of a pump makes it run on electricity.
- Arrange checks again which meshes touch and lines up the nodes. Do that after moving meshes.
- A network that goes around in a loop is fine. Blender may put a small warning mark on one of its
  wires, which you can ignore.

Without nodes: select the parts, Shift-click the one to link them to, and press Link Selected to Active
in Connections.

### Chemicals and reactions

Add chemicals to a tank or supply in grams per litre. They travel with the fluid and mix.
In Chemistry, write reactions such as `HCl + NaOH -> NaCl + H2O`. Formulas give the molar
mass, and you get a warning when an equation does not balance. A reaction is Instant or has
a rate, for amounts in mol/L and time in seconds. The starter rates are only illustrations.

### Looks

The Look page changes how the fluid and the electricity are drawn, each with its own style. Pick Fluid
or Electricity at the top. Everything there works at once, also during playback and
without calculating again. The motion still follows the calculated levels, flow and direction.

Click the picture to choose a style from the gallery, or use the arrows next to it to go through them.

| Fluid style | Look |
| --- | --- |
| Particles | Drifting drops, with streaks in the pipes |
| Clear Water | See-through water with gentle waves and a few bubbles |
| Fizzy | Many rising bubbles and a bright surface |
| Blocks | Stacked cubes that fill the tank and ride the pipes |
| Flow Arrows | Faint water with arrows that point the way it goes |
| Neon Pulse | Bright bands that run along the pipes |
| Streamlines | Long thin streaks, with empty-looking tanks |
| Lava | Slow glowing orange with bulging pulses |
| Slime | Slow green with thick waves |
| Mist | Soft drifting puffs |

| Electricity style | Look |
| --- | --- |
| Charges | Dots that fill batteries, with streaks in the cables |
| Lightning | Blue arcs that jump along the cables |
| Tesla Coil | Wild violet arcs that reach far out |
| Energy Pulse | Bright bands that run along the cables |
| Sine Wave | One green wave, as on an oscilloscope |
| Three Phase | Three waves twisted around each other |
| Power Arrows | Arrows that point the way the current goes |
| Power Blocks | Cubes that fill the battery and ride the cables |
| Neon Cable | Steady bright glow |
| Embers | Orange sparks |

- Electricity has two extra settings. **Aura** is a glow around machines that grows with the current,
  and **Reach** sets how far lightning and waves swing out. Waves are only a look: the calculation is
  for direct current.
- A battery fills up to its charge in every style that shows its inside.
- **Inside tanks and pipes** and **Moving along** can be mixed freely, for example liquid with arrows.
  The sliders below them set speed, amount and size. Finer settings are in the folded sections.
- **Surprise Me** makes up a new look. The plus button saves the current look under a name, and it then
  appears in the gallery for all your files. The round arrow puts a changed style back. Saved styles are
  lost when you remove the add-on, but not when you update it.
- **Color** chooses what the calculated colors show: pressure, flow, watts lost, the mixture, or one
  chemical. Own Color replaces them with your color, as Lava and Slime do. Choosing what the fluid shows
  turns Own Color off again.
- **Show** turns the numbers, the contents, the moving pieces and the see-through walls on or off.
- Electricity that was calculated before 0.7.0 needs one new calculation before it can use the styles.

### Sources and extensions

The core only moves things and lets chemicals react. You add what makes or uses them:

- **Sources and uses:** give any tank rows such as `NH3`, 2 g/h, or `O2`, -5 %/h. Save writes the
  tank's rows and the scene's reactions to a small file, and Load adds them to another tank.
- **Extension packs:** separate add-ons that give tanks more to do. The first one is the
  Aquaponics pack, with fish, biofilters and plants. The core works without any pack.

`PACKS.md` inside the zip explains both, including how to write a pack.

## How it calculates

- Electricity uses Ohm's law and conservation of current. It is direct current, and the
  return path is assumed, so one cable per connection is enough. A load acts as a fixed resistor.
- Pipes use Darcy-Weisbach friction (Swamee-Jain, and laminar flow at low speed). Pumps
  follow a curve from top pressure at no flow to no pressure at top flow.
- The network solver is the kind used for water supply networks.

## What is simplified

- Pipes are always full, so they do not fill up or run dry. A pipe can show a negative pressure.
- Battery voltage stays the same from full to empty, also for supercapacitors, and batteries do not
  age, heat up or lose charge over time.
- One fluid per scene, at one temperature. Chemicals do not change its density or thickness.
- Reactions give no heat. Gases and solids they make stay in the fluid.
- No alternating current, capacitors, coils, pressure waves or bursting. Ratings only warn.
- Each tank is evenly mixed and treated as straight-sided between its bottom and top.
- A full tank spills, and what spills leaves the calculation.
- Chemicals react in tanks and pipes, but sources and extension packs only act in tanks.
- While an extension pack runs the chemistry, your own reactions do not run in that scene.
- Particle speed is for looks. The numbers do not depend on it.

## Data for other tools

`Electric Network` and `Fluid Network` (`flow_kind = "FIELD"`) hold every frame in the mesh,
in order, so an attribute reshapes to `(flow_frames, flow_points)`. Geometry nodes keep the
current frame. Point attributes: `flow_value` (0 to 1, the shown quantity), `flow_potential`
(V or psi), `flow_rate` (A or gpm), `flow_part` (index into `flow_part_names`), `flow_size`,
`flow_color`, and `chem_<name>` in g/L.
While a pack runs, only its main chemicals and the color chemical become attributes. The CSV has all.
