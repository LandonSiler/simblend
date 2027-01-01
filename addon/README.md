# SimBlend 0.51.1

A Blender add-on for networks of many meshes. Each mesh is a part, such as a cable,
battery, pipe, tank or pump. The add-on simulates electricity, fluids and dissolved
chemicals moving between the parts in real units. It runs live: connect some parts, press Space,
and change things while it plays.

Three [extensions](#extensions) come with it, and each has a README of its own in the `extensions` folder of the zip:

- **SimBlend Controller** runs Arduino C++ and MicroPython programs on the boards.
- **SimBlend Assistant** is an AI helper that builds, tests and repairs circuits, in a chat bubble or from an app outside of Blender. It is off until you turn it on.
- **Aquaponics** adds fish, biofilters and plants to tanks.

Scenes from earlier versions open, and their nodes are made for you. Batteries saved with 0.2.0 need their largest amps and inner
resistance set again, because those now come from the technology.

## Install

1. In Blender 4.5 or newer, open Edit > Preferences > Add-ons.
2. Open the small arrow menu at the top right and choose Install from Disk.
3. Pick `simblend-0.51.1.zip`. It replaces an older version if you have one.

SimBlend was called Flow Network up to 0.20.0. It is the same add-on for Blender, so installing it replaces Flow Network, and your settings, API key,
extensions, allowed programs, modules and scenes stay. A few names that you rarely see are still the old ones, because files and other programs depend on
them: the add-on's id `flow_sim`, the ids of its extensions, `flow_api` in Python, and the folder `.flow_network` through which AI apps find Blender.
JSON files now say `"format": "simblend"`. Files with `flow_network` are read as before, but 0.20.0 and older can't read the new ones.

### Updates

From 0.22.0 on, SimBlend looks for a newer version on GitHub once an hour and gets it. Without the internet it still finds zips in your Downloads
folder and in one more folder that you can choose. When there is a newer one, the button **Update to ...** appears beside the tabs. It opens the page **Updates** in the Sim Config tab, which shows what is new and installs it. **Version History** on that page lists all versions with their dates, and a click opens what changed. It needs no internet.

- Nothing is installed before you press the button. Only a whole, newer SimBlend for your Blender is offered.
- GitHub needs **Allow Online Access** in Blender's preferences, under System. Nothing about you or your file is sent, and Look on GitHub can be turned off.
- While the repository is private, press **Sign In to GitHub** once. Git for Windows opens its own window for that and keeps the sign-in. Without Git,
  put a fine-grained access token that can only read this repository into Access Token. A public repository needs neither.
- In folders, it reads zips whose name begins with `simblend`.
- With unsaved changes, it asks whether to save your file first.
- The new version first has to start in a hidden Blender with settings of its own. If it doesn't, nothing changes.
- Settings, API key, extensions and modules stay. If Blender has to be restarted, the page says so.
- The version from before is kept, and **Go Back** installs it again.

If you get SimBlend from an online repository in Blender one day, Blender updates it by itself, and this is turned off.

Did you install SimBlend Controller, SimBlend Assistant or the Aquaponics Pack before as separate add-ons? They keep working. To let SimBlend
manage them, open the **Sim Config** tab and press **Move Over** on each. Settings, allowed programs and the compiler come along.
Since 0.42.0 SimBlend does this by itself when it starts and finds an older one.

New files, and files that already have parts, get a **Sim** tab at the top, next to Layout.
You can turn that off in the add-on's preferences. In other files, press Open Sim Workspace on the Sim page of the 3D view sidebar (press N).

## Several views side by side

Split an editor (drag from its corner, or right click its edge) and each half keeps its own tab, page, scroll position and zoom. So Results can stay open in one while you work in Add a Piece in the other. A new view begins where the last one you used is. What is simulated is the same everywhere: a setting, a part or a test result that you change in one view is changed in all. When a file is opened, the views begin at their first page again.

## The sim views

Press **Open Sim View** in the Sim tab, or on the Sim page of the sidebar (N) in any 3D view. It opens a window of its own that you can move to
another screen. Its first page, **Home**, asks what you want to simulate, builds an example, and shows what is in your scene.

- **The menu at the left** leads to **Home**, **Network**, the electric views (**Schematic**, **Breadboard**, **Oscilloscope**, **Parts Guide**), **Chemistry**,
  **Structure**, **Modules** and **Sim Config**. Click its head to make it narrow or wide. In a small window it is narrow by itself.
- **More windows:** right click a view in the menu, or Ctrl + click it, to open it in a new window. The **+** at the bottom opens one at Home. All windows show the same simulation.
- **The buttons at the bottom:** play or pause, Live, the options of the view that is open, the theme, and one more window.
- The windows belong to Blender, so they share its scene and memory, and they are saved with your file. They stay in front of Blender's main window. Blender
  decides where they open. The bar of your system at their top stays.
- **The Sim tab** keeps the 3D view at the top and **Sim Config** at the bottom, with all settings. The first time that you open a file from before 0.46.0, the editor below changes to Sim Config once.
- Would you rather have the views as tabs in the Sim tab, as before? Turn on **Sim Config > Theme and Windows > Views in Blender's Editors**.

### Themes

The button with the palette changes the colors of all views: **Hologram** (white, the first one), **Night Hologram** (deep blue), **Studio** (dark grey with amber) and
**Follow Blender**, which takes the colors of your Blender theme and changes along with it. **Load a File** takes a theme of SimBlend (`.json`) or one of Blender (`.xml`).

To make your own, press **Save as a File**, change the colors in any text editor, and load it:

```json
{"name": "Mine", "paper": "#201030", "ink": "#ffffff", "accent": "#ff60c0"}
```

`paper` and `ink` are needed. `panel`, `soft`, `accent`, `warm`, `sky` (three colors of the background) and `grid` are made from the others when they are missing.
Real things keep their colors in every theme: the breadboard, its wires, the parts in 3D, and the labels in the 3D view.

## The Sim tab

- **Top:** the 3D view. Its sidebar has one page, **Sim**, with what you need most: run and check the simulation, the main settings
  of the selected part, and the look. **All Settings** below each opens the rest in Sim Config.
- **Bottom:** Sim Config.
- **Network**, in a sim window: each node is one part and belongs to one mesh, and each wire is a connection.
- The Sim page of the sidebar is in the 3D view of every other tab too.

### Where the settings are

| Place | What is there |
| --- | --- |
| Sidebar, **Sim** | Live, Calculate, Time Scale, Check, the main settings of the selected part, style, color and what is shown |
| Sim Config, **Simulation** | Start here: run it, how fast time passes, the circuit check, working it out ahead, files |
| Sim Config, **Connections** | How parts join, and what happens when you move or delete one |
| Sim Config, **Electricity**, **Fluids**, **Chemistry**, **Structure** | How each field works, its parts in the scene, its settings and the words to know |
| Sim Config, **Accuracy and Speed** | How careful the numbers are, how much is drawn, memory, the Accuracy Check, what takes time |
| Sim Config, **Selected Part** | What it is, its settings by meaning (what it does, limits, losses, size), chemicals, sources and links |
| Sim Config, **Look** | Fluid, Electricity and Labels, with every slider and color |
| **Chemistry**, Selected Part | What is dissolved in the selected tank or pipe, its pH, what reacts in it, and its chemical settings |
| **Chemistry**, My Reactions | Your own reactions, and the switch of the chemistry library |
| **Structure** | Loads, materials and results |
| **Structure**, Cost | What the material costs, with the price list. It comes from the extension SimBlend Prices |
| **Modules**, Example Scenes | The ready-made examples, also under Add > Examples |

Every setting there has a symbol, a line that says what it does, and one with an arrow that says when to change it.

Hold the mouse on a slider and drag it, or type a number beside it. Undo (Ctrl+Z) works for all of these.

Selecting a node selects its mesh, and the other way around. Each node shows its values at the current
frame, also during playback.

## Schematic

Click **Schematic** in the Electric menu of the node editor. It is a drawing of your scene, to scale and with the standard symbols:
what you move there moves in 3D, and what you move in 3D moves there. It works for cables as well as for pipes, pumps and tanks.
A wire that you shape there is the real cable of the scene, so its length and its resistance follow.

| To do this | Do that |
|---|---|
| Add a part | Shift + A opens a menu at the mouse: type a few letters or click a part, then click where it goes. Or drag one out of the list on the left |
| Move parts | Drag one, or several that are selected, or press G and click where they go. Their wires follow, and the distance shows in the units of the scene |
| Add a wire | Drag from a terminal to another terminal or onto a wire, or press W and drag from anywhere. A wire that ends on another one is joined to it |
| Shape a wire | Drag it where you want it. With the grid on, whole stretches move along the lines |
| Add a point to a wire | Ctrl + drag on the wire. Drag a point to move it, Ctrl + click a point to take it away |
| Shape many wires, like sculpting | B turns on the brush, [ and ] change its size, and Shift smooths |
| Tidy a wire up | Click it, then **Smooth**, **Straight** or **Square** |
| Connect a wire elsewhere | Click it, and drag one of its ends |
| Free or on the grid | The **Grid** button, or Shift+Tab. **Size** next to it sets the grid and the units of the scene |
| Join a wire to another wire | Drag its end onto it. With the grid on, it goes where that wire meets the grid, or else to steps of the grid size along the wire from its nearer end |
| Choose what snaps | The **Snap** button, or S while you move a part: its center, its terminals, its corners, or whichever is closest |
| See it from another side | **Top**, **Front** and **Side**. Each view changes only the two directions it shows, so from the top the height stays |
| Turn or delete | R, or X |
| Read about a part | Right click |
| Look around | Scroll to zoom, middle mouse to move, Home to see everything |
| Find a key | K shows all of them, and **Change Keys** on that card sets others. The tooltip of a button names its key too |

The keys follow Blender where it has one for the same thing, such as G, R, X, Shift + Tab and 7, 1 and 3 for the views. They only answer
while the mouse is over a Schematic, so Shift + A and all others stay as they are in Blender's own editors.

**Layout** and **Diagram** (or D) switch between the drawing to scale and a classic circuit diagram of the same circuit. The diagram is
spaced for reading: what shares a wire stands side by side along it, and what leads back to the source hangs below with its ground
symbol. Drag parts to order it your way, or press **Arrange** to have it done for you. That moves nothing in 3D. Parts and wires that you
add or delete there are real, though: a new part stands beside the others in 3D, and a new wire is a real cable. Wires find their own way.

Wires that only cross are not connected, even where the two tubes touch in 3D. A dot marks a real joint. Escape while you
drag puts everything back.

## Breadboard and boards

Click **Breadboard** in the bar of the node editor. It is the electrical engineering part of the add-on: you
build a circuit seen from above, and the same circuit is built in 3D at once. It uses the same simulation as the rest,
so Live, the circuit check, suggested fixes, labels, the oscilloscope and slow motion all work on it.

An empty bench offers seven ready-made circuits: Blinking Light, Button and Light, LED Dimmer, Night Light,
Motor with a MOSFET, Tank Keeper with 3D Parts, and Fading Light with an ESP32. Or drag any part onto it to start your own.

| To do this | Do that |
|---|---|
| Add a part | Open a group on the left and drag a part out of it, or click it and click a place. Shift keeps it for more |
| Grid of 3D models, or a list | The two buttons at the top of the open group. The add-on remembers your choice |
| Read about a part, a board or a wire | Right click, on a part in the group or on the board. **Back to the Breadboard** or Escape returns to the same view |
| Add a wire | Drag from a hole or pin to another one |
| Move something | Drag it. A breadboard takes its parts along, and an Uno its wires |
| Turn or delete | R, or X. Resistors, LEDs and wires turn by dragging an end |
| Press a button | Click it. Click again to let go |
| Add parts to a pin | Click a pin, a hole or the end of a wire or leg, and pick from the menu. **Add and Wire Up** also adds what the part needs, such as the resistor of an LED |
| Give a pin a job | Click the pin, then **Set Pin Rule** |
| Drive a part of the 3D scene | Click the pin, then **Wire to a 3D Part** |
| Settings | Click the part, then Settings on its card |
| Look around | Scroll to zoom (over the groups it scrolls them), middle mouse to move, Home to see everything |

Point at a hole, pin or part to see its label, and which holes are joined to it.

### The label of a pin

The **i** button in the bar sets what the label shows. Simple, Standard, Measurements and Everything are ready-made choices.

| Value | What it tells |
|---|---|
| Voltage | Measured against ground (GND) |
| Current | Through this leg, in or out. At a bare hole, through the whole strip |
| Power | Volts times amps, which is what passes this point |
| Source resistance | How much the voltage drops when you draw current here. 25 ohm means that 10 mA costs 0.25 V. A low number is a strong source, and a high one a weak signal that only an input should read |
| Signal | How a changing voltage moves, such as pulses with their duty cycle |
| Load | The current as a share of what the pin, wire or strip can take |
| Function | What the pin does now, and what it can do |
| Connected parts | What else is on the same strip |

### Backgrounds

The button next to it changes what is behind the bench and behind the nodes of the Network: White, Clear Sky, Aurora, Sakura, Dusk or Citrus, with a grid that fades out
toward the edges. The colors move slowly, and that can be turned off. They stand still when the mouse has not moved for half a minute.
The Network has the same button. Turn off **Also in the Network** there to have the background of your Blender theme. Other node editors, such as
those for shaders and geometry nodes, always keep theirs. The small dots in the Network are Blender's own grid.

**Which leg is which:** point at a part in the group, or select one on the board, to see its pinout. The legs on the board get the same
numbers and signs as the diagram, also when the part is turned.

How a breadboard works: the five holes of a short column are joined under the plastic, and so is each long red or blue line
along the edge. Parts connect when their legs share a column. The ditch in the middle keeps both halves apart.

### The boards

| Board | Pins work at | Safe amps per pin | On the breadboard |
|---|---|---|---|
| Arduino Uno R3, Mega 2560 | 5 V | 20 mA, never above 40 mA | Beside it, with wires |
| Arduino Nano | 5 V | 20 mA, never above 40 mA | Plugged in |
| ESP32 DevKit V1 and DevKitC V4, ESP32-C3 SuperMini | 3.3 V | 20 mA, never above 40 mA | Plugged in |
| NodeMCU ESP8266, Wemos D1 Mini | 3.3 V | 12 mA | Plugged in |

A pin can listen, listen with a pull-up, be on or off, blink, give PWM, fade, follow a rule ("on while pin A0 is below 2.5 V") or
follow another pin, as with a potentiometer. With the **SimBlend Controller** extension a board can also run
a real Arduino or MicroPython program.

The circuit check knows the boards. It warns about too many amps from a pin or from all pins, 5 V on a 3.3 V pin, a VIN outside its
range, more than USB or the regulator can give, a supply too low to run, and pins that decide how an ESP starts.
Suggested fixes can put a resistor or diode into the breadboard.

Pin orders, as seen from the side with the chip:

| Board | Version | Checked against |
|---|---|---|
| Mega 2560 | Rev3 | Arduino's [data sheet](https://docs.arduino.cc/resources/datasheets/A000067-datasheet.pdf) and [pinout](https://docs.arduino.cc/resources/pinouts/A000067-full-pinout.pdf) |
| ESP32 DevKitC | V4 with a WROOM module. A WROVER module keeps IO16 and IO17 for itself | Espressif's [user guide](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html) |
| D1 Mini | V3 and V4 | Which pins there are: the maker's [page](https://www.wemos.cc/en/latest/d1/d1_mini_3.1.0.html). Their order: two independent guides ([one](https://solderhub.com/en/articles/wemos-d1-mini-pinout-guide), [two](https://envistiamall.com/blogs/learn/d1-mini-esp8266-wemos-microcontroller-user-guide)), because the maker shows it only as a picture that I could not open |
| ESP32-C3 SuperMini | The common blue one with 16 pins, not the Plus | Two independent guides ([one](https://www.studiopieters.nl/esp32-c3-super-mini-pinout/), [two](https://projedefteri.com/en/blog/esp32-c3-supermini-pinout-guide/)). There is no official data sheet, and many makers |
| Nano, ESP32 DevKit V1, NodeMCU | 30 pins each | The Arduino Nano manual, the flux.ai page of the 30-pin DOIT DevKit, and a public NodeMCU pinout |

**The C3 SuperMini has its labels on the back.** Seen from there, both rows trade places. **Compare with the print on your own board
before you wire a real one**, because clones can differ. What each board uses itself and the limits of the ESP regulators are my estimates.

## Try the examples

Use a new, empty scene, because every part in a scene belongs to the same network.

- **Electricity:** a generator and a battery feed a lamp and a heater. A switch closes at frame 41.
- **Solar Power:** a solar panel charges a battery through a converter, and runs a motor and an LED. A
  cloud passes at frame 50. The motor gets stuck at frame 120 and blows its fuse about 40 frames later.
- **AC Backup:** a 60 Hz generator charges a battery through a rectifier, and an inverter runs a lamp and
  a fan motor. The generator stops at frame 81, and the lamp stays on. The oscilloscope is open.
- **Step Down:** PWM, a resistor and a capacitor bring 120 V down to 50 V for a lamp. The oscilloscope shows
  the pulses and the ripple that is left.
- **Motion Light:** a motion sensor switches a lamp through a transistor. The resistor in front of the lamp takes half
  of the volts, and glows with heat.
- **Water:** a battery runs a pump that fills a high tank, which drains through a valve.
- **Chemicals:** an acid and a base meet in a pipe and turn into salt water.

## Build your own

1. In the node editor, press Shift+A and add a part, for example a Generator. Click to put it down,
   and its simple model appears in the 3D view.
2. Drag a wire off it and let go in empty space to add what comes next, as described below. You can
   also wire existing nodes together. Blue wires carry fluid, yellow wires carry direct
   current (DC) and purple wires carry alternating current (AC).
3. Move and scale the models as you like, or use your own meshes. Meshes that touch are wired for you.
4. Press Space to play. Numbers appear as soon as two parts connect.

You can also work without nodes: use Add > Sim Part in the 3D view, or select any mesh and choose its
Type on the Sim page of the sidebar.
Save Numbers as CSV writes all values.

| Part | You set | You read |
| --- | --- | --- |
| Generator | DC or AC, volts, frequency, wave, largest amps, inner resistance | V, A, W |
| Battery | Technology, volts, charge | V, A, W, watt hours |
| Cable | Metal, wire diameter, length, amp rating | V, A, watts lost |
| Switch | Open or closed | V, A |
| Electric Load | Rated volts and watts, and whether it needs DC or AC | V, A, W |
| Solar Panel | Sunlight, volts at best power | V, A, W |
| Motor | DC or AC, rated volts and watts, load, spin-up time | V, A, W, speed |
| LED | Color, rated amps, how many in a row | V, A, W |
| Resistor | Ohms | V across it, A, W of heat |
| Capacitor | Kind, capacitance, highest volts, most ripple | V across it, A, ripple, joules held |
| Inductor | Inductance, wire resistance | V across it, A, joules held |
| Diode | Silicon or Schottky | V across it, A |
| Fuse | Rated amps, fast or slow | A, whole or blown |
| Relay | Open or closed at rest, coil volts and watts | A, coil on or off |
| DC Converter | Volts out, largest watts, efficiency | V, A, W, watts lost |
| Inverter (DC to AC) | Volts out, frequency, wave, largest watts | V, A, W, watts lost |
| Rectifier (AC to DC) | Full or half wave, smoothing | V, A, W, watts lost |
| PWM Switch | On Time, frequency, diode | V out, A, W, watts lost |
| Fluid Supply | psi, largest gpm, chemicals | psi, gpm |
| Tank | Fill, capacity, gas pressure, chemicals, sources | psi at the bottom, gallons, g/L |
| Pipe | Wall, bore, length, bends, psi rating | psi, gpm, ft/s, gallons held, g/L |
| Pump | Top psi, top gpm, direction, electric or not | psi, gpm, W |
| Valve | How far it is open | psi, gpm |
| Drain | Hole diameter | psi, gpm |

All settings can be
keyframed, for example a switch or a valve. A battery shows negative watts while it charges.
Type a wire diameter for cables, because a thick-looking cable mesh has almost no resistance.

### Live, or Calculate

**Live** is on in new scenes. Press Play or Space to let it run:

- An endless run has a clock of its own, and the flow is drawn straight into the 3D view. Blender's timeline stands still meanwhile, nothing
  in the scene has to be worked out again for each picture, and moving parts stays smooth.
- Change a setting, a wire or a mesh and it takes effect right away, also while it runs. What happened before stays as it was.
- **Restart** in the bar starts it over from zero.
- A change to how a part starts, such as the fill of a tank or the charge of a battery, sets that part again at once.
- While it is paused, **Look Back** under Simulation in Sim Config goes back up to two minutes.
- Settings and objects that are animated keep the value that they have at the frame of the timeline.
- A render doesn't show the flow of an endless run. Press **Calculate** before you render.

**Run Length**, under Simulation in Sim Config:

| Choice | What it does |
|---|---|
| Endless | The usual one. The simulation goes on for as long as it plays |
| Timeline | Runs along with the timeline of Blender and starts over whenever playback loops, so each round is the same |
| Fit Program | Runs the programs of the boards ahead, and sets the end of the timeline to where they end, or to **At Most** for those that never do |

With Timeline and Fit Program, and when **Live Keeps Its Own Time** is off, the flow is made of objects in the scene, as in a result of
Calculate. Animated settings work, and a render shows it, but each picture takes Blender longer.

When you press a button or type to a program, everything after that moment is worked out again. Outside of Endless, a press becomes a
keyframe, so the next round and a render do the same.

**Memory** limits how much the frames of Live may take, 500 MB at first. When it is full the oldest frames go, and are worked out again if you go
back to them. None of it is saved in the .blend file. Only the result of Calculate is.

**Live Accuracy**, under Accuracy and Speed in Sim Config, trades speed for quality. Fast, Balanced and Precise take 1, 2 or 8
steps per frame, and set how finely the oscilloscope draws. Low, Medium and High detail set the number
of dots and moving pieces.

**Fast Calculations**, under Accuracy and Speed in Sim Config, lets a compiled part of SimBlend work out the circuits, the pipes and the
chemistry of water. It is written in Rust, comes ready-made for 64-bit Windows and Linux, and there is nothing to install. On other
systems, or if it can't be loaded, Python does the same with the same results. On Windows it runs from a copy in
`%LOCALAPPDATA%\SimBlend\core`, so that updates can replace the add-on while Blender is open. Its source is in the folder `native`.

Circuits that don't touch each other are worked out one by one, each with time steps of its own, so a busy one doesn't slow down the rest. The Waves of the oscilloscope do the same,
and stop early where a circuit is steady or its waves repeat.

**What Takes Time**, under Accuracy and Speed in Sim Config, shows how long each part of SimBlend has kept Blender busy in the last three seconds, and how much
of Blender's time that is. While you change something or move the mouse, Live works in shorter steps, so that the window follows.
With many parts a change can take a moment to show, and the old numbers stay until the new ones are ready.

**Calculate** turns Live off, works out every frame of Length with its own number of steps, and stores the
result in the file. Use it for a final result, for the point data described at the end, or to render on a computer
without the add-on. A stored result does not change until you press Calculate again or turn Live on.

### DC and AC

Every electric socket says DC or AC, worked out from the sources that reach it. Generators can be
either. Batteries, solar panels, converters and rectifiers give DC, and inverters give AC. A plain load or cable
takes both.

A part that gets the wrong kind says so on its node, even before you calculate, and stays off. To join the two
kinds, put a Rectifier (AC to DC) or an Inverter (DC to AC) between them. Volts and amps of AC are RMS
values, the usual way to give them: 120 V mains peak at 170 V.

### Reading the nodes

An empty Network asks what you want to simulate. Electricity, Fluids, Chemistry and Structure each build a small example, and the buttons below them add a part, turn
the selected meshes into parts, or explain how it works.

- Wires run in the direction of the current, from left to right. A wire between two cables turns around by itself if it
  was drawn the other way.
- Every circuit needs a way back to its source. It is worked out for you but not built, to keep the scene simple. The
  **ground symbol** on a node shows where a leg of that part goes back, and the one on a generator is where all of them
  arrive. With AC the socket says To Neutral instead of To Ground.
- The 3D view has the same symbols, and shows the current that goes back through them. **Ground**, under Look and Labels in Sim Config, turns
  them off.
- So a capacitor at the end of a branch is not a dead end. One leg is on the cable, and the other one goes to ground.

### Cables and pipes follow

The end of a cable or pipe is anchored to the part that it touches. Move, turn or scale that part and the end goes
along, while the rest of the cable bends and gets longer or shorter. Its resistance or friction follows the new
length. Move the cable itself to take it off. **Cables Follow Parts**, under Connections in Sim Config, turns this off.

### Cables reconnect after a delete

Delete a part that sits between two cables, and the cables on both sides join again, in the same order as in the nodes. One undo
brings the part back. If you delete a cable, the gap stays, because then you probably wanted it open. **Cables Reconnect**, beside it,
turns this off. After a delete, look at the circuit check: a lamp that lost its resistor can now get too many volts.

### Using the components

- Current goes from the In side to the Out side of a diode, LED, converter, inverter, rectifier or PWM switch. Without
  wires, the Out side is where **Out Side** points, which is local +X.
- A resistor, capacitor, inductor or LED with nothing on its Out side leads back to the source. So a
  capacitor on one cable smooths the voltage there, and an LED can end a branch.
- An LED needs a resistor before it. For 12 V, one white LED and 0.02 A, that is (12 - 3.2) / 0.02 = 440 ohm.
- The **Coil** socket of a relay takes its own cable. Without nodes, touch the middle of the relay.
  It closes at 70% of its coil volts and lets go at 30%.
- A fuse carries its rated current forever. The fast kind blows after about 1 s at twice that and 0.3 s at
  3.5 times that, within the limits of a [car fuse data sheet](https://www.mouser.com/catalog/specsheets/littelfuse_littelfuse_atof_datasheet.pdf).
- A converter or inverter takes less power rather than pull its source too low. That keeps a solar panel at
  its best volts, and you get a note when the output sags for it.
- A **PWM Switch** turns DC on and off thousands of times a second. **On Time** sets the average voltage. After
  it, use an inductor or a resistor with a capacitor on the cable behind it, or connect a motor or lamp directly. It
  has a diode inside that keeps the current of an inductor going.

### Modules

A module is a finished circuit or pipe network that you can add again, in any project. Press **Modules** at the top of the node editor.

- **Add one:** drag its card into the 3D view, or open its page and press **Add to Scene**. Its parts are normal parts afterwards, so change what you
  like. Ctrl+Z takes it away. Several modules can stand in one scene.
- **Read about it:** click a card. The page tells what the module does, where to connect it, what it contains, and the voltages, sizes and flows at a glance.
  A click on a part opens its page in the Parts Guide.
- **Save your own:** press **Save Everything as a Module**, or select some parts and press **Save Selected**. Breadboards, jumper wires, cables and pipes
  between the selected parts come along. Give it a name, and if you like a line, a description, more information and your own name. Save as Module is also in
  the right click menu of the 3D view and the Network. **Edit** and **Delete** are on the page of the module.
- **Share it:** **Export** writes one file, and **Import a File** takes one in. A module can hold a program for a board, and that runs only after
  you have looked at it and allowed it.
- **Search** finds modules by any word about them, and by the parts in them.

Your modules are kept outside of your .blend files, in Blender's user folder. The add-on's preferences can point to another folder, for example one that is
synced or shared. Changes over time, such as keyframes, are not saved with a module.

19 modules are ready-made: blinking light, button and light, LED dimmer, night light, motor driver with a MOSFET, fading light on an ESP32, tank keeper, voltage
divider, RC low-pass filter, temperature alarm, solar charging station, battery backup, step down from 120 V to 50 V, motion light, pump and high tank, pump with
bypass, manifold with three outlets, grow bed loop and neutralizer.

### Extensions

Press **Sim Config** at the top of the node editor. **All Extensions** at the left opens and folds with its arrow, and lists each extension below it. Each extension has a switch, and a click on its card opens its page with settings.

- **Install from a File** takes the zip of an extension that somebody made for SimBlend. It stays off until you press **Allow and Turn On**, because its
  code can do anything on your computer that you can. If its files change later, it asks again.
- An extension that fails does not stop the others. Its page shows what went wrong, and you can copy the error for whoever made it.
- Installed extensions and their files are in a folder of their own, so an update of SimBlend leaves them alone.
- Turning SimBlend itself off in Blender's preferences forgets the settings of extensions, as Blender does with those of every add-on.

`API.md` in the zip tells how to write one.

### Parts Guide

Press **Parts Guide** at the top of the node editor, next to Network. It is a directory of all parts: what each one does, what
to use it for, where it fits best, what to watch out for, and which settings matter. Every part has its symbol from circuit
drawings and its 3D model, which grows and turns under the mouse.

- Click a part for its page, and a part under **Goes well with** to go on from there. Escape goes back, and the left and
  right arrow keys turn the pages.
- **Search** finds parts by any word on their page, such as *heat* or *dim*.
- **Add to Scene** puts the part at the 3D cursor. **Put on the Breadboard** gives it to you there, ready to be placed.
- Boards, the breadboard and small parts such as buttons, sensors and batteries have pages too.
- **Pinout** shows which leg is which and from what side the drawing is seen.
- **Specs** and **Part numbers** belong to one real part, which is named, because makers differ. **In this simulation** says where the
  add-on uses another number. The sources are under [Where the specs come from](#where-the-specs-come-from).
- The pause button stops the models from turning. **Fill Window** gives the guide the whole window.
- The question mark on a node opens the page of that part.
- A right click on a part in the Breadboard opens its page too. If a Parts Guide is open already, in another editor or window, the page opens there and the
  Breadboard stays as it is.

### Circuit check

The circuit is tested all the time while Live is on, and after every Calculate. Only fuses really break the
circuit. For everything else you get a mark on the node, in the 3D view and in the **Circuit Check** panel:

- **Yellow triangle:** something is off, but nothing breaks. A part gets less than 90% or more than 110% of its
  volts, a cable is above its safe current or uses up more than 5% of the voltage, a source or converter is at its
  limit, a battery runs empty, a fuse is too large for the cable behind it, or the ripple is above what you accept.
- **Red octagon:** something could break. More than 120% of the rated volts, twice the safe heat in a cable
  (about 1.4 times the safe amps), a capacitor above its rating or the wrong way around, an LED above 1.5 times its
  amps, a resistor above its heat limit, an overcharged battery, AC on a part for DC, or a blown fuse.

**Check** at the top of the node editor lists everything, with what to do about it. Click a name to select the
part. A cable counts by its heat over 10 seconds, so a motor that starts does not set it off. The limits
are common rules of thumb, set by me. They are no replacement for an electrical code.

### Suggested fixes

Under a finding are buttons with what would fix it, such as *Add a 440 ohm resistor*. Each idea was tried on a hidden
copy of the network first, and a button only shows up when the finding was gone and no new one came up. Press one to
do it: the parts are placed, wired and given a mesh. One undo takes it all back. If nothing passed, the node says so.

The hidden runs cover up to 1,000 frames and use the time when Blender is idle. Turn them off with **Suggest Fixes** in the
Circuit Check panel.

### Batteries: which ones recharge

Give a battery a higher voltage than its own and current flows into it. What happens then depends on its technology:

| Technology | Full at, for a 12 V battery | Harmed from | When it is full |
| --- | --- | --- | --- |
| Lithium Iron Phosphate | 13.7 V | 14.6 V | Takes no more |
| Lithium Nickel (NMC) | 14 V | 14.4 V | Takes no more |
| Lithium Titanate | 14.3 V | 15.6 V | Takes no more |
| Sodium-Ion | 16 V | 17.2 V | Takes no more |
| Lead-Acid (AGM) | 14.7 V | 16.2 V | A trickle is fine |
| Nickel-Metal Hydride | 15 V | 16.8 V | More than a small trickle heats it |
| Nickel-Cadmium | 15.5 V | 17.4 V | More than a trickle heats it |
| Vanadium Flow | 13.7 V | 14.5 V | Takes no more |
| Supercapacitor | 12.7 V | 13.8 V | Takes no more |
| Alkaline, Lithium (Single Use) | Never charge | Any charging | Can leak, burst or catch fire |

- Above the "full" voltage you get a warning, and above the "harmed" one an emergency. A big battery holds the voltage down
  until it is full, so the check looks at the voltage that it will end up at.
- A single-use battery that gets charged is always an emergency, and it does not fill up.
- The suggested fixes add a charger (a DC converter with the right voltage and power), a diode, or change the technology.
- Custom has its own Rechargeable and Full At settings.

These are rules of thumb. Lithium and lead limits follow Battery University on
[lithium-ion](https://batteryuniversity.com/article/bu-409-charging-lithium-ion) and
[lead-acid](https://batteryuniversity.com/article/bu-403-charging-lead-acid). For single-use cells see Energizer's
[answers on recharging](https://data.energizer.com/pdfs/non-rechargeable_faq.pdf) and the data sheets of an
[alkaline](https://courses.egr.uh.edu/ECE/ECE2100/Archive/Spring%202024%20Honors/E91.pdf) and a
[lithium](https://data.energizer.com/pdfs/L91.pdf) AA cell. Harm limits, trickle rates and nickel voltages are my estimates.

### Seeing the charge

Batteries and capacitors show how full they are in three ways. **Look > Charge** turns each of them on or off:

- **Bar:** a small gauge beside the part, red to green, with an arrow that points up while it charges and down while it
  empties. It also works with labels turned off.
- **In Label:** the charge as the first line of the label.
- **Fill Model:** the model itself fills up and empties, with bands that climb or sink. It works on your own meshes too.

A capacitor counts as full at its highest rated volts. In slow motion it keeps the bar that shows its swing.

### Solar panels and the light of your scene

By default you set the sunlight by hand. Turn on **Use World** on a panel to take it from the scene: Sun, Point, Spot and Area
lamps and the background, with the angle of every face, the distance, and the shadows of other objects.

- A Sun lamp of strength 1 that shines straight on the panel counts as full sun. **Full Sun** changes that for the scene.
- A Sky Texture counts as the real sun at its height, whatever its strength, because that depends on your exposure.
- The background counts for one side of the panel. An environment picture counts by its brightness in each direction.
- A panel never gives more than at 100%. The label tells the true figure, and the check warns from 150% on.
- Lamps, panels and objects that are animated with keyframes, also through parents, need no extra step. For movement by
  constraints, drivers or physics, press **Read the Light** once, and again after changes.
- Glass blocks light like a wall. Turn off Shadow under Object > Visibility for what should let light through. Glowing meshes
  and reflected light are not counted.

**Rated Watts** is what the panel gives in full sun. It starts at the most that its size allows, at 220 W per square meter, and
that number stays visible below it. Set it lower for a weaker or older panel, and its output goes down along with it, by hand
and with Use World. It cannot go above what the size allows. If you make the panel smaller than its rating needs, the size counts.

Little pieces of light rain on a panel along the direction the light comes from. Their number follows the light: 2% of
full sun shows 2% of them, and from 100% on all of them show. **Light on Panels**, under Look, Electricity Look in Sim Config, sets how many that is.

### Sensors and small parts

Sensors are stand-ins: you set what they sense, also with keyframes, and they put out the volts that a real one would.

| Sensor | Modeled on | Out |
| --- | --- | --- |
| Temperature | [TMP36](https://www.analog.com/media/en/technical-documentation/data-sheets/TMP35_36_37.pdf) | 0.5 V at 32 F, 0.01 V more for each degree C |
| Light | A GL5528 light-dependent resistor with 10,000 ohm | 0 to 3 V, more when it is brighter |
| Distance | [Sharp GP2Y0A21](https://global.sharp/products/device/lineup/data/pdf/datasheet/gp2y0a21yk_e.pdf) | About 2.4 V at 4 inches, less further away |
| Motion | HC-SR501 | 3.3 V while something moves |
| Soil Moisture | A capacitive probe | 2.8 V when dry, 1.2 V when wet |

The curves are typical ones, and real parts differ. A **Transistor** lets a small signal on its Base switch a large
current. The MOSFET kind needs almost no current for that, and the NPN kind needs a resistor of about 1,000 ohm before
its Base. A **Potentiometer** is a dial that gives a share of its volts. **Buzzer** and **Push Button** work as you
would expect.

### Light of LEDs and lamps

Every LED and every lamp has a real Blender light in its own color. Its strength follows the simulation at every frame, also while you turn a knob.

| Part | How much light | How it changes |
|---|---|---|
| LED | At 20 mA: red 2.0 lumens, yellow 2.0, green 6.0, blue 1.4, white 3.7 | In step with its current |
| Lamp | By its rated watts: 1 W about 7 lumens, 60 W 880, 100 W 1750 | With its volts to the power of 3.4, so half the volts leave a tenth of the light. It also gets redder |

The label shows the lumens. **Sim Config > Electricity Look > Real Light** has the settings. **The Model** makes the light fit the size of the model, because the
breadboard is 20 times larger than a real one. **The Real Part** gives the light of the real part in a scene of true size. **Brightness** multiplies it, and **Shadows** let
things hold it back, which takes longer to draw with many lights. For a load of your own that is a lamp, set **Gives Light** to Yes in its settings.

Rendered view shows the lights best. Material Preview needs **Scene Lights**, at the arrow beside its button. SimBlend turns it on once. The lights belong to SimBlend:
it makes them, keeps them and removes them with their part. Solar panels ignore them.

### Heat of a resistor

A resistor glows as it warms up, from a faint red shimmer to bright orange, and its node shows its temperature. The
temperature is a rule of thumb: about 300 degrees C above the room at its full rated watts. **Radiant Heat**, under Look, Electricity Look in Sim Config,
sets how strong it is drawn.

### Step Down

Select a cable, a source or a load, and press **Step Down** at the top of the node editor or under Selected Part. It
fills in the volts that come in, what the load is rated for and what it draws. Change them if you like,
choose one of three ways, and it builds the parts, already wired:

| Way | What it builds | Good to know |
| --- | --- | --- |
| PWM + Resistor | PWM switch, resistor, capacitor | Wastes as much as a plain resistor, but On Time adjusts it |
| PWM + Coil | PWM switch, coil, capacitor | What real converters do. Wastes little and holds its voltage |
| Resistor | One resistor | Simplest |

A resistor drops its voltage by turning power into heat. From 120 V to 50 V that is 58% of all power, with or
without PWM. It also only gives the right voltage at one current. The window shows both numbers before you
build. With a coil, the voltage still rises when the load is very small, and the window says from where.

**Most Ripple** is the largest ripple or noise that you accept, from its lowest to its highest point. The capacitor is
chosen for it, in sizes that are really sold. The oscilloscope shows the ripple between two dotted lines, and the
circuit check warns when it gets larger.

The new parts are built in line. The cable gets shorter, and what comes after it moves along to make room. Parts that are
animated, parented or held by a constraint stay where they are, and the cable reaches over to them.

### Oscilloscope

Press **Oscilloscope** at the top of the node editor. To keep it open next to your parts, press **Beside the 3D View** at the right of its
header, or **In a Window** for a window of its own, for example on a second screen. It is an editor like any other, so you can also pick
it from the editor menu of any area.

It shows the selected part. To keep several signals on screen, select a part and press **+ Selected**.

| Button | What you see |
| --- | --- |
| Run, Stop | Starts the signals. Stop holds the picture so that you can study it, while the scene goes on |
| Roll | The values of the last seconds, written from left to right as the scene plays |
| Waves | The true shape of AC and PWM, running past slowly. The top of the picture says how much it is slowed down |
| Whole Run | Every frame of the scene at once, with a line at the current one |

One wave of 60 Hz lasts 1/60 s, less than one frame, so nobody could see it at real speed. For Waves, the add-on works
out those moments again in tiny steps. After Calculate, with Live off, go to a frame and press **Capture at This Frame**
in the sidebar (press N) to look there. The mouse wheel over the picture shows more or less time.

**Across the part, or to ground.** Each channel says what it measures, as with the two tips of a real meter:

- *Volts across the part* is the difference between its two sides.
- *Volts In* and *Volts Out* are measured from that side to ground.

**A filter coil goes below zero, and that is right.** A coil resists every change of its current. While the PWM switch is
on, the volts across the coil push its current up. While the switch is off, the coil keeps the current going by itself, and
for that its volts turn around. In the example with 120 V in and 49 V out, it swings between about +71 V and -49 V across the
coil. Its Out side, measured to ground, stays at 49 V all the time, and that is what the lamp gets.

**Colors and hovering.** Traces have the color that the electricity has in the cables of the 3D view. Hold the mouse over a trace or
its card and that part glows in the 3D view, with a note that explains the signal. Hold it over a part or cable in the 3D view and
its trace glows. A click on a card selects the part.

### Your own default look

The pages Fluid Look, Electricity Look and Labels in Sim Config each have a panel **Default for New Files**. **Set as Default** keeps
the look that you see now, with every changed slider, and new files and new scenes begin with it. Files that you already have keep
theirs. **Use the Default Here** gives it to the open file too, and **Restore the Original Default** goes back to the look that SimBlend
comes with. The background of the breadboard and the settings of its pin labels are the same in all files anyway.

### Labels in the 3D view

Each part has a label with its values. Click one to select the part, here and in the nodes. Shift adds to the selection.

Labels of parts that you operate have a switch or a knob, so you can use them right there, also while the simulation plays:

- **Switch:** click it. Push buttons, switches, pumps, motors, generators, electric loads and motion sensors have one.
- **Knob:** drag it to the right or up for more, to the left or down for less. Hold Shift for fine steps, and press Esc to go back.
  Potentiometers, valves, PWM switches, motors (their load), solar panels (sunlight) and sensors that you set by hand have one.
- With **Remember Presses** on and a run that is not endless, what you do during playback is recorded as keyframes.

While you turn something in a run along the timeline, the 3D animation of the flow waits, and the values, the oscilloscope and the calculation go on.
The animation goes on about a third of a second after you let go. **Switches and Knobs** on the Labels page hides them.

The look is in Sim Config, under **Look** and **Labels**. Pick a style: Cards, Hologram, Plain, Neon, Blueprint,
Terminal, Paper, Glass, Dashboard, High Contrast or Names Only. Everything in it can be changed: the number of values, text size,
bold title, icons, a color for each unit, the card, its glow and corners, the line to the part, and a small graph of the volts over
the whole run. **Save as a Style** keeps your own style for all your files. **Show** limits the labels to selected parts, plus
those that the circuit check found something about.

### Slow motion

A PWM pulse lasts a few millionths of a second, so nobody can see a capacitor at work. Press **Slow Motion** at the top of the
node editor. The network stops at the current frame, and one pulse or one AC wave is stretched over 4 seconds,
again and again. **Seconds** sets how long it takes.

- The pieces in the 3D view move with the current of that very moment. While the PWM switch is on, they run
  into the capacitor. While it is off, they come back out and keep the lamp going.
- The bar beside a capacitor fills and empties with its volts. It shows only the part between the lowest and the
  highest volts, written below it, because the whole change is often too small to see.
- The oscilloscope runs along with the same moment.
- The bottom of the 3D view always says how much slower this is than real life.

Press Slow Motion again to go back to the frame you came from. It needs Live. A network without PWM or AC has nothing
to slow down.

### Simple models

Every type of part has a low poly model: a generator, battery, switch, lamp, heater, hydrant (Fluid
Supply), round and square tank, pump, valve, spout (Drain), cable and pipe, and one for each electric component. Green
terminals are for AC and yellow ones for DC.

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
| Any electric part, the Power input of a pump or the Coil of a relay | A cable |
| The output of a cable | A menu with every electric part that can follow |
| The input of a cable | A menu with sources and parts that go in line |
| Any fluid part | A pipe |
| The output of a pipe | A menu: tank, pump, valve, drain or another pipe |
| The input of a pipe | A menu: supply, tank, pump, valve or another pipe |

The new part gets a simple mesh that touches the one you dragged from. If that one had no mesh, it
gets one too. To add nodes without meshes, turn off **Make Meshes for New Parts**, under Connections in
Sim Config or in the add-on's preferences.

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
| Alkaline (Single Use) | 320 | - | 0.35 | - |
| Lithium (Single Use) | 440 | - | 0.7 | - |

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

The other electric parts have rough limits too:

| Part | Limit from its size | Where that comes from |
| --- | --- | --- |
| Electrolytic capacitor | 1.3 J per cm3 at its highest volts | A 680 uF, 450 V type of 53 cm3 in [Electronic Design](https://www.electronicdesign.com/technologies/power/article/21806817/selecting-film-or-electrolytic-capacitors-for-power-conversion-circuits) |
| Supercapacitor | 30 J per cm3 | A 3.3 Wh, 60 mm wide [Maxwell cell](https://maxwell.com/wp-content/uploads/2022/11/3003279-EN.3_DS_2.7V-3000F-Cell-BCAP3000-P270.pdf), taken as 0.4 L |
| Film capacitor | 0.3 J per cm3 | My estimate |
| Resistor | 1 W per cm2 of surface | [Free-air rating](https://www.pe2bz.philpem.me.uk/Comm01/-%20-%20Parts-NonActive/Resisters/appnotes_res_select.pdf) of 6.3 W per square inch, 300 C above the room |
| Solar panel | 220 W per m2 in full sun | Panels of 22 to 24.7% in [this 2026 list](https://www.cleanenergyreviews.info/blog/most-efficient-solar-panels) |
| Converter, inverter | 4.3 W per cm3 | A 30 W [Murata module](https://www.murata.com/-/media/webrenewal/products/power/datasheet/uls-30w.pdf) of 6.9 cm3. Boxed ones give much less |
| Motor | 1 W per cm3 | My estimate, for a servo motor |

LED voltages follow [these ranges](https://www.circuitbread.com/ee-faq/the-forward-voltages-of-different-leds).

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

### Chemistry

The **Chemistry** tab is built up as nature is: from elements to chemicals to reactions. Its menu follows that order.

- **Selected Part** is about what you selected in the 3D view: a tank, a supply, a pipe, or electrodes in a tank. It shows the pH, the temperature
  and every ion and molecule in the water at the frame that shows, in grams and in moles for each liter. It lists the reactions that the library
  knows between the chemicals that are in it, and has the settings: what goes in, temperature, fill, stirring, lid, and what is added over time.
  **Its Chemistry** in the sidebar leads here. The amounts of the ions follow from the pH, by the same constants as the simulation.
- **Periodic Table** shows all 118 elements. A bright dot marks those that are in chemicals of the library. Click one to look into its atom.
- **Atom Viewer** shows the rings of electrons of an atom. The outer one is the valence ring: filled dots are electrons, open dots are free
  places. At the left you read what the atom does because of it, at the right what it bonds with most strongly, and why. Click a partner to
  see the two bond: electrons move over, or are shared. **Chemicals with It** opens all that the library makes of the element.
- **Chemicals** holds the 126 chemicals, sorted into acids, bases, salts, metals, gases, minerals and more. Click the arrow, or the entry, to
  unfold them. Click a chemical to see it in the middle of the ring of its elements, with its category and its reactions beside it.
  The ring has the look of a benzene ring, and shows what a chemical is made of, not the true shape of the molecule.
- **Reactions** holds the 108 reactions, sorted by what happens. Click one to read why, how fast, and what comes out in numbers.
  Press **Try It in a New Tank** to see it in the scene.
- **Cycles of Nature** shows how nitrogen, carbon, sulfur and others move through water, rock, air and life.

**Web of Reactions** on the page of a chemical shows the reactions around it, and what goes in and comes out. Click a chemical at the edge,
and the web grows on from there. Drag to move, use the wheel to zoom, Backspace to go back.

Bond strengths are for two atoms alone, as a gas at 25 °C, in kJ/mol, and come from the table by Yu-Ran Luo in the CRC Handbook of Chemistry
and Physics. In a solid or a larger molecule the numbers differ: carbon and oxygen alone hold with 1,076, each of the two bonds in CO₂
with about 800. Some rare pairs are left out of the list. Gives, takes and shares are simplified: real bonds lie in between.

The facts on elements come from the package mendeleev by Lukasz Mentel (MIT license), which takes them from the CRC Handbook of Chemistry
and Physics and the IUPAC. For elements that decay, the weight is that of the longest lived form.
The pause button in the header stops the light that moves by itself.

Put two or more chemicals in the glass at the bottom to try them. When the library knows no reaction between them it says
**Unknown**, and they stay as they are. Nothing is made up.

**In the scene** every tank has *Added chemicals*, in grams for each liter. From those, the simulation works out:

- pH, and which form each chemical has at that pH
- what dissolves, and what turns solid, floats, and settles
- gases that bubble out. Turn on **Sealed** and they build up pressure instead
- heat that a reaction gives or takes, and the temperature of each tank
- how well the water conducts electricity

Chemicals, heat and floating solids travel through pipes with the fluid. **Electrodes** in a tank connect it to a circuit: a current
splits water or plates metal, and two metals in the right liquids give a voltage. A resistor with **Heats** set to a tank warms it.
On the breadboard, the pH, temperature and conductivity sensors look at a tank, so a board can dose or heat.

**Colors:** set *Fluid Color* to True Colors, pH or Warmth under Look in the sidebar.

**Slow reactions,** such as rust or bacteria, need a higher Time Scale. At 86400, each second shows a day.

**How exact is it?** Equilibrium and heat come from published tables, and pH came within 0.16 of PHREEQC, a standard program
of water chemists, for 12 of 13 test solutions. Copper sulfate was 0.34 off. Many speeds are estimates, and so are the numbers of bacteria. What it leaves out:

- Density and thickness of the liquid do not change with what is in it, and solids do not clog pipes
- Metals held in complexes, except a few common ones
- Water does not boil or freeze. It stops at 100 C
- Electrodes do not wear away, and bacteria do not grow
- Algae always have light
- How to make dangerous things is left out on purpose. Warnings about gases are there because real mixtures can harm you

Sources: the WATEQ4F database of the USGS, tables of the CRC Handbook, Sander's list of Henry constants, and the waste water models
that the Aquaponics extension lists.

**Your own reactions:** under **My Reactions** in the Chemistry tab, write reactions such as `HCl + NaOH -> NaCl + H2O`. Formulas give the molar
mass, and you get a warning when an equation does not balance. A reaction is Instant or has
a rate, for amounts in mol/L and time in seconds.

### Looks

**Look** sets how the fluid and the electricity are drawn, each with its own style. The sidebar has the styles, and Sim Config
has every slider and color of them. Everything there works at once, also during playback and
without starting over. The motion still follows the calculated levels, flow and direction.

In the sidebar, click the picture to choose a style from the gallery, or use the arrows next to it to go through them.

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
  and **Reach** sets how far lightning and waves swing out. Waves are only a look:
  the oscilloscope shows the calculated ones.
- A battery fills up to its charge in every style that shows its inside.
- **Inside tanks and pipes** and **Moving along** can be mixed freely, for example liquid with arrows.
  The sliders below them set speed, amount and size. Finer settings are in the folded sections.
- **Surprise Me** makes up a new look. The plus button saves the current look under a name, and it then
  appears in the gallery for all your files. The round arrow puts a changed style back. Saved styles are
  lost when you remove the add-on, but not when you update it.
- **Signals**, the usual color of electricity, gives the flow a new color after every part that changes it, the same as
  on the oscilloscope. A switch, fuse or relay only lets it through, so the color stays.
- **Color** chooses what the calculated colors show: pressure, flow, watts lost, the mixture, or one
  chemical. Own Color replaces them with your color, as Lava and Slime do. Choosing what the fluid shows
  turns Own Color off again.
- **Show** turns the numbers, the contents, the moving pieces and the see-through walls on or off.
- Electricity that was calculated before 0.7.0 needs one new calculation before it can use the styles.

### Sources and extensions

The core only moves things and lets chemicals react. You add what makes or uses them:

- **Sources and uses:** give any tank rows such as `NH3`, 2 g/h, or `O2`, -5 %/h. Save writes the
  tank's rows and the scene's reactions to a small file, and Load adds them to another tank.
- **Extension packs:** extensions that give tanks more to do, such as Aquaponics with fish, biofilters
  and plants. The core works without any of them.

`PACKS.md` inside the zip explains both, including how to write a pack.

### Scripts, JSON and other add-ons

**Save Setup as JSON** and **Load Setup from JSON**, under Simulation in Sim Config, write and build a whole network and breadboard as text. If something in a file is wrong, nothing
changes and you see what it is. Scripts and add-ons can also build, change, simulate, check and repair. `API.md` explains it.

## Structures and loads

The **Structure** tab shows how much of their strength beams, columns, slabs and walls use.

The list at the left has these pages, with all pieces and how hard they work below them:

- **Results** shows the bending, the forces and the numbers of the piece that you click.
- **Add a Piece** begins with **Stock Sizes**: pick one from the list or type a part of its name, set the length and add it. Every size is the real one, so a 2x4 is
  1.5 x 3.5 in. It keeps the length that you set, wherever it goes. Below are columns, beams, slabs, walls, loads and two examples. A click builds one onto the selected piece: a beam lies down on a column, a
  column goes below a beam or slab with the length that fits, and everything else stands on top. **Goes Where It Fits** at the top switches to the 3D
  cursor instead. **My Own Meshes** takes the meshes that you selected in the 3D view.
- **Selected Piece** changes its material, size, loads and joints, duplicates it, leaves it out or deletes it. **Size** swaps a beam or column for another one
  that is sold. It keeps its length, its direction and the place of its foot or underside, and lumber stays the kind of wood that it is.
- **Joints** puts nails, screws, lag screws and bolts where two pieces touch, and shows what they do to the wood or steel around them. See below.
- **Theory Materials** holds printed plastics: what was measured, its sources, and your own test results.
- **Settings** holds what is shown, what counts as a load, the ground and the accuracy.

**Snap Builder**, at the top of both pages, brings pieces in line. While you move one with the mouse, the 3D view shows in blue what it lines up with and in pink
where it will be. When you let go, it goes there: first face to face, then edge to edge, then corner to corner. What lies on something stays on it, and the
ground counts too. Undo takes back only the last bit, a second undo the whole move. **Snaps From** sets how close it has to be. A turned piece has no
parallel faces, so it goes by its nearest corner. Places that you type into the sidebar are left alone.

The sizes come from PS 20 for dry lumber, ANSI 117 for western glued beams, the AISC Manual for W shapes and square tubes, and ASME B36.10 for schedule 40 pipe. The
round corners of rolled steel are left out, so a beam weighs up to 2% less than its name says. Posts of 6x6 and larger are not in the list, because other strengths
are published for them.

Pieces that touch are joined. What stands on the ground is held by it, as a column on its footing.

A piece that **lies** on the ground rests on it along its whole length, by the method that engineers use for this, a beam on an elastic foundation: the ground
is a bed of springs (Winkler's model, with Hetenyi's solutions) that only pushes, so a piece can also lift off or tip over. **Ground Is**, under Settings, sets how
hard it is: a hard floor, gravel, silty sand, clay or soft clay. The soils come from table 2-2 of the US Department of Defense's guide for slabs on the ground (UFC).

**Materials**

| Kind | Which | Rules |
| --- | --- | --- |
| Steel | A992, A36, A913 grade 65, tube A500 grade C, pipe A53 grade B | AISC 360 |
| Stainless steel | Type 304. The lowest of the three curves for columns counts for every shape | AISC 370 |
| Aluminum | 6061-T6 | Aluminum Design Manual |
| Wood | Douglas fir, southern pine, spruce-pine-fir, glulam 24F-V4 | NDS |
| Reinforced concrete | 3,000, 4,000 and 6,000 psi | ACI 318 |
| Masonry without steel | Clay brick, concrete block with filled cores | TMS 402 |

**Theory materials**

PLA and PETG from a filament printer and Anycubic's plant-based resin have no building code, so they stand apart. Every number was measured and names its source, which you can
open from the page. Nothing is guessed: what no one measured says so, and is counted with a value that is on the safe side.

- Each strength is a range, from the weakest to the strongest average found for solid prints. A piece shows how much of its **breaking** strength it uses as a weak print and as a strong
  one. **Count With** picks the end that the colors and the bending follow. There is no safety margin in these numbers.
- **How it is printed** matters most: along the layers or across them for PLA and PETG, and the layer height for resin.
- **Add a result** takes your own bend, pull or press tests, or a known value. For a bend test, lay a printed bar on two supports, hang weight on its middle, and enter how far it
  went down and where it broke. Strength is 3 F L / (2 b d^2) and stiffness F L^3 / (4 b d^3 s), as in ASTM D790.
- One or two results can only widen the range. From three on they replace it: the range is then where 95% of your next prints should lie (the prediction interval of the NIST handbook, on logarithms).
- With five strengths and three stiffnesses, **Move to the Main List** puts the plastic beside steel and wood. It then counts with the low end of your range.
- Results are saved in the file and on your computer, so **Get My Saved Results** brings them into another scene.
- Not counted: heat, sunlight, hollow infill, notches, and how long the load stays. Plastic under a lasting load goes on bending. In one study printed PLA under 15 MPa broke after
  1.2 to 2.3 hours, and a piece that is pulled harder than that says **Not for long**. For PETG and the resin I found no such numbers.
- Between and across the layers, shear is counted with 58% of the strength when pulled (von Mises), and columns with Johnson's and Euler's formulas.

**Joints**

Pieces that touch count as one piece, as if glued or welded, until you give the joint fasteners. **Joints** lists every place where pieces touch, and below it how hard its fasteners
work. Click one there, or select both pieces in the 3D view.

- **Fewest Nails**, **Fewest Bolts** and so on find the smallest number that holds what the joint carries. **Nail Every Joint** does it for the whole structure.
- The picture from the side of the heads shows where the wood is strained. The glow is a sketch of the way stress runs around a loaded hole: further along the fibers than across them, and
  strongest where the fastener presses. Orange lines show where the wood would split. The 3D view shows the same at every joint.
- The cut shows how the fastener bends and where it crushes the wood, for the way in which the joint would give way first.
- **Splitting** compares the distances to the edges, to the ends and to each other with those of the wood standard. A crack itself is not simulated.
- A hole also makes a board weaker. Bolts and lag screws take their width out of it, and the piece shows that in its results.

Wood follows the NDS: the yield limit equations (12.3), pull-out (12.2), distances (12.5 and its commentary), several in a row (11.3.6), tear-out (appendix E) and the
shear beside a joint (3.4.3). Steel to steel follows AISC 360, J3. Nails are common wire nails, wood screws and lag screws are of low carbon steel, bolts in wood are A307 and bolts between steel
A325 with threads in the joint. Joints give a little, with the slip of Eurocode 5, table 7.1, so the load spreads as it would. The wood is dry and the load lasts ten years, as for a
floor. Friction and glue beside fasteners are not counted. Each place where two pieces touch counts on its own, so a bolt through three boards is two joints.

A long mesh works as a beam or column, a flat one as a slab or wall. Lumber and profiles from the list are beams and posts, also when they are short. The cross-section is measured from the mesh, so an I-beam or a tube
counts as what it is. The colors in the 3D view go from ice blue over violet to pink at 100% of the allowed strength, and orange beyond it. The bending is
drawn up to 200 times larger than it is, and the box in the 3D view says how much. **Bending** in the page tells how a load tries to fold the beam, and **Shear** how it tries to slice it.

- **Load on Top** and **Used As** put an even load on a slab, such as 40 lb/ft2 for a home.
- **Weight** makes a mesh something that rests on the structure. Weights can stand on each other.
- **Push** is a force in the direction of an arrow.
- **Weigh the Tanks:** tanks of the fluid simulation weigh as much as is in them at the moment.
- **Sideways Push** is a simple stand-in for wind or an earthquake.
- **Hinged Ends** lets the joints of a piece turn, as with a single bolt.

100% is what designers in the US allow, not where it breaks: steel holds about 1.7 times that, and lumber about 2.1 times. **This is for learning
and for trying ideas. Have an engineer check anything that people will stand on or under.**

## How it calculates

- Electricity uses Ohm's law and conservation of current. The return path is assumed, so one cable per
  connection is enough. A load acts as a fixed resistor.
- Capacitors, inductors and motors remember their state from step to step. While they change, a step is split
  into up to 64 parts with a second order method (Alexander, 1977). What is faster than that shows as one jump.
- AC is worked out with complex numbers, so capacitors and inductors shift the current as they should.
  Rectifiers use the average of their output, and Waves uses real diodes and real waves.
- PWM switches are worked out as an average for each frame. The add-on solves the circuit once with the switch
  on and once with it off, so heat and current are those of the real pulses. Waves
  follows every pulse. In my tests the two agreed within about 1%, and the ripple within about 12%.
- Pipes use Darcy-Weisbach friction (Colebrook, and laminar flow at low speed). A valve has the loss of a
  gate valve from the handbooks: K is 0.15 open, 2.1 half open and 17 a quarter open. Pumps
  follow a curve from top pressure at no flow to no pressure at top flow.
- The network solver is the kind used for water supply networks.
- The numbers are worked out on the processor, and the graphics card draws them. A usual network takes one to five
  milliseconds per frame, so there is little to gain. Blender's graphics card programs also work with about 7
  digits. With that precision, a test chain of 1,500 parts was up to 0.5 V off. The Aquaponics pack
  needs about 80 milliseconds per frame, because of its chemistry.

- Structures use linear finite elements, as building software does: beams with bending, stretching, twisting and shear, and slabs of small
  rectangles (MITC4). The limits follow AISC 360 (steel), the NDS (wood), ACI 318 (concrete) and TMS 402 (brick), without their special cases.
- In water, ions trade H+ and hold on to each other as pairs, with constants of the USGS. What they conduct follows
  from Debye, Hueckel and Onsager, with the size of the ions.

## Check the accuracy yourself

In the Sim tab, open **Accuracy Check** and press **Check the Numbers**. A hidden Blender builds over 200 small circuits,
pipes and mixtures and compares them with independent answers. That takes under a minute, and your scene is not
touched. **Open Report** then shows every number, what was expected, how far off it is and where to look it up.

The expected values come from handbooks, from laws that you can work out by hand, or from four free programs. Their input
files are in the `proof` folder of the add-on, so you can run them too:

| File | Program |
|---|---|
| `circuits.cir` | [ngspice](https://ngspice.sourceforge.io): `ngspice -b circuits.cir` |
| `loops.inp` | [EPANET](https://www.epa.gov/water-research/epanet) of the US EPA |
| `frames.py` | [OpenSees](https://opensees.berkeley.edu) of UC Berkeley: `pip install openseespy`, then `python frames.py` |
| `solutions.pqi` | [PHREEQC](https://www.usgs.gov/software/phreeqc-version-3) of the USGS, with `phreeqc.dat` |

Known to be off: solutions above about 1% of salts whose ions have two charges conduct up to 35% too little
(the report marks these as known limits), and trisodium phosphate 20 to 50% too much. The ripple of a
rectifier comes out up to 10% too high. A slab on slim legs bends about 3% too little at normal detail.

## What is simplified

- Pipes are always full, so they do not fill up or run dry. A pipe can show a negative pressure.
- Battery voltage stays the same from full to empty, also for supercapacitors, and batteries do not
  age, heat up or lose charge over time.
- One fluid per scene, at one temperature. Chemicals do not change its density or thickness.
- A generator only gives current and never takes it back, like most power supplies. For a coil and a capacitor that swing
  freely, use a battery.
- Behind a rectifier without a capacitor, only resistors and loads that lead straight to ground get the extra heat of the humps.
- AC has one phase, and all AC sources in a network swing together. AC motors draw current in step with the
  voltage. There are no transformers.
- PWM switches lose power in their resistance and diode, but not from the switching itself.
- In the Whole Run, the current into a rectifier is given as if it were a clean sine. Its real pulses, which are
  taller, show in Waves. Motor speed, fuses and relays do not change within Waves.
- LEDs, motors and capacitors never break. No pressure waves or bursting pipes.
- A pin that drives a 3D part shares its ground with it, so there is no isolation between the two.
- Each long line of a breadboard is joined from end to end. On some real ones it is split in the middle.
- Pulses of several pins of a board start together, and a pin has a fixed inner resistance.
- Each tank is evenly mixed and treated as straight-sided between its bottom and top.
- A full tank spills, and what spills leaves the calculation.
- Chemicals react in tanks and pipes, but sources and extension packs only act in tanks.
- While an extension pack runs the chemistry, your own reactions do not run in that scene.
- Structures are calm and elastic: nothing swings, cracks, yields or falls, and columns stand on footings that never sink. Pieces are straight. A joint shows that it is overloaded, but it does not come apart.
  Long beams that could tip over sideways, welds, wind and earthquake rules are not checked, and neither are fasteners in concrete, masonry, aluminum and plastic. Reinforced concrete is taken to
  have 1% of steel on the pulled side, and stirrups.
- Structures show in the 3D view, not in renders.
- Particle speed is for looks. The numbers do not depend on it.

## Where the specs come from

- Light of LEDs: typical candela and angles in the data sheets of Cree C503B-RCN, ACN, GCN, BCN and C513A-WSN, summed over the beam. An LED of another make can give several times more or less.
- Light of lamps: a No. 47 miniature lamp, and the lamps of 7 to 150 W in the handbook of the Lighting Research Center. The exponents are those of Fink and Beaty's *Standard Handbook for Electrical Engineers*.

The numbers and leg orders in the Parts Guide follow these pages, mostly the makers' own data sheets. **Compare with the sheet of the part you
really have before you wire it**, because two parts with nearly the same name can have their legs the other way around.

| Part | Source |
|---|---|
| LED | [Vishay TLUR5400](https://wwwlegacy.vishay.com/docs/83055/tlur540.pdf), and [SparkFun](https://learn.sparkfun.com/tutorials/polarity/diode-and-led-polarity) for the flat side |
| Push button | [Omron B3F](https://engineering.purdue.edu/ece477/Archive/2008/Spring/S08-Grp12/datasheets/B3F-1000.pdf), and [Parallax](https://learn.parallax.com/node/2520) for the joined legs |
| NPN transistor | [onsemi BC547](https://www.onsemi.com/pdf/datasheet/bc546-d.pdf) with a [second guide](https://www.pcbasic.com/blog/bc547_pinout.html) for the side it is seen from, [2N3904](https://www.montana.edu/aolson/ee503/2N3903-D_onsemi.pdf), [2N2222](https://www.bestpcbs.com/blog/2026/08/2n2222-pinout/) |
| MOSFET | [Infineon IRLZ44N](https://www.infineon.com/assets/row/public/documents/24/49/infineon-irlz44npbf-datasheet-en.pdf) |
| Temperature sensor | [Analog Devices TMP36](https://dept.aem.umn.edu/~./faculty/flaten/ArduinoIntroSlides/Data%20Sheets/TMP35_36_37.pdf), and [NYU](https://itp.nyu.edu/physcomp/tmp36/) for the flat side |
| Light sensor | [GL55 series](https://cdn.shopify.com/s/files/1/0699/1344/4452/files/GL55_Series_Photoresistor.pdf) |
| Distance sensor | [Sharp GP2Y0A21YK0F](https://course.ccs.neu.edu/cs4610/s13/docs/gp2y0a21yk0f.pdf) |
| Motion sensor | HC-SR501: [guide](https://envistiamall.com/blogs/learn/hc-sr501-pir-motion-detector-sensor-module-user-guide), [sheet](https://cdn.shopify.com/s/files/1/0015/7571/4865/files/datasheet.pdf) |
| Soil sensor | DFRobot SEN0193: [page](https://wiki.dfrobot.com/sen0193/), [sheet](https://www.brain.rcast.u-tokyo.ac.jp/aad/wp-content/uploads/2024/12/SEN0193_Web.pdf). I could not read the order of its pins there |
| Relay | [Songle SRD](https://cdn.shopify.com/s/files/1/0695/1347/8453/files/SRDsongle.pdf), and [JLCPCB](https://jlcpcb.com/blog/relay-pinout-guide) for the places of the pins |
| Diode, rectifier | [onsemi 1N4001](https://www.onsemi.com/pdf/datasheet/1n4001-d.pdf), [bridge](https://www.farnell.com/datasheets/1876698.pdf) |
| Resistor, potentiometer | [Yageo CFR](https://www.mouser.com/datasheet/2/447/Yageo_LR_CFR_1-1670055.pdf), [Bourns 3386](https://www.farnell.com/datasheets/3360955.pdf) |
| Capacitor, inductor | [Nichicon at RS](https://uk.rs-online.com/web/p/aluminium-capacitors/5200867), [Bourns RLB0914](https://www.farnell.com/datasheets/1647944.pdf) |
| Terminal block | [Phoenix Contact 1935161](https://www.phoenixcontact.com/us/products/1935161/pdf) |
| Liquid sensors | Level: DFRobot [KIT0139](https://wiki.dfrobot.com/Throw-in_Type_Liquid_Level_Transmitter_SKU_KIT0139) and [SEN0550](https://wiki.dfrobot.com/sen0550/). Flow: [YF-S201](https://cdn.shopify.com/s/files/1/0058/3145/8904/files/yf-s201_sea.pdf). Pressure: [DFRobot SEN0257](https://wiki.dfrobot.com/sen0257/) |
| Fuse, switch | [Littelfuse 217](https://www.farnell.com/datasheets/3097901.pdf), [E-Switch 100](https://www.digikey.com/en/products/detail/e-switch/100SP1T1B1M1QEH/378819) |
| Buzzer, bulb, motor | [Same Sky](https://www.sameskydevices.com/product/resource/cmi-1295-0585t.pdf), [bulb](https://www.farnell.com/datasheets/3191329.pdf), Pololu ([motor](https://www.pololu.com/catalog/product/1117), [specs](https://pololu.com/product/77/specs)) |
| Batteries | [Energizer 9 V](https://www-users.york.ac.uk/~mjf5/zergling/Datasheet/E522.pdf), [AA](https://data.energizer.com/pdfs/E91_Max_NA.pdf), [LiPo](https://www.mouser.com/datasheet/2/737/LiIon2000mAh37V-932768.pdf) |
| Breadboard, jumpers | [BB830](https://ci.mines-stetienne.fr/m-info/iot/docs/Breadboard-BB830.pdf), [Adafruit 758](https://www.adafruit.com/products/758) |
| Step-down, supply, inverter | [TI LM2596](https://www.ti.com/product/LM2596), [Mean Well LRS-150](https://octopart.com/part/mean-well/LRS-150-12), Victron ([120 V](https://www.solar-electric.com/victron-phoenix-12-500-120v-nema-5-15r-inverter.html), [230 V](https://www.victronenergy.com/upload/documents/Datasheet-Inverter-VE.Direct-250W-1600W-230V-EN.pdf)) |
| Solar panel, cable | [Renogy 100 W](https://uk.renogy.com/cdn/shop/files/RNG-100D-SS_V2.1.pdf), [Southwire](https://cabletechsupport.southwire.com/tile/3/spec/10003/?country=US) |
| Pump, pipe, valve, tank | [Shurflo 2088](https://assets.freshwatersystems.com/images/skvxfhchi3wsmu9p29is/2088-554-144.pdf), [pipe](https://images.thdstatic.com/catalog/pdfImages/ab/ab068ab2-9aa3-4a6e-a641-6f4a9304f8d8.pdf), [Spears](https://www.spearsmfg.com/V-4-files/016_Utility%20Ball%20Valves.pdf), [Rubbermaid](https://rubbermaidcommercial.com/material-handling/farm-garden/stock-tanks) |

The legs of the soil sensor, distance sensor and relay stand in a different order on the breadboard here than on the real plug. Their pinouts say so.

## Data for other tools

`Electric Network` and `Fluid Network` (`flow_kind = "FIELD"`) hold every frame in the mesh after Calculate,
in order, so an attribute reshapes to `(flow_frames, flow_points)`. Geometry nodes keep the
current frame. Point attributes: `flow_value` (0 to 1, the shown quantity), `flow_potential`
(V or psi), `flow_rate` (A or gpm), `flow_part` (index into `flow_part_names`), `flow_size`,
`flow_color`, and `chem_<name>` in g/L.
Live, they hold the current frame only, without the `chem_` attributes.
While a pack runs, only its main chemicals and the color chemical become attributes. The CSV has all.
