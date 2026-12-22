# Trunk circumference: phone and tape

<!-- Written by table.py from measurements.json: do not edit by hand. -->
Trunks measured with the [phone test page](https://ivanbranco.github.io/tree-osm-qa/trunk-test/) and with a tape, to find out how precise the phone is.
To add yours, use [this form](https://github.com/ivanbranco/tree-osm-qa/issues/new?template=trunk-measurements.yml).
The complete readings are in [measurements.json](measurements.json).

| Tool version | Method | Measurements | Typical error | Mean error | Over 10% |
|--:|---|--:|--:|--:|--:|
| 1 | From positions | 13 | 5.7% | −6.3% | 2 |
| 1 | From distance | 13 | 7.8% | +10.6% | 4 |

- **From positions**: from how far the phone moved between readings taken from different sides.
- **From distance**: from the distance to the trunk estimated by the phone, average of the readings.
- **Error**: difference from the tape; in bold if over 10%. The typical error is the median, ignoring the sign.
- **Phone to bark**: nearest and farthest reading, worked out from the positions.
- **ARCore**: version of Google Play Services for AR on the phone. The page cannot read it, so it is there only if whoever measured wrote it.
- **Tool version**: version of the DendrOSM test page. It changes when the drawing on the trunk or the calculation change. Version 1 has two yellow lines on a darkened background, version 2 a red arrow that starts at half the width of the screen.

| # | Date | By | Phone | Browser | ARCore | Tool version | OSM node | Phone to bark (m) | Tape (m) | From positions (m) | Error | From distance (m) | Error | Notes |
|--:|---|---|---|---|---|--:|---|--:|--:|--:|--:|--:|--:|---|
| 1 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559096](https://www.openstreetmap.org/node/2498559096) | 1.0–1.5 | 0.58 | 0.55 | −5.2% | 0.64 | **+10.2%** |  |
| 2 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [11835927803](https://www.openstreetmap.org/node/11835927803) | 1.2–1.7 | 0.65 | 0.61 | −6.1% | 0.60 | −7.7% |  |
| 3 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2529118092](https://www.openstreetmap.org/node/2529118092) | 1.4–2.0 | 1.77 | 1.72 | −2.9% | 1.82 | +2.8% |  |
| 4 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559123](https://www.openstreetmap.org/node/2498559123) | 1.6–2.3 | 1.78 | 1.76 | −0.9% | 1.77 | −0.8% |  |
| 5 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2498559125](https://www.openstreetmap.org/node/2498559125) | 1.3–1.5 | 1.28 | 1.21 | −5.4% | 1.18 | −7.8% |  |
| 6 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [13565516261](https://www.openstreetmap.org/node/13565516261) | 1.4–1.9 | 0.32 | 0.29 | −8.4% | 0.76 | **+136.3%** | Very thin trunk: the page showed 7 m although the phone was close to the tree |
| 7 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.1–1.4 | 0.75 | 0.73 | −3.2% | 0.72 | −3.8% | Repeated |
| 8 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.2–1.5 | 0.75 | 0.70 | −6.5% | 0.70 | −6.8% | Repeated |
| 9 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [1801661432](https://www.openstreetmap.org/node/1801661432) | 1.5–1.5 | 0.75 | 0.69 | −7.6% | 0.65 | **−13.2%** | Repeated |
| 10 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [2502713944](https://www.openstreetmap.org/node/2502713944) | 2.1–2.8 | 3.41 | 3.22 | −5.7% | 3.14 | −8.0% |  |
| 11 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 1.0–1.6 | 0.50 | 0.45 | **−10.3%** | 0.53 | +6.8% | Repeated |
| 12 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 | [12965131089](https://www.openstreetmap.org/node/12965131089) | 1.4–1.7 | 0.50 | 0.48 | −3.5% | 0.70 | **+39.2%** | Repeated |
| 13 | 2026-12-22 | ivanbranco | Pixel 9 | Chrome 159 | 1.58.263130293 | 1 |  | 1.1–1.7 | 0.39 | 0.33 | **−16.2%** | 0.35 | −9.4% |  |
