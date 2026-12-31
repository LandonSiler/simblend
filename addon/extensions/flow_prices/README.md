# SimBlend Prices

Tells what the materials of a structure cost. It comes with SimBlend. Open **Structure** and click **Cost** in the menu, or in the header of a small editor.

- **Total** adds up all pieces. It counts material only: no labor, bolts, mortar, steel bars, delivery or tools. Waste and sales tax are yours to set.
- **Buying List** finds the cheapest boards for all lumber pieces of the same size, and tells which piece is cut from which board. It tries every way to cut them. With very many
  different lengths it takes a good one instead, and says so. If fewer boards cost only a little more, it tells that too.
- **Lost in Each Cut** is the length that the saw takes away. At 0, two 4 ft pieces fit in one 8 ft board. At 0.1 in they don't.
- **Pieces** lists each one with how it was counted. Click one to select it.
- **Price List** has the price of each material, with its source and its month. Type your own price into a field and it counts instead. For lumber it then counts for boards of 8 to 20 ft. 0 goes back to the listed one.
- **Copy the List** puts everything on the clipboard, ready for a spreadsheet.
- **Selected Piece** in the Structure tab shows what that piece costs, beside its settings.

## How it counts

| Material | Counted by |
| --- | --- |
| Steel, stainless steel, aluminum | Weight in pounds |
| Lumber in a common size | Whole boards from the Buying List. Pieces share the price of their board by length. A deck counts as 2x6 boards side by side |
| Lumber in another size | Board feet, at the price of a 2x10 |
| Glued timber | Volume, from the price of a 5 1/2 x 10 1/2 in beam |
| Concrete | Cubic yards, without the steel bars and forms |
| Brick and block | Pieces, with joints of 3/8 in |
| Printed plastic | Weight, at the regular price of the filament or resin |

Shops ask very different prices. The list has one published price for each material, or the middle of a published range. High-strength steel, southern pine
and 6,000 psi concrete have no price, because no published one was found. They are left out of the total until you type one, and the page says so.

## Update Prices

The button asks the US Bureau of Labor Statistics for its producer price indexes and multiplies each listed price by how far the index of its material has moved
since the month of the price. This needs no account and no key, and sends nothing but the names of the indexes. The last answer is kept, so it works offline too.
Turn on **Keep Prices Up to Date** and it asks once a week while you look at the page. Blender's Allow Online Access has to be on.

The result is an estimate, not a quote. Printed plastics have no index. BLS.gov cannot vouch for the data or analyses derived from these data after the data have
been retrieved from BLS.gov.
