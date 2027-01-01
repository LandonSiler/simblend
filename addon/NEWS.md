# What is new

## 0.51.1 (2027-01-01)
The oscilloscope follows your hand again
- While you turn a potentiometer, a valve, a motor or another knob, the values, the lights and the oscilloscope follow at once. Since 0.51.0 they waited until you let go.
- Dragging a value in the settings, such as a resistance, shows in the oscilloscope while you drag.
- In Waves, the pulses on the screen get wider and narrower while you turn.
- A signal of zero is a flat line at zero, no longer a magnified rounding error.

## 0.51.0 (2027-01-01)
Live runs without the timeline
- Live has a clock of its own now, and the flow is drawn straight into the 3D view. Blender no longer updates the scene for every picture, so it runs smoothly and parts can be moved while it plays. All looks work.
- It goes on for as long as you like, and the timeline stands still. Play, Space and the buttons work as before.
- Look Back, under Simulation in Sim Config, shows the last two minutes again while it is paused.
- Objects and settings that are animated stand still while Live runs. They move after Calculate, or with Live Keeps Its Own Time switched off.
- A render needs Calculate first. SimBlend offers it after a render without the flow.
- The freeze after moving a part is gone for the most part, also in large scenes.

## 0.50.0 (2027-01-01)
Moving parts is smooth
- While you move a part, only the cables that hang on it are worked out again. Before, every cable in the scene was checked at each step.
- After you let go, only what changed is built again, most of it in small pieces. The long freeze in scenes with many parts is mostly gone.
- Playback no longer checks cables while nothing moves.
- Labels find their places faster. With more than 20 labels, their numbers change up to ten times a second during playback.

## 0.49.0 (2027-01-01)
The oscilloscope works out its waves faster
- Waves and slow motion work out each separate circuit by itself. A circuit that stays steady takes only a few steps.
- Once the waves of a circuit repeat, they are worked out only once. The picture stays the same.
- Each pulsing circuit now shows the same waves beside others as it does alone. Before, scenes with many capacitors kept a small swing that was not real.
- Live has less to prepare for every step, above all with boards.

## 0.48.0 (2027-01-01)
Scenes with many circuits run much faster
- Circuits that don't touch each other are now worked out one by one, each with time steps of its own. Before, one busy circuit, such as a motor driver that pulses, made all the others go through its small steps too.
- The more separate circuits a scene has, the more it helps.
- A circuit now gives the same numbers beside others as it does alone.

## 0.47.0 (2027-01-01)
Faster calculations, by a compiled part written in Rust
- Circuits, pipes and the chemistry of water are worked out by compiled code. The results are the same, and nothing has to be installed.
- The more parts a scene has, the more it helps. Breadboards with many parts gain the most.
- After you move or change a part, the animation is built anew faster.
- Fast Calculations, in Sim Config under Accuracy and Speed, shows whether it is at work and turns it off. Then Python does the same.

## 0.46.1 (2027-01-01)
Wires join other wires on the grid
- On the Schematic page, a wire that starts or ends on another wire goes where that wire meets the grid.
- On a slanted or curved stretch that misses the grid, it goes to steps of the grid size along the wire, counted from its nearer end.

## 0.46.0 (2027-01-01)
The sim views in windows of their own, with a home page and themes
- Open Sim View opens the views in a window of their own. Move it to another screen, and open as many as you like: right click a view in the menu to open it in a new one.
- A menu at the left leads to every view, with play, Live, options and themes at its bottom. It gets narrow in a small window.
- Home asks what you want to simulate, builds an example, and shows what is in your scene.
- Themes: Hologram, Night Hologram, Studio, or the colors of your Blender theme. Load one from a file, or make your own.
- The Sim tab in Blender keeps the 3D view and Sim Config. To have the views as tabs there again, turn on Views in Blender's Editors in Sim Config, Theme and Windows.
- Modules can be dragged from a sim window into the 3D view of the main window.

## 0.45.0 (2026-12-31)
A key for everything on the Schematic page
- Shift + A opens a menu with all parts at the mouse. Type a few letters to find one, then click where it goes.
- Every button of the page has a key now. Its tooltip names it, and K shows all keys on one card.
- G moves the selected parts with the mouse, 7, 1 and 3 look from the top, the front and the side, E opens the settings of a part, F uses the first suggested fix.
- Change Keys on that card sets other keys. In Blender's own node editors nothing changes.

## 0.44.0 (2026-12-31)
A classic circuit diagram of your scene, at one click
- The Schematic page has a switch: Layout is the drawing to scale, Diagram is the same circuit as in a textbook, with ground symbols and joints. It arranges itself.
- Drag parts to order the diagram your way, or press Arrange. The parts in 3D stay where they are.
- Parts and wires that you add or delete in the diagram are real ones, in 3D too. It works for pipes, pumps and tanks as well.
- Shaping a cable or moving its end no longer changes its height: each view changes only the two directions that it shows. Before, a loose end dropped to the height of the 3D cursor.
- Parts snap to the grid by their center, a terminal or a corner, whichever is closest. The Snap button, or S while you move a part, chooses one of them.
- Ctrl + drag on a wire adds a point and bends the wire there. Drag a point to move it, Ctrl + click a point to take it away.
- A branch stays straight when the wire that it is on moves along the grid.

## 0.43.0 (2026-12-31)
Build circuits and pipes as a schematic, and the 3D scene follows
- The Electric tab has a new page Schematic: your scene as a drawing to scale, with the standard symbols and live values. Drag parts in, move and turn them, and they move in 3D at once.
- Sizes and distances are in the units of your scene, metric or imperial.
- Shape wires as you like: pull them, push many at once with a brush, smooth them, or lock everything to a grid. A wire on the page is the real cable of the scene.
- It works for pipes, pumps and tanks too, and shows the scene from the top, the front or the side.
- Wires that only cross are not connected. Drag the end of a wire onto another wire to join them.
- Cables and pipes remember the line that they follow, so they keep a round shape when parts move.

## 0.42.1 (2026-12-31)
Moving and resizing parts no longer stutters
- While you move, turn or resize a part, the calculation waits. It takes over the new size a quarter of a second after you are done, from the moment that shows. Before, every small step on the way started a new simulation.
- This counts for all parts, for the mouse and for values that you drag in a panel. During playback the values go on with the old size meanwhile.

## 0.42.0 (2026-12-31)
LEDs and lamps give real light, and undo no longer crashes
- Every LED and lamp has a real light in its own color that follows the simulation. Turn a knob up and it gets brighter, also while the timeline plays.
- The amount comes from data sheets: a common LED gives 1.4 to 6 lumens at its rated current, a 100 W lamp 1750. Lamps get redder and much dimmer with less voltage. The label shows the lumens.
- The light fits the size of the model, because the breadboard is 20 times larger than a real one. Sim Config > Electricity Look > Real Light has this, the brightness, shadows and an off switch.
- SimBlend turns on Scene Lights once in Material Preview, because the lights would not show there. Rendered view shows them best.
- Undo and Redo no longer crash Blender after placing, deleting or connecting parts. SimBlend kept links to parts that the undo had taken away. All connections come back with the undo.
- The old separate add-ons Controller, Assistant and Aquaponics from before 0.20 are turned off by themselves, and the newer ones in SimBlend take their place with your settings. While they were on, presets such as the LED Dimmer still showed the old blinking program.
- Boards on which the blinking program was only opened, or that come from a file opened later, get their own program too.
- A preset with a board works from its very first frame again, instead of starting dark.

## 0.41.1 (2026-12-31)
The code of a preset is the code that runs
- Every ready-made circuit with a board now shows and runs one program that does its job, such as the LED Dimmer. Before, opening Code put an unrelated blinking light on the board. Files that were saved with it are put right when you open them.
- Pin rules and code go together: change a pin rule and the program is written again, until you edit it yourself. Without a C++ compiler, the board follows its pin rules, which do the same.
- Boards no longer turn into fog when you choose another electricity look.
- Pin names such as A0 and D1 now mean the right pins in C++ sketches for the NodeMCU, the D1 Mini and the ESP32-C3.
- A pin rule that reads a pin with its pull-up on and nothing plugged in now reads high, as a real board does.

## 0.41.0 (2026-12-30)
Nails, screws and bolts, and this version history
- Structure has a page Joints: put nails, wood screws, lag screws or bolts where two pieces touch, or let SimBlend find the fewest that hold. Without fasteners, pieces that touch count as one, as before.
- The holes show their stress. A glow in the page and in the 3D view shows where the wood or steel around each fastener is strained, a cut shows how it bends, and orange lines show where the wood would split because it sits too close to an edge.
- Loads, bending and results count the joints: they give a little, and bolt holes make a board weaker. Wood follows the NDS, bolts in steel AISC 360. Splitting is judged by the distances of the wood standard. A crack is not simulated.
- Updates has a version history back to the first version, with dates. It works without internet.
- For developers: `fasten()` in the API, and joints in `structure()`.

## 0.40.0 (2026-12-30)
Controls on 3D labels, smooth turning, default looks
- Labels in the 3D view have switches and knobs. Click to press a button or to turn a pump off, and drag to turn a potentiometer, a valve or the value of a sensor. Shift turns finely, and Esc goes back. During a run that is not endless they are recorded like presses on the breadboard.
- Turning something during playback is smooth. Before, every small turn built the whole simulation anew. Now it goes on with the new value, the oscilloscope and the values stay live, and the 3D animation waits until you let go.
- Changes that you make during playback always count from the next frame. On slow computers they could take up to two seconds.
- Set as Default, on the pages for the look of the fluid, the electricity and the labels: new files begin with your look. Files that you already have keep theirs, and there is a way back to the original.
- A label stays on its side of the part while its values change, so it no longer jumps away from the mouse.

## 0.39.0 (2026-12-30)
No more freezing, and an assistant that sees the scene
- The structure no longer stands still for good. With some places of a weight, a point on the ground went back and forth between touching and lifted without an end, that led to an error, and Blender never called the update again. It settles now, in fewer steps than before, and no error can stop the updates of the structure, the simulation or the circuit check.
- SimBlend Assistant, and AI apps that you connect, can look at the whole scene: every object that you see with its place, size, turn and corners, and which pieces touch, overlap or leave a gap, in millimeters. Before, they only saw circuits, pipes and tanks.
- Looking changes nothing in the scene. They get a short list first and ask for more only where it matters.
- For developers: `look()` in the API.

## 0.38.1 (2026-12-30)
Stacked pieces hold
- Pieces that stand on each other are no longer shown as not held when a heavy load sits at one end, when a frame is tall and narrow, or when the ground is soft. The pieces did touch. Rounding in the solver made them look free to move.
- Not Held says which it is: a piece that touches nothing, or pieces that touch but would tip over or slide away.
- A short piece of lumber or a short steel profile is a post, not a wall. It is checked for buckling now. Before, a 4 ft 2x10 was left out of Buckles At.
- Shear is left out where a load goes straight through a beam into the post below it, as timber design does.
- The curves of Results stay flat where there is only rounding to show.

## 0.38.0 (2026-12-30)
Stock sizes, Snap Builder and Buying List
- Cost: pieces shorter than a board show their own length. Two 4 ft pieces used to be listed as two 8 ft ones.
- Cost has a Buying List: the cheapest set of boards for all lumber pieces, and which piece is cut from which board. Two 4 ft pieces come from one 8 ft board, and six from two 12 ft or three 8 ft boards, whichever costs less. Lost in Each Cut sets how much length the saw takes away.
- Add a Piece starts with stock sizes: lumber from 2x4 to 4x12, glued beams, steel beams, tubes and pipes, aluminum tubes and concrete columns, at their real sizes and at the length that you choose.
- Selected Piece has a list to change the size of a placed piece, for example a 2x4 into a 2x6. It keeps its length, its direction and its foot. Slabs and walls have common thicknesses.
- Materials, sizes and uses are lists that you can search. Click, type a few letters and press Enter.
- Selected Piece is shorter: material and size, what it carries, and how it is joined, in one panel each.
- Snap Builder: turn it on, and a piece that you move lines up with the pieces near it by faces, edges and corners. The 3D view shows where it will go before you let go.

## 0.37.0 (2026-12-29)
An oscilloscope that explains itself
- The Oscilloscope explains itself while there is nothing to measure. Three cards show how direct current, alternating current and fast switching look as a line, and each builds an example and shows its signals.

## 0.36.0 (2026-12-29)
Start page and menus that scroll
- The menus of Structure, Chemistry, Modules and Parts Guide always list the pages that extensions add, such as Cost, however low the view is. A menu that is longer than its view scrolls with the mouse wheel, and an arrow at its foot shows that it goes on.
- In a low view, the menu of Sim Config opens one list at a time. Click All Extensions, Look or the arrow of Simulation to open that one.
- Prices: each field shows the price that counts, in gray while it is the listed one, in place of 0. Empty a field to go back to the listed price. Update Prices also stands in the Latest Prices panel, below its explanation.
- An empty Network begins with a question: What do you want to simulate? Electricity, Fluids, Chemistry and Structure each build a small example that you can change. Below them you can add a part, use the selected meshes, or read how it works.
- The menus of the Breadboard and of Modules have a symbol for each entry.

## 0.35.0 (2026-12-29)
Sim Config by field, in plain words
- Sim Config is made for someone who opens it for the first time. The simulation has a page for each field: Electricity, Fluids, Chemistry and Structure, besides Connections, and Accuracy and Speed. Each page begins with a picture of how that field works, lists its parts in your scene and explains the words that it uses.
- Every setting of the simulation, of a part and of a structure has a symbol, says in plain words what it does, and when to change it.
- Simulation, the first page, shows the four steps from a mesh to a result. The speed of time can be picked as a minute, an hour or a day for each second of playback.
- Selected Part sorts its settings into what it does, limits, losses, size and direction. The types of parts are grouped by what they are for, and each value has its name.
- In a low editor, the menu of Sim Config opens only the list that you are in, so that nothing is cut off.

## 0.34.0 (2026-12-29)
Extension pages in every tab, and prices
- Extensions can add pages of their own to every tab: Network, Breadboard, Oscilloscope, Parts Guide, Chemistry, Structure and Modules. They stand under Extensions in the menu at the left, or in the header where there is no room for a menu. They can also add panels beside the settings of a selected piece or part.
- New extension that comes with SimBlend: Prices. Structure > Cost tells what the material of a structure costs, by piece and by material. Each listed price has its source and month, and you can type your own over it.
- Update Prices moves the listed prices along with the producer price indexes of the US government. It needs no account and no key, and the last prices stay when you are offline.

## 0.33.0 (2026-12-29)
Selected part in Chemistry
- Chemistry: Selected Part, a page about the tank, supply or pipe that is selected in the 3D view. It shows its pH on a scale, its temperature, and every ion and molecule in it with its amount, and follows the simulation as it plays.
- The same page lists what reacts in it, and has its chemical settings: what goes in and how much, temperature, fill, stirring, lid, and what is added each hour. Click another tank on the page to go on to it.
- Its Chemistry, in the sidebar below the selected part, opens that page.
- Chemistry: in a narrow view, buttons at the top replace the menu that has no room there.

## 0.32.0 (2026-12-29)
Independent views
- Every open view keeps its own page. With two Structure views you can have Results in one and Add a Piece in the other. The same goes for every other SimBlend tab, with its own scroll position, zoom and selection of what is shown.
- The simulation, its settings and the results stay shared, so a change in one view shows in all of them at once.
- Structure: the diagrams and numbers of Results no longer crowd each other in a narrow view.

## 0.31.0 (2026-12-29)
Theory materials
- Structure: Theory Materials, a page for printed plastics that no building code covers: PLA, PETG and plant-based resin. Each strength is a range from a weak to a strong print, measured, with links to its sources.
- Pieces of plastic show how much of their breaking strength they use as a weak and as a strong print, by the way they are printed.
- Add your own bend, pull and press tests. From three results on they replace the published range, in the numbers and in the 3D view. With enough of them, the plastic can move to the main list.
- Add a Piece has a printed bar and a printed plate, and small pieces are measured in inches or millimeters.
- Structure: a hinged beam on a rock or another fixed support no longer counts as loose.

## 0.30.0 (2026-12-29)
One Sim category, soft ground, more materials
- The sidebar of the 3D view has one short page, Sim, instead of Sim and Look: run and check, the main settings of the selected part, and the look.
- Everything else moved into the tabs. Sim Config now has pages for Simulation, Selected Part, Fluid, Electricity and Labels, with sliders, color fields and explanations.
- Your own reactions are in the Chemistry tab under My Reactions, and the example scenes are in the Modules tab.
- All Settings, below each part of the sidebar, opens the matching page.
- Structure: a piece that lies on the ground now rests on it along its whole length, by the standard method for this (a beam on an elastic foundation). Before, it was held at separate points and seemed to sag between them. It can also lift off or tip over, and you choose how hard the ground is.
- Structure: nine more materials with published rules: high-strength steel, steel tube and pipe, stainless steel, southern pine, spruce-pine-fir, two more strengths of concrete, and concrete block.
- The Accuracy Check has six more rows for this, against Hetenyi's formulas, OpenSees and Timoshenko.
- Structure: a wide load on a beam is spread evenly by length, and the 3D view says how many times larger the bend is drawn.

## 0.29.0 (2026-12-29)
Chemistry built up from the elements
- The Chemistry tab now follows nature's order: the periodic table first, then the chemicals that its elements form, then their reactions.
- New Atom Viewer: the rings of electrons of every element, with the valence ring, what it bonds with most strongly, and why. Click a partner to see the two bond.
- Each chemical has a page that shows it in a ring of its elements, with its category and reactions.
- Chemicals are sorted into acids, bases, salts, metals, gases, minerals and more. Reactions have a place of their own, sorted by what happens.

## 0.28.0 (2026-12-29)
Tabs and menus in a new order
- The Structure tab has a menu of its own: Results, Add a Piece, Selected Piece and Settings. Everything can be done there, without the sidebar.
- New pieces place themselves: beams lie on columns, columns go below beams and slabs with the length that fits, and loads stand on top. You can turn that off.
- Change the size, material and loads of a piece with buttons, duplicate it, leave it out or delete it.
- Breadboard, Oscilloscope and Parts Guide are now together in the tab Electric, which opens the one that you used last.
- Extensions is now called Sim Config. All Extensions opens and folds, with each extension below it, and all entries have icons.

## 0.27.1 (2026-12-29)
Faster structures on Windows
- Large structures are worked out many times faster, above all on Windows, and Blender's window no longer waits for them.
- Not held pieces are now all named, not only some of them.

## 0.27.0 (2026-12-29)
Structures and loads
- New tab Structure: meshes that touch become beams, columns, slabs and walls, and you see how much of their strength they use and how they bend.
- Seven materials, from steel and lumber to reinforced concrete and brick, with the limits that US building codes set.
- Tanks weigh as much as is in them, also while the fluid simulation fills or drains them.
- Ready-made beams and columns, loads for homes, offices and more, sideways pushes, and two example structures.
- The Accuracy Check now covers loads too, against OpenSees, the steel and wood codes, and textbook formulas.

## 0.26.0 (2026-12-29)
Accuracy check
- Every simulation was compared with handbooks and with three independent programs: ngspice, EPANET and PHREEQC. What was off is fixed.
- New in the Sim page: Accuracy Check compares over 200 results with their sources on your PC and opens a report with links.
- More exact: capacitors and coils that change fast, valves that are partly open, wire, heat behind a bare rectifier, pH with calcium, magnesium and copper, gypsum, oxygen in water, and how well solutions conduct.
- Partly closed valves now let much less through than before, as real ones do. Chemistry also runs about twice as fast.

## 0.25.0 (2026-12-28)
Smoother and lighter
- The interface runs much more smoothly, above all with many parts. Results and look are the same as before.
- Live works in short steps, so changing a setting no longer freezes the window. While the mouse moves, the simulation gives way to it.
- All tabs draw faster, as they reuse what has not changed.
- New in the Sim page: Speed shows how much of Blender's time SimBlend uses.

## 0.24.0 (2026-12-28)
Hexagon web and periodic table
- Chemistry is now a web of glowing hexagons. Click a chemical and its reactions grow out of it, drag to move, zoom with the wheel.
- A periodic table with all 118 elements. Every element leads to its chemicals, and every chemical to its elements.
- Parts Guide, Modules, Extensions and Updates share the new holographic look, with see-through panes and moving light.

## 0.23.0 (2026-12-28)
Chemistry
- Chemistry: a new tab with 126 chemicals and 108 reactions, how they lead to each other, and a glass to try mixtures in.
- Tanks and pipes know pH, temperature, gases and solids. Mixtures change color, bubble, turn cloudy and settle.
- Electrodes split water, plate metal and make batteries. Resistors warm tanks. A board can read pH, temperature and salt.
- Nine new modules, such as Splitting Water, Copper Plating and pH Keeper.

## 0.22.0 (2026-12-28)
Updates with one button
- SimBlend finds newer versions on GitHub, in your Downloads folder or in another folder, and installs them when you press a button.
- The version from before is kept, and you can go back to it.

## 0.21.0 (2026-12-28)
New name, SimBlend
- Flow Network is now SimBlend. Settings, modules and scenes stay.
- The Network has the same background as the Breadboard.

## 0.20.0 (2026-12-28)
Extensions
- Aquaponics, the controller and the assistant come in one file with the core, which loads them itself.
- Extensions by others can be installed from a file. They run only once you allow it.

## 0.19.0 (2026-12-28)
Modules
- Modules tab with 19 ready-made circuits and pipe networks. Save, export and use your own again.
- The oscilloscope is a tab.
- The assistant can add and save modules.
- Scenes with many separate circuits are worked out about 6 times faster.

## 0.18.0 (2026-12-28)
One simulation, programs and an assistant
- Breadboard, Network and 3D view show the same simulation, so boards control 3D parts.
- Boards run Arduino C++ and MicroPython, once you allow it, with code view, serial monitor and Open in Editor.
- An AI assistant in a small chat bubble. The same tools are open to other AI apps, and Claude Desktop connects with one button.
- Click a pin to add parts there.
- Live keeps playing past frame 250, and Fit Program sets the timeline. A memory limit keeps live results small.
- For developers: an API and a JSON format to build, check and run circuits.

## 0.17.0 (2026-12-28)
Parts grid, pinouts and specs
- Breadboard parts in a grid of 3D models, or as a list.
- Pinouts on the breadboard and in the guide, with specs and real part numbers.
- Right click opens the Parts Guide at that part.
- More room in the menus and the guide.

## 0.16.1 (2026-12-28)
Board pins checked
- The order of all board pins was checked against published pinouts. Four pin names of the ESP32 DevKitC were corrected.
- Pins that the memory chip uses say to leave them alone.

## 0.16.0 (2026-12-28)
Breadboard and boards
- Breadboard seen from above, with the same circuit in 3D.
- Eight Arduino and ESP boards with simple pin jobs.
- Six ready-made circuits.

## 0.15.0 (2026-12-28)
Rolling oscilloscope
- Waves roll by smoothly, and each line says what it measures.
- Cables have the colors of their lines on the oscilloscope.
- Solar panels have an adjustable wattage.

## 0.14.0 (2026-12-28)
Charge displays and sunlight
- Charge bars and models for batteries and capacitors.
- Each battery technology has its own rules for charging, and there are two new kinds for single use.
- Solar panels can read the lamps and the background of the scene.

## 0.13.0 (2026-12-28)
Parts Guide and new labels
- Parts Guide with a page for each of 28 parts.
- Labels in the 3D view in 11 styles. A click selects their part.

## 0.12.0 (2026-12-28)
Slow motion
- One pulse is slowed down to last seconds.
- A bar shows how a capacitor fills and empties.
- Ground and the current that returns through it show in the 3D view.

## 0.11.0 (2026-12-28)
Suggested fixes and sensors
- Tested fixes with one button. One undo takes them back.
- Ground symbols on nodes.
- The ends of cables and pipes follow the parts that they touch.
- New parts: five sensors, transistor, dial, buzzer and push button.
- Fixed a wire that was drawn backwards.

## 0.10.0 (2026-12-27)
Circuit check and Step Down
- Warnings and emergencies on nodes and in the 3D view, with a list.
- Step Down lowers the voltage to a value and a ripple that you choose.
- The oscilloscope opens beside the 3D view or in its own window.

## 0.9.0 (2026-12-27)
Live mode
- No Calculate step: changes count while it plays, and the coming frames are worked out in Blender's spare time.
- Settings for accuracy and detail.
- Calculate stays, to store a final result.

## 0.8.0 (2026-12-27)
DC, AC and an oscilloscope
- New parts: resistor, capacitor, inductor, diode, LED, fuse, relay, motor, solar panel, DC converter, inverter and rectifier.
- DC and AC are marked, and a part with the wrong kind says why it is off.
- Oscilloscope in the node editor.

## 0.7.0 (2026-12-27)
Power styles and low poly models
- Ten animated styles for electricity, such as Lightning and Sine Wave.
- A low poly model for every part. Your own meshes still work.

## 0.6.0 (2026-12-27)
Drag off a node to add the next part
- A wire dropped in empty space adds the next part, with a mesh and already connected.
- A short menu opens where there is a choice.
- Fixed a crash after an update with a network open.

## 0.5.0 (2026-12-27)
Sim workspace and nodes
- A Sim workspace beside Layout.
- A node for each mesh and a wire for each connection, with live numbers.
- A picture gallery for the looks of fluids, and Surprise Me.

## 0.4.0 (2026-12-27)
Animated fluid styles
- Ten styles, such as Clear Water, Blocks, Neon Pulse and Lava.
- Speed, waves, bubbles, color, glow and opacity can be changed, and looks saved as presets.

## 0.3.0 (2026-12-27)
Movement core and packs
- The core only moves energy, fluids and chemicals. Fields such as aquaponics are packs, and the first one brings fish, biofilters and plants.
- The size of a mesh sets the limits of tanks, pipes, cables and batteries, with a switch for unrealistic amounts.
- Nine battery technologies, or your own.
- Your own sources for any tank, saved as files.

## 0.2.0 (2026-12-27)
A network of many meshes
- Each mesh is a part: generator, battery, cable, switch, tank, pipe, pump or valve.
- Real units: volts, amps, watts, psi and gallons per minute.
- Parts connect by touch, by links that you choose, or both.
- Mixtures in g/L, with reactions that you can write. Numbers can be saved as CSV.

## 0.1.0 (2026-12-27)
The first version
- Electricity, chemicals or fluids move through one mesh.
- Results are stored and played back as moving points.
