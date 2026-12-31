# What is new

## 0.40.0
- Labels in the 3D view have switches and knobs. Click to press a button or to turn a pump off, and drag to turn a potentiometer, a valve or the value of a sensor. Shift turns finely, and Esc goes back. During a run that is not endless they are recorded like presses on the breadboard.
- Turning something during playback is smooth. Before, every small turn built the whole simulation anew. Now it goes on with the new value, the oscilloscope and the values stay live, and the 3D animation waits until you let go.
- Changes that you make during playback always count from the next frame. On slow computers they could take up to two seconds.
- Set as Default, on the pages for the look of the fluid, the electricity and the labels: new files begin with your look. Files that you already have keep theirs, and there is a way back to the original.
- A label stays on its side of the part while its values change, so it no longer jumps away from the mouse.

## 0.39.0
- The structure no longer stands still for good. With some places of a weight, a point on the ground went back and forth between touching and lifted without an end, that led to an error, and Blender never called the update again. It settles now, in fewer steps than before, and no error can stop the updates of the structure, the simulation or the circuit check.
- SimBlend Assistant, and AI apps that you connect, can look at the whole scene: every object that you see with its place, size, turn and corners, and which pieces touch, overlap or leave a gap, in millimeters. Before, they only saw circuits, pipes and tanks.
- Looking changes nothing in the scene. They get a short list first and ask for more only where it matters.
- For developers: `look()` in the API.

## 0.38.1
- Pieces that stand on each other are no longer shown as not held when a heavy load sits at one end, when a frame is tall and narrow, or when the ground is soft. The pieces did touch. Rounding in the solver made them look free to move.
- Not Held says which it is: a piece that touches nothing, or pieces that touch but would tip over or slide away.
- A short piece of lumber or a short steel profile is a post, not a wall. It is checked for buckling now. Before, a 4 ft 2x10 was left out of Buckles At.
- Shear is left out where a load goes straight through a beam into the post below it, as timber design does.
- The curves of Results stay flat where there is only rounding to show.

## 0.38.0
- Cost: pieces shorter than a board show their own length. Two 4 ft pieces used to be listed as two 8 ft ones.
- Cost has a Buying List: the cheapest set of boards for all lumber pieces, and which piece is cut from which board. Two 4 ft pieces come from one 8 ft board, and six from two 12 ft or three 8 ft boards, whichever costs less. Lost in Each Cut sets how much length the saw takes away.
- Add a Piece starts with stock sizes: lumber from 2x4 to 4x12, glued beams, steel beams, tubes and pipes, aluminum tubes and concrete columns, at their real sizes and at the length that you choose.
- Selected Piece has a list to change the size of a placed piece, for example a 2x4 into a 2x6. It keeps its length, its direction and its foot. Slabs and walls have common thicknesses.
- Materials, sizes and uses are lists that you can search. Click, type a few letters and press Enter.
- Selected Piece is shorter: material and size, what it carries, and how it is joined, in one panel each.
- Snap Builder: turn it on, and a piece that you move lines up with the pieces near it by faces, edges and corners. The 3D view shows where it will go before you let go.

## 0.37.0
- The Oscilloscope explains itself while there is nothing to measure. Three cards show how direct current, alternating current and fast switching look as a line, and each builds an example and shows its signals.

## 0.36.0
- The menus of Structure, Chemistry, Modules and Parts Guide always list the pages that extensions add, such as Cost, however low the view is. A menu that is longer than its view scrolls with the mouse wheel, and an arrow at its foot shows that it goes on.
- In a low view, the menu of Sim Config opens one list at a time. Click All Extensions, Look or the arrow of Simulation to open that one.
- Prices: each field shows the price that counts, in gray while it is the listed one, in place of 0. Empty a field to go back to the listed price. Update Prices also stands in the Latest Prices panel, below its explanation.
- An empty Network begins with a question: What do you want to simulate? Electricity, Fluids, Chemistry and Structure each build a small example that you can change. Below them you can add a part, use the selected meshes, or read how it works.
- The menus of the Breadboard and of Modules have a symbol for each entry.

## 0.35.0
- Sim Config is made for someone who opens it for the first time. The simulation has a page for each field: Electricity, Fluids, Chemistry and Structure, besides Connections, and Accuracy and Speed. Each page begins with a picture of how that field works, lists its parts in your scene and explains the words that it uses.
- Every setting of the simulation, of a part and of a structure has a symbol, says in plain words what it does, and when to change it.
- Simulation, the first page, shows the four steps from a mesh to a result. The speed of time can be picked as a minute, an hour or a day for each second of playback.
- Selected Part sorts its settings into what it does, limits, losses, size and direction. The types of parts are grouped by what they are for, and each value has its name.
- In a low editor, the menu of Sim Config opens only the list that you are in, so that nothing is cut off.

## 0.34.0
- Extensions can add pages of their own to every tab: Network, Breadboard, Oscilloscope, Parts Guide, Chemistry, Structure and Modules. They stand under Extensions in the menu at the left, or in the header where there is no room for a menu. They can also add panels beside the settings of a selected piece or part.
- New extension that comes with SimBlend: Prices. Structure > Cost tells what the material of a structure costs, by piece and by material. Each listed price has its source and month, and you can type your own over it.
- Update Prices moves the listed prices along with the producer price indexes of the US government. It needs no account and no key, and the last prices stay when you are offline.

## 0.33.0
- Chemistry: Selected Part, a page about the tank, supply or pipe that is selected in the 3D view. It shows its pH on a scale, its temperature, and every ion and molecule in it with its amount, and follows the simulation as it plays.
- The same page lists what reacts in it, and has its chemical settings: what goes in and how much, temperature, fill, stirring, lid, and what is added each hour. Click another tank on the page to go on to it.
- Its Chemistry, in the sidebar below the selected part, opens that page.
- Chemistry: in a narrow view, buttons at the top replace the menu that has no room there.

## 0.32.0
- Every open view keeps its own page. With two Structure views you can have Results in one and Add a Piece in the other. The same goes for every other SimBlend tab, with its own scroll position, zoom and selection of what is shown.
- The simulation, its settings and the results stay shared, so a change in one view shows in all of them at once.
- Structure: the diagrams and numbers of Results no longer crowd each other in a narrow view.

## 0.31.0
- Structure: Theory Materials, a page for printed plastics that no building code covers: PLA, PETG and plant-based resin. Each strength is a range from a weak to a strong print, measured, with links to its sources.
- Pieces of plastic show how much of their breaking strength they use as a weak and as a strong print, by the way they are printed.
- Add your own bend, pull and press tests. From three results on they replace the published range, in the numbers and in the 3D view. With enough of them, the plastic can move to the main list.
- Add a Piece has a printed bar and a printed plate, and small pieces are measured in inches or millimeters.
- Structure: a hinged beam on a rock or another fixed support no longer counts as loose.

## 0.30.0
- The sidebar of the 3D view has one short page, Sim, instead of Sim and Look: run and check, the main settings of the selected part, and the look.
- Everything else moved into the tabs. Sim Config now has pages for Simulation, Selected Part, Fluid, Electricity and Labels, with sliders, color fields and explanations.
- Your own reactions are in the Chemistry tab under My Reactions, and the example scenes are in the Modules tab.
- All Settings, below each part of the sidebar, opens the matching page.
- Structure: a piece that lies on the ground now rests on it along its whole length, by the standard method for this (a beam on an elastic foundation). Before, it was held at separate points and seemed to sag between them. It can also lift off or tip over, and you choose how hard the ground is.
- Structure: nine more materials with published rules: high-strength steel, steel tube and pipe, stainless steel, southern pine, spruce-pine-fir, two more strengths of concrete, and concrete block.
- The Accuracy Check has six more rows for this, against Hetenyi's formulas, OpenSees and Timoshenko.
- Structure: a wide load on a beam is spread evenly by length, and the 3D view says how many times larger the bend is drawn.

## 0.29.0
- The Chemistry tab now follows nature's order: the periodic table first, then the chemicals that its elements form, then their reactions.
- New Atom Viewer: the rings of electrons of every element, with the valence ring, what it bonds with most strongly, and why. Click a partner to see the two bond.
- Each chemical has a page that shows it in a ring of its elements, with its category and reactions.
- Chemicals are sorted into acids, bases, salts, metals, gases, minerals and more. Reactions have a place of their own, sorted by what happens.

## 0.28.0
- The Structure tab has a menu of its own: Results, Add a Piece, Selected Piece and Settings. Everything can be done there, without the sidebar.
- New pieces place themselves: beams lie on columns, columns go below beams and slabs with the length that fits, and loads stand on top. You can turn that off.
- Change the size, material and loads of a piece with buttons, duplicate it, leave it out or delete it.
- Breadboard, Oscilloscope and Parts Guide are now together in the tab Electric, which opens the one that you used last.
- Extensions is now called Sim Config. All Extensions opens and folds, with each extension below it, and all entries have icons.

## 0.27.1
- Large structures are worked out many times faster, above all on Windows, and Blender's window no longer waits for them.
- Not held pieces are now all named, not only some of them.

## 0.27.0
- New tab Structure: meshes that touch become beams, columns, slabs and walls, and you see how much of their strength they use and how they bend.
- Seven materials, from steel and lumber to reinforced concrete and brick, with the limits that US building codes set.
- Tanks weigh as much as is in them, also while the fluid simulation fills or drains them.
- Ready-made beams and columns, loads for homes, offices and more, sideways pushes, and two example structures.
- The Accuracy Check now covers loads too, against OpenSees, the steel and wood codes, and textbook formulas.

## 0.26.0
- Every simulation was compared with handbooks and with three independent programs: ngspice, EPANET and PHREEQC. What was off is fixed.
- New in the Sim page: Accuracy Check compares over 200 results with their sources on your PC and opens a report with links.
- More exact: capacitors and coils that change fast, valves that are partly open, wire, heat behind a bare rectifier, pH with calcium, magnesium and copper, gypsum, oxygen in water, and how well solutions conduct.
- Partly closed valves now let much less through than before, as real ones do. Chemistry also runs about twice as fast.

## 0.25.0
- The interface runs much more smoothly, above all with many parts. Results and look are the same as before.
- Live works in short steps, so changing a setting no longer freezes the window. While the mouse moves, the simulation gives way to it.
- All tabs draw faster, as they reuse what has not changed.
- New in the Sim page: Speed shows how much of Blender's time SimBlend uses.

## 0.24.0
- Chemistry is now a web of glowing hexagons. Click a chemical and its reactions grow out of it, drag to move, zoom with the wheel.
- A periodic table with all 118 elements. Every element leads to its chemicals, and every chemical to its elements.
- Parts Guide, Modules, Extensions and Updates share the new holographic look, with see-through panes and moving light.

## 0.23.0
- Chemistry: a new tab with 126 chemicals and 108 reactions, how they lead to each other, and a glass to try mixtures in.
- Tanks and pipes know pH, temperature, gases and solids. Mixtures change color, bubble, turn cloudy and settle.
- Electrodes split water, plate metal and make batteries. Resistors warm tanks. A board can read pH, temperature and salt.
- Nine new modules, such as Splitting Water, Copper Plating and pH Keeper.

## 0.22.0
- SimBlend finds newer versions on GitHub, in your Downloads folder or in another folder, and installs them when you press a button.
- The version from before is kept, and you can go back to it.

## 0.21.0
- Flow Network is now SimBlend. Settings, modules and scenes stay.
- The Network has the same background as the Breadboard.
