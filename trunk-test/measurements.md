# Trunk circumference: phone and tape

<!-- Written by table.py from measurements.json: do not edit by hand. -->
Trunks measured with the [phone test page](https://ivanbranco.github.io/tree-osm-qa/trunk-test/) and with a tape, to find out how precise the phone is.
To add yours, use [this form](https://github.com/ivanbranco/tree-osm-qa/issues/new?template=trunk-measurements.yml).
The [report](report.md) explains in words what came out; the complete readings are in [measurements.json](measurements.json).

| Tool version | | Measurements | Typical error | Mean error | Over 10% |
|--:|---|--:|--:|--:|--:|
| 1 | Result | 13 | 5.7% | −6.1% | 2 |
| 2 | Result | 20 | 2.2% | −1.4% | 1 |
| 3 | Result | 7 | 1.9% | −2.0% | 0 |
| 3 | Before the photos | 7 | 3.7% | −2.3% | 0 |
| 4 | Result | 12 | 2.0% | −0.2% | 0 |
| 4 | Before the photos | 12 | 2.9% | +4.6% | 3 |
| 5 | Result | 8 | 2.5% | −2.6% | 0 |
| 5 | Before the photos | 8 | 1.9% | −1.8% | 0 |

- **Phone**: worked out from how far the phone moved between readings taken from different sides.
- **Before the photos**: error of the same readings before the tips of the arrow were adjusted on the photos, the last step since version 3.
- **Error**: difference from the tape; in bold if over 10%. The typical error is the median, ignoring the sign.
- **Phone to bark**: nearest and farthest reading, worked out from the positions.
- **ARCore**: version of Google Play Services for AR on the phone. The page cannot read it, so it is there only if whoever measured wrote it.
- **Tool version**: version of the DendrOSM test page. It changes when the drawing on the trunk, the calculation or the guide to the next reading changes. Version 1 has two yellow lines on a darkened background, version 2 a red arrow that starts at half the width of the screen; in version 3 the tips of the arrow are also adjusted at the end, on two photos per reading enlarged four times; in version 4 on one photo per reading, which shows the whole trunk; in version 5 a small map, with the trunk seen from above, shows where to take the next reading, instead of written advice.

| # | Date | By | Phone | Browser | ARCore | Tool version | OSM node | Phone to bark (m) | Tape (m) | Phone (m) | Error | Before the photos | Notes |
|--:|---|---|---|---|---|--:|---|--:|--:|--:|--:|--:|---|
| 1 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559096](https://www.openstreetmap.org/node/2498559096) | 1.0–1.5 | 0.58 | 0.55 | −5.2% |  |  |
| 2 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [11835927803](https://www.openstreetmap.org/node/11835927803) | 1.2–1.7 | 0.65 | 0.61 | −6.1% |  |  |
| 3 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2529118092](https://www.openstreetmap.org/node/2529118092) | 1.4–2.0 | 1.77 | 1.72 | −2.9% |  |  |
| 4 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559123](https://www.openstreetmap.org/node/2498559123) | 1.6–2.3 | 1.78 | 1.76 | −0.9% |  |  |
| 5 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559125](https://www.openstreetmap.org/node/2498559125) | 1.3–1.5 | 1.28 | 1.21 | −5.4% |  |  |
| 6 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [13565516261](https://www.openstreetmap.org/node/13565516261) | 1.4–1.9 | 0.32 | 0.29 | −8.4% |  | Very thin trunk: the page showed 7 m although the phone was close to the tree |
| 7 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.1–1.4 | 0.75 | 0.73 | −3.2% |  | Repeated |
| 8 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.2–1.5 | 0.75 | 0.70 | −6.5% |  | Repeated |
| 9 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.5–1.5 | 0.75 | 0.69 | −7.6% |  | Repeated |
| 10 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 2.1–2.8 | 3.41 | 3.22 | −5.7% |  |  |
| 11 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 1.0–1.6 | 0.50 | 0.45 | **−10.3%** |  | Repeated |
| 12 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 1.4–1.7 | 0.50 | 0.48 | −3.5% |  | Repeated |
| 13 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 1.1–1.7 | 0.38 | 0.33 | **−14.0%** |  |  |
| 14 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2498559096](https://www.openstreetmap.org/node/2498559096) | 0.5–0.5 | 0.58 | 0.59 | +1.0% |  |  |
| 15 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [11835927803](https://www.openstreetmap.org/node/11835927803) | 0.5–0.5 | 0.65 | 0.65 | −0.3% |  | Slightly oval |
| 16 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2529118092](https://www.openstreetmap.org/node/2529118092) | 1.3–1.5 | 1.77 | 1.78 | +0.7% |  | Slightly oval, repeated |
| 17 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2529118092](https://www.openstreetmap.org/node/2529118092) | 1.3–1.4 | 1.77 | 1.78 | +0.5% |  | Slightly oval, repeated |
| 18 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2498559123](https://www.openstreetmap.org/node/2498559123) | 1.1–1.4 | 1.78 | 1.74 | −2.3% |  |  |
| 19 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2498559125](https://www.openstreetmap.org/node/2498559125) | 0.9–1.2 | 1.28 | 1.25 | −2.3% |  |  |
| 20 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [13565516261](https://www.openstreetmap.org/node/13565516261) | 0.3–0.5 | 0.32 | 0.31 | −3.0% |  |  |
| 21 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [13565516261](https://www.openstreetmap.org/node/13565516261) | 0.6–0.7 | 0.32 | 0.35 | +9.2% |  | Hard to focus, distance often wrong |
| 22 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 0.6–0.6 | 0.75 | 0.74 | −1.1% |  |  |
| 23 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 0.6–0.6 | 0.75 | 0.73 | −3.3% |  |  |
| 24 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 0.6–0.6 | 0.75 | 0.71 | −4.8% |  |  |
| 25 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.9–2.8 | 0.75 | 0.72 | −3.4% |  | From far on purpose |
| 26 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 2.0–2.4 | 0.75 | 0.75 | +0.5% |  | From far on purpose |
| 27 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.9–2.3 | 0.75 | 0.76 | +1.5% |  | From far on purpose |
| 28 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 2.0–2.3 | 3.41 | 3.32 | −2.6% |  |  |
| 29 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 1.6–1.7 | 3.41 | 3.35 | −1.7% |  | Repeated from closer |
| 30 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 1.8–2.4 | 3.41 | 3.34 | −2.2% |  | Repeated with 7 readings |
| 31 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 0.4–0.5 | 0.50 | 0.49 | −1.7% |  |  |
| 32 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 0.5–0.5 | 0.38 | 0.34 | **−10.1%** |  |  |
| 33 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 0.5–0.5 | 0.38 | 0.37 | −2.3% |  | Distance wrong at times |
| 34 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10853481403](https://www.openstreetmap.org/node/10853481403) | 0.4–0.5 | 0.52 | 0.53 | +1.9% | +3.7% | Horse chestnut |
| 35 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10853481400](https://www.openstreetmap.org/node/10853481400) | 0.5–0.6 | 0.66 | 0.63 | −4.0% | −4.6% | Horse chestnut |
| 36 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10852984565](https://www.openstreetmap.org/node/10852984565) | 1.6–1.7 | 1.96 | 1.93 | −1.5% | −1.4% | Douglas fir |
| 37 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [2529118020](https://www.openstreetmap.org/node/2529118020) | 2.3–2.5 | 2.90 | 2.89 | −0.4% | −0.9% | Ginkgo |
| 38 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [2529118012](https://www.openstreetmap.org/node/2529118012) | 1.7–1.8 | 2.04 | 2.00 | −1.8% | −2.8% | Yew |
| 39 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10982993735](https://www.openstreetmap.org/node/10982993735) | 1.1–1.2 | 1.37 | 1.30 | −4.9% | −5.9% | Sweetgum, slightly leaning, repeated |
| 40 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10982993735](https://www.openstreetmap.org/node/10982993735) | 1.1–1.2 | 1.37 | 1.33 | −3.1% | −4.3% | Sweetgum, slightly leaning, repeated |
| 41 | 2026-12-24 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [2532059495](https://www.openstreetmap.org/node/2532059495) | 0.5–0.6 | 0.53 | 0.53 | +0.9% | +1.7% | Broadleaved tree, fog |
| 42 | 2026-12-24 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [2504780885](https://www.openstreetmap.org/node/2504780885) | 0.6–0.7 | 0.71 | 0.71 | +0.3% | −0.2% | Hackberry, fog |
| 43 | 2026-12-27 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [14526070192](https://www.openstreetmap.org/node/14526070192) | 1.2–1.4 | 1.50 | 1.50 | −0.3% | +0.6% | Oak |
| 44 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [2504780837](https://www.openstreetmap.org/node/2504780837) | 0.5–0.6 | 0.39 | 0.39 | −1.2% | **+42.7%** | Broadleaved tree |
| 45 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 0.5–0.6 | 0.38 | 0.38 | +0.1% | **+21.8%** | Ash, tape measured again |
| 46 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [11878805450](https://www.openstreetmap.org/node/11878805450) | 0.9–1.0 | 0.96 | 1.02 | +6.0% | **+11.0%** | Oval, repeated |
| 47 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [11878805450](https://www.openstreetmap.org/node/11878805450) | 0.8–0.9 | 0.96 | 1.00 | +4.7% | +0.5% | Oval, repeated |
| 48 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13576159818](https://www.openstreetmap.org/node/13576159818) | 0.6–0.7 | 0.85 | 0.83 | −2.6% | −7.9% |  |
| 49 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [1801661448](https://www.openstreetmap.org/node/1801661448) | 0.5–0.6 | 0.63 | 0.61 | −3.9% | −3.8% | Sweetgum |
| 50 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13565516266](https://www.openstreetmap.org/node/13565516266) | 1.5–1.6 | 1.78 | 1.73 | −2.6% | −2.0% | A third of a turn between readings (100° and 116°) |
| 51 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13565516266](https://www.openstreetmap.org/node/13565516266) | 1.5–1.6 | 1.78 | 1.75 | −1.8% | −0.8% | A sixth of a turn between readings (50° and 38°) |
| 52 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13565516273](https://www.openstreetmap.org/node/13565516273) | 2.2–3.0 | 3.93 | 3.84 | −2.2% | −8.3% | Sweetgum, 6 readings |
| 53 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [13986038156](https://www.openstreetmap.org/node/13986038156) | 0.5–0.6 | 0.43 | 0.43 | −0.4% | −0.4% | Broadleaved tree, a sixth of a turn between readings (63° and 55°), drizzle |
| 54 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [11841583216](https://www.openstreetmap.org/node/11841583216) | 0.5–0.5 | 0.60 | 0.57 | −4.6% | −1.1% | Broadleaved tree, a sixth of a turn between readings (61° and 61°), drizzle, repeated |
| 55 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [11841583216](https://www.openstreetmap.org/node/11841583216) | 0.5–0.5 | 0.60 | 0.58 | −2.8% | −1.7% | Broadleaved tree, 6 readings, drizzle, repeated |
| 56 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [11841583215](https://www.openstreetmap.org/node/11841583215) | 0.6–0.7 | 0.71 | 0.68 | −3.5% | −0.4% | Broadleaved tree, slightly oval, a sixth of a turn between readings (64° and 57°), drizzle, repeated |
| 57 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [11841583215](https://www.openstreetmap.org/node/11841583215) | 0.6–0.6 | 0.71 | 0.69 | −2.1% | −4.0% | Broadleaved tree, slightly oval, 6 readings, drizzle, repeated |
| 58 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [11878805450](https://www.openstreetmap.org/node/11878805450) | 0.8–0.9 | 0.96 | 0.95 | −0.8% | −2.1% | Oval, 6 readings, drizzle |
| 59 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [1801661431](https://www.openstreetmap.org/node/1801661431) | 0.7–0.8 | 0.82 | 0.81 | −1.5% | −2.4% | Horse chestnut, drizzle |
| 60 | 2026-12-30 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 5 | [2532059631](https://www.openstreetmap.org/node/2532059631) | 0.5–0.5 | 0.42 | 0.40 | −4.9% | −2.1% | Ash, distance wrong at first, drizzle |
