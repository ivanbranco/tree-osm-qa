# Trunk circumference: phone and tape

<!-- Written by table.py from measurements.json: do not edit by hand. -->
Trunks measured with the [phone test page](https://ivanbranco.github.io/tree-osm-qa/trunk-test/) and with a tape, to find out how precise the phone is.
To add yours, use [this form](https://github.com/ivanbranco/tree-osm-qa/issues/new?template=trunk-measurements.yml).
The [report](report.md) explains in words what came out; the complete readings are in [measurements.json](measurements.json).

| Tool version | Method | Measurements | Typical error | Mean error | Over 10% |
|--:|---|--:|--:|--:|--:|
| 1 | From positions | 13 | 5.7% | −6.1% | 2 |
| 1 | From distance | 13 | 7.7% | +10.8% | 4 |
| 2 | From positions | 20 | 2.2% | −1.4% | 1 |
| 2 | From distance | 20 | 3.6% | +1.1% | 2 |
| 3 | From positions | 7 | 1.9% | −2.0% | 0 |
| 3 | From positions, before the photos | 7 | 3.7% | −2.3% | 0 |
| 3 | From distance | 7 | 4.7% | +2.1% | 1 |
| 4 | From positions | 12 | 2.0% | −0.2% | 0 |
| 4 | From positions, before the photos | 12 | 2.9% | +4.6% | 3 |
| 4 | From distance | 12 | 9.2% | +7.3% | 6 |

- **From positions**: from how far the phone moved between readings taken from different sides.
- **Before the photos**: error of the same readings before the tips of the arrow were adjusted on the photos, the last step since version 3.
- **From distance**: from the distance to the trunk estimated by the phone, average of the readings.
- **Error**: difference from the tape; in bold if over 10%. The typical error is the median, ignoring the sign.
- **Phone to bark**: nearest and farthest reading, worked out from the positions.
- **ARCore**: version of Google Play Services for AR on the phone. The page cannot read it, so it is there only if whoever measured wrote it.
- **Tool version**: version of the DendrOSM test page. It changes when the drawing on the trunk, the calculation or the guide to the next reading changes. Version 1 has two yellow lines on a darkened background, version 2 a red arrow that starts at half the width of the screen; in version 3 the tips of the arrow are also adjusted at the end, on two photos per reading enlarged four times; in version 4 on one photo per reading, which shows the whole trunk; in version 5 a small map, with the trunk seen from above, shows where to take the next reading, instead of written advice.

| # | Date | By | Phone | Browser | ARCore | Tool version | OSM node | Phone to bark (m) | Tape (m) | From positions (m) | Error | Before the photos | From distance (m) | Error | Notes |
|--:|---|---|---|---|---|--:|---|--:|--:|--:|--:|--:|--:|--:|---|
| 1 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559096](https://www.openstreetmap.org/node/2498559096) | 1.0–1.5 | 0.58 | 0.55 | −5.2% |  | 0.64 | **+10.2%** |  |
| 2 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [11835927803](https://www.openstreetmap.org/node/11835927803) | 1.2–1.7 | 0.65 | 0.61 | −6.1% |  | 0.60 | −7.7% |  |
| 3 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2529118092](https://www.openstreetmap.org/node/2529118092) | 1.4–2.0 | 1.77 | 1.72 | −2.9% |  | 1.82 | +2.8% |  |
| 4 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559123](https://www.openstreetmap.org/node/2498559123) | 1.6–2.3 | 1.78 | 1.76 | −0.9% |  | 1.77 | −0.8% |  |
| 5 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559125](https://www.openstreetmap.org/node/2498559125) | 1.3–1.5 | 1.28 | 1.21 | −5.4% |  | 1.18 | −7.8% |  |
| 6 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [13565516261](https://www.openstreetmap.org/node/13565516261) | 1.4–1.9 | 0.32 | 0.29 | −8.4% |  | 0.76 | **+136.3%** | Very thin trunk: the page showed 7 m although the phone was close to the tree |
| 7 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.1–1.4 | 0.75 | 0.73 | −3.2% |  | 0.72 | −3.8% | Repeated |
| 8 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.2–1.5 | 0.75 | 0.70 | −6.5% |  | 0.70 | −6.8% | Repeated |
| 9 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.5–1.5 | 0.75 | 0.69 | −7.6% |  | 0.65 | **−13.2%** | Repeated |
| 10 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 2.1–2.8 | 3.41 | 3.22 | −5.7% |  | 3.14 | −8.0% |  |
| 11 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 1.0–1.6 | 0.50 | 0.45 | **−10.3%** |  | 0.53 | +6.8% | Repeated |
| 12 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 1.4–1.7 | 0.50 | 0.48 | −3.5% |  | 0.70 | **+39.2%** | Repeated |
| 13 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 1.1–1.7 | 0.38 | 0.33 | **−14.0%** |  | 0.35 | −7.0% |  |
| 14 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2498559096](https://www.openstreetmap.org/node/2498559096) | 0.5–0.5 | 0.58 | 0.59 | +1.0% |  | 0.58 | +0.5% |  |
| 15 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [11835927803](https://www.openstreetmap.org/node/11835927803) | 0.5–0.5 | 0.65 | 0.65 | −0.3% |  | 0.66 | +1.2% | Slightly oval |
| 16 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2529118092](https://www.openstreetmap.org/node/2529118092) | 1.3–1.5 | 1.77 | 1.78 | +0.7% |  | 1.68 | −5.3% | Slightly oval, repeated |
| 17 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2529118092](https://www.openstreetmap.org/node/2529118092) | 1.3–1.4 | 1.77 | 1.78 | +0.5% |  | 1.84 | +4.2% | Slightly oval, repeated |
| 18 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2498559123](https://www.openstreetmap.org/node/2498559123) | 1.1–1.4 | 1.78 | 1.74 | −2.3% |  | 1.73 | −3.0% |  |
| 19 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2498559125](https://www.openstreetmap.org/node/2498559125) | 0.9–1.2 | 1.28 | 1.25 | −2.3% |  | 1.18 | −7.4% |  |
| 20 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [13565516261](https://www.openstreetmap.org/node/13565516261) | 0.3–0.5 | 0.32 | 0.31 | −3.0% |  | 0.39 | **+22.0%** |  |
| 21 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [13565516261](https://www.openstreetmap.org/node/13565516261) | 0.6–0.7 | 0.32 | 0.35 | +9.2% |  | 0.30 | −5.3% | Hard to focus, distance often wrong |
| 22 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 0.6–0.6 | 0.75 | 0.74 | −1.1% |  | 0.76 | +1.6% |  |
| 23 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 0.6–0.6 | 0.75 | 0.73 | −3.3% |  | 0.74 | −1.6% |  |
| 24 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 0.6–0.6 | 0.75 | 0.71 | −4.8% |  | 0.74 | −1.7% |  |
| 25 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.9–2.8 | 0.75 | 0.72 | −3.4% |  | 0.82 | +9.6% | From far on purpose |
| 26 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 2.0–2.4 | 0.75 | 0.75 | +0.5% |  | 0.75 | −0.6% | From far on purpose |
| 27 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.9–2.3 | 0.75 | 0.76 | +1.5% |  | 0.82 | +9.7% | From far on purpose |
| 28 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 2.0–2.3 | 3.41 | 3.32 | −2.6% |  | 3.88 | **+13.7%** |  |
| 29 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 1.6–1.7 | 3.41 | 3.35 | −1.7% |  | 3.35 | −1.7% | Repeated from closer |
| 30 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 1.8–2.4 | 3.41 | 3.34 | −2.2% |  | 3.37 | −1.2% | Repeated with 7 readings |
| 31 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 0.4–0.5 | 0.50 | 0.49 | −1.7% |  | 0.48 | −4.3% |  |
| 32 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 0.5–0.5 | 0.38 | 0.34 | **−10.1%** |  | 0.35 | −7.3% |  |
| 33 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 2 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 0.5–0.5 | 0.38 | 0.37 | −2.3% |  | 0.37 | −1.6% | Distance wrong at times |
| 34 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10853481403](https://www.openstreetmap.org/node/10853481403) | 0.4–0.5 | 0.52 | 0.53 | +1.9% | +3.7% | 0.73 | **+40.3%** | Horse chestnut |
| 35 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10853481400](https://www.openstreetmap.org/node/10853481400) | 0.5–0.6 | 0.66 | 0.63 | −4.0% | −4.6% | 0.64 | −3.3% | Horse chestnut |
| 36 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10852984565](https://www.openstreetmap.org/node/10852984565) | 1.6–1.7 | 1.96 | 1.93 | −1.5% | −1.4% | 1.83 | −6.5% | Douglas fir |
| 37 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [2529118020](https://www.openstreetmap.org/node/2529118020) | 2.3–2.5 | 2.90 | 2.89 | −0.4% | −0.9% | 2.90 | −0.1% | Ginkgo |
| 38 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [2529118012](https://www.openstreetmap.org/node/2529118012) | 1.7–1.8 | 2.04 | 2.00 | −1.8% | −2.8% | 1.97 | −3.3% | Yew |
| 39 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10982993735](https://www.openstreetmap.org/node/10982993735) | 1.1–1.2 | 1.37 | 1.30 | −4.9% | −5.9% | 1.26 | −8.0% | Sweetgum, slightly leaning, repeated |
| 40 | 2026-12-23 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 3 | [10982993735](https://www.openstreetmap.org/node/10982993735) | 1.1–1.2 | 1.37 | 1.33 | −3.1% | −4.3% | 1.31 | −4.7% | Sweetgum, slightly leaning, repeated |
| 41 | 2026-12-24 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [2532059495](https://www.openstreetmap.org/node/2532059495) | 0.5–0.6 | 0.53 | 0.53 | +0.9% | +1.7% | 0.47 | **−10.9%** | Broadleaved tree, fog |
| 42 | 2026-12-24 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [2504780885](https://www.openstreetmap.org/node/2504780885) | 0.6–0.7 | 0.71 | 0.71 | +0.3% | −0.2% | 0.95 | **+34.2%** | Hackberry, fog |
| 43 | 2026-12-27 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [14526070192](https://www.openstreetmap.org/node/14526070192) | 1.2–1.4 | 1.50 | 1.50 | −0.3% | +0.6% | 1.49 | −0.6% | Oak |
| 44 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [2504780837](https://www.openstreetmap.org/node/2504780837) | 0.5–0.6 | 0.39 | 0.39 | −1.2% | **+42.7%** | 0.58 | **+49.4%** | Broadleaved tree |
| 45 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [12965131090](https://www.openstreetmap.org/node/12965131090) | 0.5–0.6 | 0.38 | 0.38 | +0.1% | **+21.8%** | 0.46 | **+21.3%** | Ash, tape measured again |
| 46 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [11878805450](https://www.openstreetmap.org/node/11878805450) | 0.9–1.0 | 0.96 | 1.02 | +6.0% | **+11.0%** | 1.08 | **+12.5%** | Oval, repeated |
| 47 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [11878805450](https://www.openstreetmap.org/node/11878805450) | 0.8–0.9 | 0.96 | 1.00 | +4.7% | +0.5% | 0.99 | +2.6% | Oval, repeated |
| 48 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13576159818](https://www.openstreetmap.org/node/13576159818) | 0.6–0.7 | 0.85 | 0.83 | −2.6% | −7.9% | 0.79 | −7.5% |  |
| 49 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [1801661448](https://www.openstreetmap.org/node/1801661448) | 0.5–0.6 | 0.63 | 0.61 | −3.9% | −3.8% | 0.67 | +6.2% | Sweetgum |
| 50 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13565516266](https://www.openstreetmap.org/node/13565516266) | 1.5–1.6 | 1.78 | 1.73 | −2.6% | −2.0% | 1.69 | −4.8% | A third of a turn between readings (100° and 116°) |
| 51 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13565516266](https://www.openstreetmap.org/node/13565516266) | 1.5–1.6 | 1.78 | 1.75 | −1.8% | −0.8% | 1.77 | −0.7% | A sixth of a turn between readings (50° and 38°) |
| 52 | 2026-12-28 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 4 | [13565516273](https://www.openstreetmap.org/node/13565516273) | 2.2–3.0 | 3.93 | 3.84 | −2.2% | −8.3% | 3.40 | **−13.5%** | Sweetgum, 6 readings |
