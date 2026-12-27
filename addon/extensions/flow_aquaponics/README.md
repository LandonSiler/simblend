# Aquaponics Pack for Flow Network 0.1.0

Adds fish, biofilters and plants to the tanks of the Flow Network add-on (0.3.0 or newer).

## Install

Install the newest Flow Network zip first, then this zip the same way: Edit > Preferences > Add-ons,
arrow menu at the top right, Install from Disk. The controls appear in the Flow tab.

## Use

1. For a ready-made loop, press Aquaponics under Examples. It covers 30 days of tilapia, bacteria
   and lettuce. It takes about 10 to 25 seconds, and Blender does not respond meanwhile.
2. For your own, select a tank and choose Fish Tank, Biofilter or Grow Bed from its extension menu.
3. Set Seconds per Second to 86400 to show one day in each second, then press Calculate.

- Each tank shows pH, ammonia, nitrite, nitrate, oxygen, alkalinity, phosphorus, potassium, iron
  and solids, plus fish, plant and harvest weight. Nitrogen values are in mg/L of nitrogen, like
  most test kits.
- Warnings name the day and tank where a limit was first passed, such as toxic ammonia.
- Added chemicals can be an additive such as `potassium_bicarbonate`, `calcium_carbonate` (crushed
  shell), `iron_dtpa` or `salt`, or a formula such as `NaHCO3`.
- To color the water by one substance, choose One Chemical under Display.

## What is simplified

- Fish, plants and bacteria are not drawn. You see their numbers and the water's color.
- The chemistry runs in tanks, not inside pipes. Light is a daily average, and fish do not die.
- Long time steps blur fast changes. In the example, four times more Chemistry Steps moved the final
  ammonia from 0.52 to 0.43 mg/L. The other readings moved by about 1%, and nitrite by 7%.

The values come from `aquaponics.json`, which gives a source for each one or marks it as an estimate.
How much water each filter media lets through is also an estimate.
