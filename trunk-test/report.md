# Measuring a trunk with the phone: what we know so far

DendrOSM has a [test page](https://ivanbranco.github.io/tree-osm-qa/trunk-test/) (in Italian for now) that measures the circumference of a trunk with an Android phone. To find out how far it can be trusted, the same trunks are measured with the page and with a tape. This report says in words what came out; all the numbers are in the [table](measurements.md).

*Last updated on 22 December 2026: 33 measurements of 10 trunks, from 0.32 to 3.41 m, all by one person with one phone (Pixel 9), in two rounds on the same day.*

## In short

- **From 50 cm of circumference up, it works well.** With the red arrow (version 2 of the page) all 16 measurements were within 5% of the tape. The typical difference is 1.7%: about 1 cm on a trunk of 65 cm, 3 cm on one of 1.8 m.
- **Below 40 cm, a tape is better.** The four measurements were off by 1 to 5 cm, up to 12.5%.
- **It takes about a minute** per tree, after finding the point at 1.30 m from the ground.

## How it works

You bring the tips of a red arrow to the edges of the trunk and take a reading, then do the same from two other sides. The phone knows how far it moved from one reading to the next, and only one circle fits between the tips of the arrow in all the readings: its circumference is the result.

Since version 3 you can also adjust the tips of the arrow at the end, on two enlarged photos for each reading. The photos stay in the memory of the page until you finish: they are never saved or sent.

## What the measurements showed

**The drawing on the screen matters.** The first version of the page had two yellow lines on a darkened background, with small bars just outside them, over the edges of the trunk. All its 13 measurements were below the tape, by 6.3% on average. The second version has a red arrow and draws nothing outside its tips. On the same trunks the average is −1.6%, and 9 trunks out of 10 are closer to the tape.

**It was not just a matter of getting closer.** In the second round the trunks also filled more of the screen: about half, instead of a quarter. So one of them (0.75 m) was also measured on purpose from 2–3 m, where it filled only a sixth of the screen. The results were −3.4%, +0.5% and +1.5%, against −3.2%, −6.5% and −7.6% with the yellow lines. More practice may have helped too.

**Half of the screen is enough.** The same slip of the finger weighs less when the trunk looks bigger, so half of the screen is still a good rule. According to a simulation, going from half to three quarters gains less than half a percentage point, and only with trunks over 1 m.

**Movements work better than distances.** The page also calculates the circumference in a second way, from the distance to the bark estimated by the phone. That was over 10% off in 6 measurements out of 33, and the largest errors were on trunks of 50 cm or less: once the result was more than double. The way based on how the phone moved was over 10% off in 3 out of 33, only once with the red arrow.

**Thin trunks are hard.** At half a metre the picture is often out of focus, and a few millimetres at the edges already make several percent. The two trunks below 40 cm gave −3.0% and +9.2% (0.32 m), −12.5% and −4.8% (0.39 m).

**More sides make a big trunk steadier.** The 3.41 m trunk was also measured from seven sides. Choosing three well spread sides among the seven, the result goes from −6.3% to −0.6%; choosing five, from −3.8% to −0.3%.

**No correction is applied.** From 50 cm up the phone is still 1.3% below the tape on average. It is a small difference and there is no sign that it depends on the size of the trunk, so for now the page shows the result as it is.

## How to get a good measurement

1. Mark the point at 1.30 m from the ground.
2. Move until the trunk fills about half of the screen, or a little more, but stay at least 50 cm away.
3. Bring the tips of the arrow to the edges of the trunk, looking only at the bark and not at the number.
4. Take readings from three sides, a third of a turn apart, without closing the measurement. With a big trunk four or five sides are better.
5. At the end, drag each enlarged photo until the tip of the arrow touches the edge of the bark. If the edge is blurred, stop in the middle of the blur.

## What we do not know yet

- How it goes on trees that are new to the person measuring. The second round was on the same trees as the first, with the tape values taken that morning: they were not looked at while measuring, but the page shows the result while you move the arrow.
- How much the enlarged photos help: they were added after the second round. In a simulation, placing the tips more precisely brings the typical error from about 1.1% to 0.8%.
- How it goes with other phones and other people.
- How it goes with ivy, deep furrows, leaning or very irregular trunks.
- Where exactly the limit for thin trunks is: nothing was measured between 40 and 50 cm.
- Big trunks: only one is over 2 m.

A margin of ±5% from 50 cm up is a first estimate, based on these measurements only.

If you have an Android phone, a tape and a few trees nearby, you can [send your measurements](https://github.com/ivanbranco/tree-osm-qa/issues/new?template=trunk-measurements.yml). Use the phone first and the tape after, so that the tape does not influence you. The ones that are far off are the most useful.
