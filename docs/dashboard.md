# Dashboard

[`dashboard/`](https://ivanbranco.github.io/tree-osm-qa/dashboard/) is a page of charts ([issue #129](https://github.com/ivanbranco/tree-osm-qa/issues/129)), in four parts shown one at a time: OpenStreetMap, Regions, iNaturalist and 10-20-30. The charts are over time, except the one of the [10-20-30](#10-20-30-rule) part. It is opened from the icon of the Trends tab (a chart with an arrow pointing out), which shows only the last month ([Trends](pannello.md#trends)). It is in Italian and English, with the same language choice as the map and the species pages (`#lang=` in the address, then the saved language, then the browser's).

Every chart has two icons (in the 10-20-30 part, only the table):

* the **clock** changes the period: All time → Last year → Last month. Periods equal to "All time" are skipped (a chart that starts less than a year ago has no "Last year"). The period is written next to the clock, and every chart starts again from "All time" when the page is opened. [Trees on OpenStreetMap](#openstreetmap) can also show one year alone
* the **table** shows the numbers of the chart: one row per year, per month or per day, depending on the period, plus the last day; exact values (dots) have their own columns

The two charts by country of the Regions part have a third icon, for their [order](#regions).

Hovering over a chart (or touching it) shows the values of that day. In the charts about the regions, dashed vertical lines are the days when regions entered the history, and their tooltip names them ("Germany joins" when all the regions of a country join on the same day). Their legend ("regions added") is only shown when the chart has some in the chosen period.

## OpenStreetMap

Worldwide numbers, from `data/osm_world.json` ([Worldwide OpenStreetMap numbers](dati.md#worldwide-openstreetmap-numbers)).

* **Trees on OpenStreetMap**: nodes with `natural=tree`, from the Taginfo chronology. These are exact values, not an estimate, with one point a week (the value of 31 December is read between the two nearest points). The dashed vertical lines are tree imports and trees added in bulk (grey) and removals of about 30,000 trees or more (red); their tooltip gives the place, the dates and the number of trees. "All time" only has the lines of the largest jumps, from 150,000 trees (below that number the step in the curve is less than a pixel high). Touching a year, on its column or on its name, opens that year alone with all its lines (a new year can be opened when it has two weeks of data); the buttons under the chart open the year before, all the years or the year after, and the clock also goes back to "All time". "Last year" and "Last month" have all their lines too. "Added in bulk" means that the changesets do not name a source of imported data. The lines come from `scripts/tree_imports.json`, a list kept by hand: it starts from the [City tree registers](https://wiki.openstreetmap.org/wiki/City_tree_registers) wiki page and from the jumps of the curve, with dates and numbers checked on the OSM nodes and changesets (some dates differ from the wiki). It is not a complete list of the tree imports on OSM. The line is on the day with most trees or, if only the month is known, in the middle of the month. The number is the trees created (or deleted) by the changesets; when they also contain other objects, the trees created then that are still on OSM, or the number on the wiki if it agrees with the nodes
* **Monumental trees**: the line is an estimate (all the nodes with `denotation=natural_monument`, about 2% more than the trees); the dots are the exact values, one a month. This count is slightly different from the one of the monumental trees map, which also counts `monument=tree`
* **OSM trees in the DendrOSM regions**: trees of the regions (stumps included, from `data/history.json`) out of all the trees on OpenStreetMap
* **Trees with species, genus and species Wikidata**, **Trees with leaf type and leaf cycle**, **Trees with height, circumference and crown diameter**: share of trees with each key. The lines are estimates from the Taginfo chronologies, which count all the nodes with the key; the dots are the exact values, one a month. "Species or genus" (a union, counted with Taginfo and overpass.ch) and height (whose chronology counts too many nodes that are not trees) only have the dots. The percentages start when the trees on OSM were at least 5% of today. Only the tags written on OSM count, whatever their value: Completeness also counts leaf type and cycle derived from the species, and the trunk diameter instead of the circumference, and does not count a species or genus [with an error in the name](pannello.md#completeness)

## Regions

From `data/history.json`, the same data as the Trends tab. The **Area** menu chooses all the regions, a country or one region of a country.

* **Trees** and **Trees with errors** (share): sum of the chosen regions, starting from the first date with at least 5% of the highest value, like the Trends tab
* **Where most mapping happens**: the countries (or the regions of the chosen country) with most trees added in the period, as a net change. Touching a bar opens that area
* **Comparison between areas**: one dot per area, number of trees (log scale) against the share of trees with errors. The vertical axis goes from 0 to the highest share, rounded up, and at most to 7% (an area above it stays on the top edge); the horizontal one from the round number (1, 2 or 5 × 10ⁿ) just below the smallest area to the one just above the largest. Dots go from green to red as the share rises, with the same colours in every view (from 0 to 7%, even when the axis stops lower); the chosen area has a black border. Touching a dot opens that area
* **Share of trees with errors, by country** and **Trees with errors, by country** (by region if a country is chosen): small charts, one per area. Next to the name is the value of the last day; below it, the change in the period, with a red ▲ if the errors rise, a green ▼ if they fall and = if the change rounds to zero. The icon with two triangles, left of the clock, changes the order: Value (from the highest value of the last day) → Increase (from the largest increase to the largest decrease) → Decrease (the same list upside down). Increase and Decrease follow the change written next to the triangle, not the change in percent; that number is then in bold instead of the value, and the clock changes the order too, because it changes the period. The chosen order is written next to the icon; on phones there is only the icon, with the triangle of the chosen order coloured (both grey for Value). Each of the two charts has its own order, and starts again from Value when the page is opened. There is no icon when there is only one area. Each small chart has its own scale, to show whether it goes up or down. Lines go from green to red with the value of the last day: in the share charts with the colour of the area's dot in the comparison chart, in the number charts from the area with fewest trees with errors (green) to the one with most (red), on a log scale. The chosen area has a pink background. Each area starts on the day of its last region (a country that entered the history in pieces would otherwise seem to grow). Countries with fewer than 10,000 trees are only in the table; when a country is chosen, all its regions have a chart. Lines are carried to the last day with the value of the area's last update, which the tooltip names

## iNaturalist

**Observations linked to OpenStreetMap**: worldwide, observations with the "OpenStreetMap (OSM)" field (also of non-plants) and the linked OSM objects, from `data/inat_history.json`. Dates up to 17/12/2026 come from [sylvain-m's log](https://sylvain-m.github.io/divers/osm/inaturalist/inat_2_osm_history.html) (`scripts/inat_linked_seed.json`).

## 10-20-30 rule

The 10-20-30 rule for the trees of a city, proposed by Frank Santamour in 1990 ([Trees for Urban Planting: Diversity, Uniformity, and Common Sense](https://www.agroforestry.org/the-overstory/144-overstory-126-trees-for-urban-planting-diversity-uniformity-and-common-sense)): at most 10% of the same species, 20% of the same genus and 30% of the same family. From `data/cities.json`, once a month ([Cities of the Dashboard](dati.md#cities-of-the-dashboard)), for a list of large and well-known cities in the DendrOSM regions, inside their municipal boundary.

Only the cities where at least 50% of the mapped trees have a species are shown; that share is next to the name of the city. The others are only in `data/cities.json`, and appear on the page when they reach 50%.

The cities go from the one that follows the rule best to the one that follows it worst: first those that exceed fewer of the three limits, then, when equal, those with the lowest shares compared with the limits (the average of the three shares, each divided by its limit).

Each city has three bars: the share of its most common species, genus and family, with their names. The mark on the bar is the limit of the rule; the bar is green within the limit and orange over it. All the bars have the same scale. Hovering over a bar (or touching it) shows the three most common ones, for species with the common name. The three shares are out of the trees mapped with a species, not out of all the trees of the city; stumps do not count, nor do trees with only the genus.

The name of the city, also in the table, opens the map of its region on the city: the view frames its trees (`box` in `data/cities.json`), but never below zoom 10, from which the map shows all the trees and not only those with errors. Without `box` (data up to December 2026) it opens the whole region.

## Files

The page reads only small files: `data/osm_world.json`, `data/history.json`, `data/cities.json`, `data/inat_history.json`, `scripts/inat_linked_seed.json`, `scripts/tree_imports.json` and `scripts/regions.json`. It never loads the region files. If `data/osm_world.json` or `data/cities.json` is missing, its part says so and the others still work.

The address keeps the open part (`#tab=osm`, `reg`, `inat` or `rule`) and the area: `dashboard/#tab=reg&zone=g:Germania` (a country, with its Italian name in `scripts/regions.json`) or `#tab=reg&zone=r:baviera` (a region slug).
