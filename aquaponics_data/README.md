# Aquaponics chemical and reaction set 0.1.0 (first draft)

The starter set for the Blender add-on's fluid tracker. It follows fish food through fish, waste,
bacteria and plants, and keeps count of every element on the way.

- `aquaponics.json`: all the data, with a source or "estimate" on each entry
- `chemistry.py`: works out one container's water over time (plain Python, no install needed)
- `test_chemistry.py`: the checks, run with `python3 test_chemistry.py`

## What is in it

- **Gas:** Dissolved oxygen; Carbon dioxide, bicarbonate and carbonate; Hydrogen sulfide; Methane
- **Nitrogen:** Total ammonia (NH3 + NH4+); Nitrite; Nitrate; Urea
- **Macronutrient:** Phosphate; Potassium; Calcium; Magnesium; Sulfate
- **Salt:** Sodium; Chloride
- **Micronutrient:** Chelated iron (Fe-DTPA); Free ferrous iron; Manganese; Zinc; Copper; Boron (boric acid); Molybdenum
- **Organic:** Dissolved organic carbon
- **Tap water:** Free chlorine; Chloramine; Thiosulfate (dechlorinator)
- **Solid waste:** fish waste and uneaten food, tracked separately for carbon, nitrogen, phosphorus, potassium, calcium, magnesium, sulfur, sodium, chloride, iron, manganese, zinc, copper, boron, molybdenum
- **Living:** Algae; Ammonia-oxidizing bacteria (Nitrosomonas type); Nitrite-oxidizing bacteria (Nitrospira, Nitrobacter); Heterotrophic bacteria; Fish, live weight; Plants, dry weight; Harvested plants, dry weight
- **Mineral:** Calcium carbonate (limestone, shell, coral); Calcium phosphate scale; Iron hydroxide (rust floc)

**Reactions:** Ammonia to nitrite; Nitrite to nitrate; Bacteria eat dissolved organics with oxygen; Nitrate to nitrogen gas where oxygen is low; Sulfate to hydrogen sulfide in dead zones; Organics to methane in dead zones; Die-off of ammonia bacteria; Die-off of nitrite bacteria; Die-off of heterotrophic bacteria; Algae grow on ammonia; Algae grow on nitrate; Algae die and break down; Urea to ammonia; Hydrogen sulfide back to sulfate; Methane escapes; Free iron rusts out; Chelated iron breaks down; Chlorine gasses off; Chloramine breaks down; Thiosulfate removes chlorine; Thiosulfate removes chloramine; Copper sticks to solids and biofilm; Zinc sticks to solids and biofilm; Manganese sticks to solids and biofilm; waste solids release each of 15 elements. Limestone and calcium phosphate dissolve and form.

**Fish foods:** Tilapia grow-out pellet, 32% protein; Low-protein omnivore pellet, 28%; Fry and fingerling crumble, 45%; Trout pellet, 42% protein; Prawn pellet, 35% protein; Dried duckweed; Dried black soldier fly larvae

**Fish:** Nile tilapia; Common carp and koi; Channel catfish; Rainbow trout; Flathead mullet; Giant river prawn; Barramundi

**Plants:** Lettuce; Basil; Kale and collards; Spinach; Tomato; Cucumber; Pepper; Duckweed (fish food crop)

**Starting waters:** Reverse osmosis; Rainwater; Soft tap water; Hard tap water; Well water; Tap water with chloramine; Established aquaponics water

**Filter media:** Volcanic tuff; Bioballs; Expanded clay pebbles; River gravel, 20 mm; Moving bed plastic (K1 type); Coarse sand; Raft underside and roots, per L of bed

**Things you can add:** Hydrated lime; Potassium hydroxide; Potassium bicarbonate; Potassium carbonate; Baking soda; Crushed shell, coral or limestone; Hydrochloric acid (pure weight); Phosphoric acid (pure weight); Nitric acid (pure weight); Sulfuric acid (pure weight); Aquarium salt; Calcium chloride; Gypsum; Epsom salt; Potassium sulfate; Potassium nitrate; Calcium nitrate; Monopotassium phosphate; Ammonium chloride; Urea; Dechlorinator (sodium thiosulfate); Iron sulfate; Manganese sulfate; Zinc sulfate; Copper sulfate; Boric acid; Sodium molybdate; Chelated iron (Fe-DTPA, 11% iron)

Plants also report what they produce: oxygen, dry growth, harvest and sugars leaking from roots.
Tomato lists sugars, acids and lycopene, and basil lists its aroma oils.

## Settings for a container (`context`, all optional)

| Key | Default | Unit | Meaning |
| --- | --- | --- | --- |
| `aeration_per_hour` | 0.2 | 1/h | How fast oxygen and CO2 exchange with air. Sealed pipe 0, still tank 0.2, aerated tank 2 to 5, trickling bed 10 |
| `light_dli` | 0 | mol/m2/day | Light on the plants. Sunny day about 30, grow light about 15 |
| `water_light_dli` | 0 | mol/m2/day | Light that reaches the water. Above 0 lets algae grow |
| `biofilter_m2` | 0 | m2 | Surface for bacteria, on top of the walls. Media litres times area_m2_per_l |
| `biofilter_maturity` | 0 | 0 to 1 | Bacteria at the start: 0 is new, 1 is fully cycled. Used only when the container has none |
| `anoxic_fraction` | 0.05 | 0 to 1 | Share of the bacteria that gets no oxygen (sludge, dead corners) |
| `fish_preset` | empty | id | A fish preset |
| `fish_kg` | 0 | kg | Starting live weight. Used only when contents has no fish_mass |
| `feed_preset` | empty | id | A feed preset. Empty uses the fish's own |
| `feed_g_per_day` | -1 | g/day | -1 feeds the preset percent of body weight |
| `plant_preset` | empty | id | A plant preset |
| `plant_m2` | 0 | m2 | Growing area |
| `plant_start_g_dry` | -1 | g | -1 starts at 10 g dry per m2. Used only when contents has no plant_mass |
| `plant_auto_harvest` | 1 | 0 or 1 | Moves growth beyond the harvest weight to harvest_mass |
| `evaporation_l_per_day` | 0 | L/day | Water lost from the surface, besides what plants use |
| `pressure_atm` | 1 | atm | Air pressure |
| `co2_ppm` | 427 | ppm | Carbon dioxide in the air |

## Using it in code

```python
from chemistry import Library
lib = Library()                                   # loads aquaponics.json beside it
contents = lib.fill("hard_tap", volume_l=1000)    # {species id: grams}
lib.dose(contents, "sodium_thiosulfate", 8)       # grams of an additive
contents, report = lib.step(contents, 1000, 26, 1.0, {"fish_preset": "nile_tilapia", "fish_kg": 10})
report["volume_l"], report["readouts"]["ph"], report["warnings"]
```

- Amounts are grams of what `counted_as` says. Ammonia, nitrite and nitrate are grams of nitrogen,
  as on most test kits. Half-saturation values are in mg/L and rates are per day.
- `mobile` says if a species travels with the water, and `settles` (0 to 1) how much solids drop out.
- Fish and plants are stored as `fish_mass` (live g) and `plant_mass` (dry g), so they persist.
- pH is worked out from the contents. Acids and bases act through the ions they leave behind.
- `lib.add_reaction({...})` adds a reaction in the JSON shape and refuses one that does not balance.
- A call takes about 0.3 ms for steps up to 2 hours and 3 ms for a full day.

## What is simplified

- Fish that are not fed use no oxygen and lose no weight. Fish do not die; you get warnings instead.
- Plants keep a fixed makeup, so they do not store extra nutrients or show partial deficiency.
- Light is a daily average, so there is no day and night swing in oxygen or pH.
- Chelate and organic acids do not affect pH. Bacteria are counted as carbon and nitrogen only.
- Results depend on time step where pH crashes: in one 30-day crash, ammonia ended at 9.8 mg/L with
  2-hour steps and 7.4 with 15-minute steps. Lower `substep_hours` for more detail.

## Least certain numbers

Marked "estimate" in the JSON: plant light use and harvest weight, how plants respond to low
nutrients, sulfide and methane rates, chlorine loss, iron chelate lifetime, algae growth rate, how
fast minerals form, most starting waters, and minerals in every feed except the measured tilapia one.
The Stumm and Lee iron rate is from memory. Source values come from the linked pages, read
through an automated page reader, not checked against each original table.

## Sources

- `fao_feed`: [FAO small-scale aquaponics, appendix 4 (nitrogen budget, nitrification rate, media area)](https://biblio.arktikfish.com/index.php/small-scale-aquaponic/3020-appendix-4)
- `fao_ratio`: [FAO small-scale aquaponics, chapter 8 (feed per m2, stocking, media)](https://farmhub.ag/resources/library/small-scale-aquaponic-food-production/8-management-and-troubleshooting)
- `fao_fish`: [FAO small-scale aquaponics, table 7.1 (fish limits)](https://farmhub.ag/resources/library/small-scale-aquaponic-food-production/7-fish-in-aquaponics)
- `eck`: [Eck et al. 2019, Nutrient cycling in aquaponics systems](https://orbi.uliege.be/bitstream/2268/238170/1/Eck2019_Chapter_NutrientCyclingInAquaponicsSys.pdf)
- `wur`: [Wageningen thesis, tilapia feed minerals and balance (table A.4)](https://edepot.wur.nl/365927)
- `ebeling`: [Ebeling et al. 2006, stoichiometry of nitrifiers, heterotrophs and algae](https://ag.arizona.edu/azaqua/ista/ISTA7/RecircWorkshop/Workshop%20PP%20%20%26%20Misc%20Papers%20Adobe%202006/7%20Biofiltration/Microbial%20Floc%20Systems/2006%20Aquaculture%20Stoichiometry%20of%20photo-auto-hetero%20-%20Ebeling.pdf)
- `loading`: [Recirculating aquaculture workshop, loading and growth](https://ag.arizona.edu/azaqua/ista/ISTA7/RecircWorkshop/Workshop%20PP%20%20&%20Misc%20Papers%20Adobe%202006/3%20Engineering%20Design/Loading%20%20Growth.pdf)
- `wiesmann`: [Growth rates and oxygen constants after Wiesmann, table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC3165423/table/T1)
- `nob`: [Nitrite oxidizer kinetics (Nitrospira, Nitrobacter)](https://pmc.ncbi.nlm.nih.gov/articles/PMC4277589)
- `asm1`: [ASM1 activated sludge parameters](https://arxiv.org/pdf/2205.12557)
- `sludge`: [Fish sludge mineralization over 42 days](https://popups.uliege.be:443/1780-4507/index.php?id=16406)
- `emerson`: [Emerson et al. 1975 ammonia pKa, quoted by US EPA 1999](https://www.waterboards.ca.gov/waterrights/water_issues/programs/bay_delta/docs/cmnt081712/srcsd/usepa99update.pdf)
- `phreeqc`: [USGS PHREEQC database phreeqc.dat (carbonate, phosphate, gas constants)](https://raw.githubusercontent.com/usgs-coupled/phreeqc3/master/database/phreeqc.dat)
- `minteq`: [USGS PHREEQC database minteq.v4.dat (calcium phosphate)](https://raw.githubusercontent.com/usgs-coupled/phreeqc3/master/database/minteq.v4.dat)
- `tox`: [Global Seafood Alliance, ammonia, nitrite and nitrate toxicity](https://www.globalseafood.org/advocate/water-quality-impacts-on-health-and-performance-of-fish-and-shrimp-part-3-the-nitrogenous-compounds-ammonia-nitrite-and-nitrate/)
- `nmsu`: [New Mexico State University CR680, aquaponics water quality](https://pubs.nmsu.edu/_circulars/CR680/)
- `iron`: [Kasozi et al. 2019, iron in aquaponics](https://nru.uncst.go.ug/bitstreams/435cf2e5-b14a-4740-b891-522c11b1ebe7/download)
- `lettuce`: [Lettuce tissue analysis, control treatment, table 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC7783079/table/T3)
- `lettuce_n`: [Bibb lettuce nitrogen kinetics](https://www.mdpi.com/2077-0472/14/8/1358)
- `lettuce_w`: [Iceberg lettuce light and water use](https://pmc.ncbi.nlm.nih.gov/articles/PMC10322904)
- `uga`: [University of Georgia plant analysis ranges (midpoints used)](https://aesl.ces.uga.edu/publications/plant/contable.html)
- `basil`: [Hydroponic basil leaf nutrients and oil](https://pmc.ncbi.nlm.nih.gov/articles/PMC11397607/)
- `tomfruit`: [Hydroponic tomato fruit minerals (Durinta)](https://bibliotecadigital.ipb.pt/bitstreams/bee334d5-07fe-4ac3-9d9f-6d191bd0d92d/download)
- `oecd`: [OECD tomato composition consensus document](https://one.oecd.org/document/env/jm/mono(2008)26/en/pdf)
