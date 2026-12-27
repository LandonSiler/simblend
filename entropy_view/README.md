# Entropy View 0.1.1

A Blender add-on that shows entropy inside an object and how it changes over time.
It needs Blender 4.5 or newer.

## Install

1. In Blender, open Edit > Preferences > Get Extensions.
2. Open the menu at the top right (the down arrow) and choose Install from Disk.
3. Pick `entropy_view-0.1.1.zip`. You can also drag the zip into the Blender window.

## See the sample

1. In the 3D viewport press N and open the Entropy tab.
2. Click Add Sample Object. The viewport switches to Material Preview.
3. Press Space to play. Two substances stir together, and the bright region
   (mixed, high entropy) grows from the boundary into the dark regions (pure).

Set the scene end frame to about 250 to see most of the mixing.

## Use it on your own object

1. Select a closed mesh and click Show Entropy Inside.
2. Set Input to Attribute, then choose the Source object and the Attribute.
   The source can be any mesh or point cloud with a float stored on its points.
   Leave Source empty to read from the object itself.
3. Set Value Min and Max to the values that mean 0% and 100%, or click
   Fit Range to This Frame.

If the object already has a result from the flow add-on, it is picked for you
(attribute `flow_value`). You can hide the flow dots and still see the entropy.
Other source objects that use modifiers must stay visible, in the viewport and
in renders, because Blender does not calculate hidden objects.

Move the slice with Axis and Position. Position can be keyframed. Dots fill the
part behind the slice. Click the color bar to change the colors.
Remove View deletes the display and puts your object back as it was.

## What "entropy" means here

The input is treated as a fraction c, from 0 to 1, of one substance in another.

- **Mixing entropy** (default): `-(c log2 c + (1-c) log2(1-c))`. It is 0 where
  the spot is pure and 1 where it is half and half. It was chosen because it
  needs only one value per point, has a fixed 0 to 1 scale, and in a closed
  object it can only rise in total as things mix.
- **Entropy production**: `|gradient of c|^2 / (c (1-c))`. It shows where mixing
  is happening right now. The colors use a brightness setting, not a unit.
- **Mixed so far** is the average mixing entropy divided by the value it would
  have if everything were spread evenly.

For electricity the same formula is applied to the charge level. It then shows
how evenly charge is spread, not the heat made by the current.

## Guesses and limits

- Speeds in the sample are chosen to look good. They are not measured values.
- Values between source points are blended from the four nearest points.
- The object can move, rotate and scale. If its shape is edited, click Rebuild.
  Shapes that deform during the animation are not supported yet.
- Uneven scale is ignored in the entropy production measure. Apply scale first.
- Adding a view turns on Render > Lock Interface, because the display changes on
  every frame.
- Duplicating an object that has a view is not supported. Remove the view first.
