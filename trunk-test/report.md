# Measuring a trunk with the phone: what we know so far

DendrOSM has a [test page](https://ivanbranco.github.io/tree-osm-qa/trunk-test/) (in Italian for now) that measures the circumference of a trunk with an Android phone. To find out how far it can be trusted, the same trunks are measured with the page and with a tape; the tape measurement is taken twice, to be sure. This report says in words what came out; all the numbers are in the [table](measurements.md).

*Last updated on 27 December 2026: 43 measurements of 19 trunks, from 0.32 to 3.41 m, all by one person with one phone (Pixel 9), in three rounds and on one extra tree.*

## In short

- **From 50 cm of circumference up, it works well.** With the red arrow (versions 2 to 4 of the page) all 26 measurements, of 17 trunks, were within 5% of the tape. The typical difference is 1.7%: about 1 cm on a trunk of 65 cm, 3 cm on one of 1.8 m.
- **Below 40 cm, a tape is better.** The four measurements were off by 1 to 5 cm, up to 12.5%.
- **The three readings take about a minute** per tree, after finding the point at 1.30 m from the ground. Then there are the photos to adjust.

## How it works

You bring the tips of a red arrow to the edges of the trunk and take a reading, then do the same from two other sides. The phone knows how far it moved from one reading to the next, and only one circle fits between the tips of the arrow in all the readings: its circumference is the result.

Since version 3 you can also adjust the tips of the arrow at the end, on a photo of each reading. The photos stay in the memory of the page until you finish: they are never saved or sent.

## What the measurements showed

**The drawing on the screen matters.** The first version of the page had two yellow lines on a darkened background, with small bars just outside them, over the edges of the trunk. All its 13 measurements were below the tape, by 6.3% on average. The second version has a red arrow and draws nothing outside its tips. On the same trunks the average is −1.6%, and 9 trunks out of 10 are closer to the tape.

**It was not just a matter of getting closer.** In the second round the trunks also filled more of the screen: about half, instead of a quarter. So one of them (0.75 m) was also measured on purpose from 2–3 m, where it filled only a sixth of the screen. The results were −3.4%, +0.5% and +1.5%, against −3.2%, −6.5% and −7.6% with the yellow lines. More practice may have helped too.

**Half of the screen is enough.** The same slip of the finger weighs less when the trunk looks bigger, so half of the screen is still a good rule. According to a simulation, going from half to three quarters gains less than half a percentage point, and only with trunks over 1 m.

**New trees went just as well.** The second round was on the same trees as the first, already measured with the tape. The third was on eight other trees: two horse chestnuts, a Douglas fir, a ginkgo, a yew, a sweetgum, a hackberry and another broadleaved tree, from 0.52 to 2.90 m. The nine results were between −4.9% and +1.9%, with a typical difference of 1.8%. An oak of 1.50 m, chosen at random on another day, gave −0.3%.

**The photos make up for a quick reading.** In the second round the arrow was fitted to the trunk with the finger in almost every reading. In the first seven measurements of the third it stayed at its initial length in 17 readings out of 21, and the edges were adjusted on the photos at the end. That brought 6 results out of 7 closer to the tape, and the typical difference from 3.7% to 1.9%. It is as precise as placing the arrow carefully, not more. In the two measurements in fog the arrow was placed carefully in every reading, and the photos changed little: the results went from +1.7% to +0.9% and from −0.2% to +0.3%. The oak was the quickest of all, three readings in half a minute, with the arrow always at its initial length: the photos brought the result from +0.6% to −0.3%.

**Too much zoom is confusing.** In version 3 there were two photos for each reading, one for each edge, enlarged four times: it was hard to tell what they showed. Since version 4 there is one photo for each reading, with the whole trunk. According to a simulation, an error of about one pixel on every tip now changes the result by about 0.2%, instead of less than 0.1%: very little compared with the differences from the tape.

**Movements work better than distances.** The page also calculates the circumference in a second way, from the distance to the bark estimated by the phone. That was over 10% off in 9 measurements out of 43, and the three largest errors were on trunks of about 50 cm or less: once the result was more than double. The way based on how the phone moved was over 10% off in 3 out of 43, only once with the red arrow.

**Up close, fog was not a problem.** Two measurements were taken in fog, about 60 cm from the bark. They gave +0.9% and +0.3%: the same as the tape, to the centimetre. The distance estimated by the phone was wrong in two readings out of six, once 1.21 m instead of 0.59 m. That had already happened on the other days, and the result does not depend on it.

**Thin trunks are hard.** At half a metre the picture is often out of focus, and a few millimetres at the edges already make several percent. The two trunks below 40 cm gave −3.0% and +9.2% (0.32 m), −12.5% and −4.8% (0.39 m).

**More sides make a big trunk steadier.** The 3.41 m trunk was also measured from seven sides. Choosing three well spread sides among the seven, the result goes from −6.3% to −0.6%; choosing five, from −3.8% to −0.3%.

**A third of a turn can be enough.** The three readings of the oak were only 50° and 79° apart: the phone moved about a third of the way around the trunk. According to a simulation, three readings 60° apart are as precise as three readings 120° apart, also on oval or irregular trunks, because in both cases the edges they see are spread evenly around the trunk. A quarter of a turn (90°) is less good on those trunks: the first and the third reading see almost the same two edges, from opposite sides. There are few real readings to compare: besides the oak, a trunk of 1.77 m gave +0.5% with readings about 70° apart, and three readings about 60° apart, chosen among the seven of the 3.41 m trunk, give from −2.6% to −1.6%.

**A slight lean changes little.** The sweetgum (1.37 m) leans a little, and the phone was turned by up to 8° to keep the arrow at right angles to the trunk. Measured twice, it gave −4.9% and −3.1%. Taking that turn into account in the calculation would change the results by less than half a percentage point.

**No correction is applied.** With the red arrow, from 50 cm up, the phone is 1.3% below the tape on average, and the photos did not change that. There is no clear sign that it depends on the size of the trunk. Adding 1.5% to every result would bring the largest difference from 4.9% to 3.5%, but all the measurements come from one person and one phone. So for now the page shows the result as it is.

## How to get a good measurement

1. Mark the point at 1.30 m from the ground.
2. Move until the trunk fills about half of the screen, or a little more, but stay at least 50 cm away.
3. Bring the tips of the arrow to the edges of the trunk, looking only at the bark and not at the number.
4. Take readings from three sides, a third of a turn apart, without closing the measurement. With a big trunk four or five sides are better.
5. At the end, move the tips of the arrow on each photo until they touch the edges of the bark. If an edge is blurred, stop in the middle of the blur.

## What we do not know yet

- How it goes with other phones and other people.
- How precise version 4 is: there are only three measurements with it, all within 1% of the tape.
- Whether a careful arrow and the photos together are more precise than one of the two: only the two measurements in fog were done that way.
- Whether readings 60° apart are really as good as going all the way around, on oval or irregular trunks.
- How it goes with ivy, deep furrows, strongly leaning or very irregular trunks.
- Where exactly the limit for thin trunks is: nothing was measured between 40 and 50 cm.
- Big trunks: only three are over 2 m, and only one is over 3 m.

A margin of ±5% from 50 cm up is a first estimate, based on these measurements only.

If you have an Android phone, a tape and a few trees nearby, you can [send your measurements](https://github.com/ivanbranco/tree-osm-qa/issues/new?template=trunk-measurements.yml). Use the phone first and the tape after, so that the tape does not influence you. The ones that are far off are the most useful.
