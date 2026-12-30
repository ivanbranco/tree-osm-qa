# Measuring a trunk with the phone: what we know so far

DendrOSM has a [test page](https://ivanbranco.github.io/tree-osm-qa/trunk-test/) (in Italian for now) that measures the circumference of a trunk with an Android phone. To find out how far it can be trusted, the same trunks are measured with the page and with a tape; the tape measurement is taken twice, to be sure. This report says in words what came out; all the numbers are in the [table](measurements.md).

*Last updated on 30 December 2026: 60 measurements of 30 trunks, from 0.32 to 3.93 m, all by one person with one phone (Pixel 9), in four rounds and on one extra tree.*

## In short

- **From 50 cm of circumference up, it works well.** With the red arrow (versions 2 to 5 of the page) 38 measurements out of 39, of 25 trunks, were within 5% of the tape. The other one, on an oval trunk, was 6% over. The typical difference is 2.1%: about 1 cm on a trunk of 50 cm, 4 cm on one of 2 m.
- **Below 40 cm, a tape is safer.** With the red arrow alone the four measurements were off by 1 to 4 cm, up to 10%. The four with the edges adjusted on the photos, from 38 to 43 cm, were all within 5% (2 cm at most), but four are few.
- **Three readings take from half a minute to a minute** per tree, after finding the point at 1.30 m from the ground. Six take about a minute, on trunks below 1 m. Then there are the photos to adjust.
- **Over 3 m, six readings are better than three.** On the two trunks of that size three evenly spread readings can be up to 7% off, depending on the sides they are taken from; all the readings together were 2% off.

## How it works

You bring the tips of a red arrow to the edges of the trunk and take a reading, then do the same from two other sides. The phone knows how far it moved from one reading to the next, and only one circle fits between the tips of the arrow in all the readings: its circumference is the result.

Since version 3 you can also adjust the tips of the arrow at the end, on a photo of each reading. The photos stay in the memory of the page until you finish: they are never saved or sent.

Since version 5 a small map at the bottom of the screen, with the trunk seen from above, shows where you are, the readings already taken and the place of the next one. It replaces the written advice. The circumference is shown only at the end, so that it does not influence the readings. If you finish a trunk over 3 m with fewer than six readings, the page suggests going on up to six; the ones already taken stay valid. If the trunk turns out to be over 3 m only after adjusting the photos, it suggests measuring it again.

## What the measurements showed

**The drawing on the screen matters.** The first version of the page had two yellow lines on a darkened background, with small bars just outside them, over the edges of the trunk. All its 13 measurements were below the tape, by 6.1% on average. The second version has a red arrow and draws nothing outside its tips. On the same trunks the average is −1.4%, and 9 trunks out of 10 are closer to the tape.

**It was not just a matter of getting closer.** In the second round the trunks also filled more of the screen: about half, instead of a quarter. So one of them (0.75 m) was also measured on purpose from 2–3 m, where it filled only a sixth of the screen. The results were −3.4%, +0.5% and +1.5%, against −3.2%, −6.5% and −7.6% with the yellow lines. More practice may have helped too.

**Half of the screen is enough.** The same slip of the finger weighs less when the trunk looks bigger, so half of the screen is still a good rule. According to a simulation, going from half to three quarters gains less than half a percentage point, and only with trunks over 1 m.

**New trees went almost as well.** The second round was on the same trees as the first, already measured with the tape. The third was on 13 other trunks from 50 cm up, among them two horse chestnuts, a Douglas fir, a ginkgo, a yew, three sweetgums and a hackberry, from 0.52 to 3.93 m. The 16 results were between −4.9% and +6.0%, with a typical difference of 2.4%. An oak of 1.50 m, chosen at random on another day, gave −0.3%. The fourth round, not finished yet, has five new trunks, from 0.42 to 0.82 m, and an oval one already measured in the third. Its 8 results are between −4.9% and −0.4%, with a typical difference of 2.5%.

**The photos make up for a quick reading.** In the second round the arrow was fitted to the trunk with the finger in almost every reading. In the first seven measurements of the third it stayed at its initial length in 17 readings out of 21, and the edges were adjusted on the photos at the end. That brought 6 results out of 7 closer to the tape, and the typical difference from 3.7% to 1.9%. It is as precise as placing the arrow carefully, not more. In the two measurements in fog the arrow was placed carefully in every reading, and the photos changed little: the results went from +1.7% to +0.9% and from −0.2% to +0.3%.

On the last day of the third round the arrow got little attention on purpose: it stayed at its initial length in 25 readings out of 30, and everything was left to the photos. Without them 3 results out of 9 would have been over 10% off, one by 43%; with them none was, and the typical difference went from 7.9% to 2.6%. In the fourth round, instead, the results were already within 4% of the tape before the photos, and the typical difference went from 1.9% to 2.5%.

So the photos help when the arrow is far off. Of the 27 measurements that have them, 6 were more than 5% off before the photos: all of them ended up closer to the tape, and the typical difference went from 9.6% to 2.4%. Of the 21 that were already within 5%, 10 ended up closer and 10 farther, and the last one stayed the same.

**Too much zoom is confusing.** In version 3 there were two photos for each reading, one for each edge, enlarged four times: it was hard to tell what they showed. Since version 4 there is one photo for each reading, with the whole trunk. According to a simulation, an error of about one pixel on every tip now changes the result by about 0.2%, instead of less than 0.1%: very little compared with the differences from the tape.

**Movements work better than distances.** Until 30 December 2026 the page also calculated the circumference in a second way, from the distance to the bark estimated by the phone. That was over 10% off in 14 measurements out of 60, and the two largest errors were on trunks below 40 cm: once the result was more than double. This is why it was removed; the numbers below come from the measurements taken before. The way based on how the phone moved was over 10% off in 3 out of 60, only once with the red arrow. On the last day of the third round the distance was more than 15% wrong in only one reading out of 30. The errors came from the arrow: this second way does not use the photos, so it counted the arrow as it was before any adjustment. With the edges of the photos its nine results would have been within 8%. In the fourth round the distance was wrong in one reading out of 33 (1.61 m instead of 0.67 m): that result was 41% over, the other seven were within 4%. The page still shows the distance, when the phone estimates it, to help find the right place, and it should now open on phones without that estimate too (not tried on a real one yet).

**Up close, fog and drizzle were not a problem.** Two measurements were taken in fog, about 60 cm from the bark. They gave +0.9% and +0.3%: the same as the tape, to the centimetre. The distance estimated by the phone was wrong in two readings out of six, once 1.21 m instead of 0.59 m. That had already happened on the other days, and the result does not depend on it. The fourth round was in a light drizzle, from 50 to 90 cm away: all its results are within 5% of the tape.

**Thin trunks are hard.** At half a metre the picture is often out of focus, and a few millimetres at the edges already make several percent. With the arrow alone, the two trunks below 40 cm gave −3.0% and +9.2% (0.32 m), −10.1% and −2.3% (0.38 m). The photos seem to help here too: the 0.38 m trunk gave +0.1%, and another one of 0.39 m gave −1.2%. Before the photos they were at +21.8% and +42.7%, because the arrow was much longer than the trunk was wide. The two trunks between 40 and 50 cm gave −4.9% (0.42 m) and −0.4% (0.43 m).

**Trunks over 3 m need more than three readings.** Two were measured from more sides: one of 3.41 m from seven, and a monumental sweetgum of 3.93 m from six, whose widest side is almost a fifth wider than the narrowest. All the readings together gave −2.2% on both. Three evenly spread readings, chosen among them, would have given from −4.4% to −0.6% on the first and from −6.7% to +0.8% on the second: depending on the sides, the result changes by 13 and by 29 cm. On the three thinner trunks measured from six sides (0.60, 0.71 and 0.96 m) it changes by 2.4 cm at most. From 50 cm to 2.90 m, 31 measurements out of 32 with three readings were within 5%. This is why the page suggests six readings from 3 m up. The limit is based on two trunks only.

**On an oval trunk it matters where you stand.** From 50 cm up, the only result over 5% was on a trunk of 0.96 m noted as oval: +6.0%, and +4.7% when repeated. Both times the third reading was almost opposite the first (200° and 193° around the trunk, instead of 240°), so the two saw almost the same edges, and from there the trunk looks wider than from the second position. According to a simulation, on a trunk 1.2 times as long as it is wide this alone can move the result by up to 4%. With three evenly spread readings the shape makes almost no difference.

The fourth round confirms it. Measured again from six evenly spread sides, the same trunk gave −0.8%. Three evenly spread readings among those six give from −1.3% to 0.0%; three readings with two of them opposite each other, from −5.2% to +3.9%.

**The map makes the steps even.** Even steps are hard to do by eye: with the earlier versions the third reading was on average only 94° from the second, and in 18 of the 37 red-arrow measurements with three readings two of them were nearly opposite each other. On the whole this did not make the results worse: from 50 cm up the typical difference was 1.8%, against 2.0% for the others. But both measurements of the oval trunk were among them, so version 5 shows the places on a map, and asks for one more reading when two are nearly opposite. In its first 8 measurements the steps were between 51° and 65° instead of 60°, and between 115° and 121° instead of 120°, and the third reading was always enough. The results are not more precise for this, so far, except on the oval trunk: from 50 cm up the typical difference is 2.5% (6 measurements), against 1.9% for the versions from 2 to 4.

**Six readings forgive uneven steps.** For oval, irregular and big trunks it is better to go on up to six readings, one every sixth of a turn. In the same simulation, with steps as uneven as the ones made by eye, the typical error due to the position goes from 1.7% with three readings to 0.6% with six, and nine times out of ten it stays below 1.4% instead of 3.3%. Four or five readings help less.

**A third of a turn can be enough.** The three readings of the oak were only 50° and 79° apart: the phone moved about a third of the way around the trunk. According to a simulation, three readings 60° apart are as precise as three readings 120° apart, also on oval or irregular trunks, because in both cases the edges they see are spread evenly around the trunk. A quarter of a turn (90°) is less good on those trunks: the first and the third reading see almost the same two edges, from opposite sides. A trunk of 1.78 m was measured both ways, one after the other: −2.6% with readings 100° and 116° apart, −1.8% with readings 50° and 38° apart. Other real readings to compare: a trunk of 1.77 m gave +0.5% with readings about 70° apart, and three readings about 60° apart, chosen among the seven of the 3.41 m trunk, give from −2.6% to −1.6%. On the irregular 3.93 m trunk three readings are not enough either way: from −6.7% to +0.3% about 60° apart, −5.3% and +0.8% about 120° apart.

In the fourth round three trunks were measured from one side only, with readings about 60° apart, as when there is a wall behind: −0.4% (0.43 m), −4.6% (0.60 m) and −3.5% (0.71 m). The last two were then measured from six sides, and gave −2.8% and −2.1%. Among those six readings, and among the six of the oval trunk, three readings 60° apart give the same result as three 120° apart, within 2 percentage points.

**A slight lean changes little.** The 1.37 m sweetgum leans a little, and the phone was turned by up to 8° to keep the arrow at right angles to the trunk. Measured twice, it gave −4.9% and −3.1%. Taking that turn into account in the calculation would change the results by less than half a percentage point.

**No correction is applied.** With the red arrow, from 50 cm up, the phone is 1.3% below the tape on average. There is no clear sign that it depends on the size of the trunk. Adding that much to every result would bring the average to zero but the largest difference from 6% to 7%, and all the measurements come from one person and one phone. So the page shows the result as it is.

## How to get a good measurement

1. Mark the point at 1.30 m from the ground.
2. Move until the trunk fills about half of the screen, or a little more, but stay at least 50 cm away.
3. Bring the tips of the arrow to the edges of the trunk, looking only at the bark.
4. Take a reading, then walk around the trunk to the next number on the small map: when you are there, a blue ring appears around it. Three readings, a third of a turn apart, are enough. If the trunk is oval, irregular or over 3 m, go on up to six. If you cannot walk behind it, for example because of a wall, start from one side, next to the wall, and take the second reading at the small circle halfway to the number 2: three readings a sixth of a turn apart are enough.
5. At the end, move the tips of the arrow on each photo until they touch the edges of the bark. If an edge is blurred, stop in the middle of the blur.

## What we do not know yet

- How it goes with other phones and other people.
- Whether the photos are worth it when the arrow is already well placed: so far they moved as many results closer to the tape as farther from it.
- Big trunks: only four are over 2 m, and only two are over 3 m. Neither of the two was measured with the map of version 5, and the limit from which six readings are needed may not be exactly 3 m.
- What to do with a trunk over 3 m that has a wall or a fence behind: three readings from one side are too few, and six all around are not possible.
- How it goes with ivy, deep furrows, strongly leaning or very irregular trunks.
- Where exactly the limit for thin trunks is: only four trunks below 50 cm were measured with the photos, all between 38 and 43 cm.

A margin of ±5% from 50 cm up is a first estimate, based on these measurements only: 1 result out of 39 is outside it.

If you have an Android phone, a tape and a few trees nearby, you can [send your measurements](https://github.com/ivanbranco/tree-osm-qa/issues/new?template=trunk-measurements.yml). Use the phone first and the tape after, so that the tape does not influence you. The ones that are far off are the most useful.
