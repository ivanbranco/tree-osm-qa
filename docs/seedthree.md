[← DendrOSM](../README.md)

# Detailed drawings

The comparison windows ("Trunk comparison" and "Trunk from above" in the [tree card](scheda.md#trunk-comparison), "Top three compared" in [Record trees](pannello.md#top-three-compared)) can show, instead of the schematic drawing, a detailed tree: a model of the species generated with [SeedThree](https://github.com/SkyeShark/SeedThree) and brought to the mapped measurements. The idea comes from the [UrbanEye3D](https://github.com/Zkir/UrbanEye3D) plugin for JOSM, which uses SeedThree for its tree textures.

The same drawings are used by "Typical tree" in the species pages ([Tree card](scheda.md), "Typical sizes"), for the typical tree of the species; the drawing code is in `js/drawing.js`, shared by the map and the species pages.

The drawing is a model of the species, not of the tree: it does not reproduce its real shape (a hollow trunk, a pollarded or broken crown). The texts below the drawing say so.

## In the windows

When at least one tree of the window has a detailed drawing, an icon appears in the header next to ×: a circle cut diagonally, half flat brown and half wood with rings, and the window shows the detailed drawing (icon pressed, blue border). Pressed again, the window shows the schematic drawing; once more, the detailed one. Each window opens with the detailed drawing, also from the `compare=` address parameter: the choice is not remembered. The images (about 25 KB each, 100 KB at most) are loaded when the window opens; until they arrive, the schematic drawing stays.

* **Trunk comparison** and **the three tallest**: the tree from the side, as tall as `height`, with the crown as wide as `diameter_crown` (without it, the typical crown of the model, and a note says so). The trunk is drawn by the page with the mapped circumference at 1.3 m, the shape of the trunk of the model (narrowing upwards, flaring at the base) and the bark of the species; it is behind the crown, and in front of it below the first branch. The typical tree of the species is drawn in the same way, desaturated and lighter: the same model and height, with the typical circumference (height ÷ the median height/circumference of the species) and the typical crown for that circumference (× the median crown diameter/circumference of the species; for a species without it, the typical crown of the model), and a note gives its crown diameter; when the model cannot represent it (same rules as below), it stays schematic, and so does the typical trunk of all trees (OSM median). The person and the house stay as in the schematic drawing; the Leaning Tower of Pisa (trees taller than 40 m) and the Statue of Liberty (taller than 70 m) become the side view of a 3D model, in natural colours, the tower with its real lean (see [Landmarks](#landmarks)). Among the three tallest, a tree without a detailed drawing stays schematic, and a note says so; an estimated trunk is drawn lighter, as in the schematic drawing
* **Trunk from above** and **the three thickest trunks**: the trunk cut at 1.3 m, seen from above, without leaves: the wood-coloured circle is the mapped circumference, and around it the bark of the model below that height (the flare at the base). The wood has a few growth rings; for palms (`rings: 0` in `manifest.json`), which have none, it has scattered dots, the vascular bundles of the stem, closer together towards the edge. The three thickest are side by side, at the same scale, each with the outline of its position and its number above, instead of one inside the other
* **The three widest crowns**: the crowns seen from above, side by side at the same scale, with their natural colours and the circle of `diameter_crown` around each

## On the map (test)

A test, not listed among the keyboard shortcuts: the **S** key switches detailed crowns on the map on or off (the choice is remembered in the browser). From zoom 17, the crowns of the trees of these species become the image from above of a variant, as wide as the crown (`diameter_crown`, or the estimated crown), turned by an angle that is always the same for each tree. The variant is the one with the crown width and the height closest to the tree's (without `height`, the height that goes with its crown in the typical proportions of the species); a tree shorter or taller than all the variants of its species takes the one with the closest proportions. The outline of the crown stays (errors, monumental, sacred, landmark trees), and the crown stays clickable. Deciduous trees in the leafless phase of the seasons have an image of the same variant without leaves (`<variant>_bare.webp`, not for the species listed in `evergreen` in `species.json`; `seedthree/bare.mjs` makes its branches one pixel thicker and darker, otherwise they would almost disappear on the map); a tree whose image is missing stays schematic. The images are loaded only when trees that need them are in view.

## Which trees

Only the species with a model (the species names that the site groups with them count too; the genus alone does not), currently *Prunus avium*, *Pseudotsuga menziesii*, *Liquidambar styraciflua*, *Liriodendron tulipifera*, *Salix babylonica*, *Malus domestica*, *Platanus occidentalis*, *Acer rubrum*, *Platanus × hispanica*, *Acer platanoides*, *Aesculus hippocastanum*, *Fraxinus excelsior*, *Tilia cordata*, *Olea europaea*, *Juglans regia*, *Acer pseudoplatanus*, *Quercus robur*, *Tilia × europaea*, *Ficus carica*, *Betula papyrifera*, *Cornus florida*, *Punica granatum*, *Pinus ponderosa*, *Pinus taeda*, *Quercus alba*, *Fagus grandifolia*, *Populus tremuloides*, *Robinia pseudoacacia*, *Quercus rubra*, *Acer negundo*, *Acer saccharinum*, *Juglans nigra*, *Paulownia tomentosa*, *Prunus serotina*, *Cercis canadensis*, *Juniperus virginiana*, *Diospyros virginiana*, *Carya ovata*, *Sassafras albidum*, *Asimina triloba*, *Ilex opaca*, *Pinus longaeva* and the palms *Phoenix dactylifera*, *Phoenix canariensis*, *Trachycarpus fortunei*, *Washingtonia filifera*, *Washingtonia filifera* var. *robusta*, *Cocos nucifera*, *Syagrus romanzoffiana*, *Roystonea regia* and *Sabal palmetto*. A variety with a model of its own (now only var. *robusta*) has it with its name or one of its synonyms in `species=*` (*Washingtonia robusta*, *Washingtonia gracilis*…, listed in `synonyms` in `species.json`), or with the species in `species=*` and the variety in `taxon:variety=*` or `variety=*`; a tree with any other variety in those two tags has the model of its species. A tree stays schematic, also with the icon pressed, when:

* it has no `height` (side view) or no circumference (trunk seen from above)
* the height is outside 2–120 m, or the crown diameter outside 0.1–4 times the height
* the trunk is stockier than height/circumference 3, or more slender than 50 (the trunk of the model, which the drawn trunk covers)
* the model cannot reach the crown: the variant of its class (see below) is more than 15% narrower or wider, or needed its main branches opened by more than 30° (they would reach the ground), or should be stretched by more than 25% (or narrowed by more than 20%) to match the tree
* the trunk is wider than 5 m (the window draws a width reference behind it), or the tree has the circumference of each trunk in `multi_stemmed=*` (trunk seen from above)

The windows of the errors on the height/circumference ratio follow the same rules: with values the model cannot represent, the icon is not there.

## Images

The images are in `seedthree/img/`, one folder per species, with `manifest.json` (measurements of each image, read by the page). They are not made for each tree but for **variants**: classes of height (steps of ×1.6) and of crown diameter/height (steps of ×1.25), only those used by the trees of the regions and of the monumental trees map, plus the one of the typical tree of each species page (from the medians in `species/records.json`). The page brings the variant to the height of the tree and stretches it to the crown diameter. Each variant has a side image (with a thin trunk: the real one is drawn by the page, so the trunk class is not needed) and an image from above; each species has one image of the trunk cut at 1.3 m (the trunk alone, without branches) and one tile of bark. WebP, quality 60, twice the size shown in the window.

* **Height**: each species is drawn only in the classes of height at which its model works well, from half to 1.6 times the height the preset was made for (up to 2.2 times for the palms; `hk` in `manifest.json`). A shorter or a taller tree uses the nearest of these classes, with the same crown diameter/height, and the page brings it to the height of the tree
* **Crown not mapped**: the median class of the mapped crowns of the species (`wk0`) or, with fewer than 10 of them, the proportion of the model
* **Variants that cannot be used** (the model does not reach the crown, see [Which trees](#which-trees)) are marked in `manifest.json` (`"ok": 0`) and have no images

To fit the model to the measurements, `seedthree/bake/bake.js` changes the length of the trunk (height), the length of the main branches and, at their limit, their angle, then the length of the secondary branches (crown width; where the trunk divides near the ground, as in the eastern redbud, first the angle between its parts), and the thickness (trunk). The shape of the model changes in steps, because with other measurements the branches start at other points: it makes up to nine attempts, keeps the closest one and, for the small difference left, widens or narrows the whole tree. The presets of SeedThree are made for one size of tree, so the model is made fuller for taller trees and for crowns wider than the preset (more branches), and twigs and leaves follow the crown width, not the height (otherwise narrow crowns cannot be drawn); branch lengths that a preset gives in metres (such as the long branches of the American sycamore) are shortened with the crown when it is narrower than the preset; the cherry gets more branches, the weeping willow hanging curtains in proportion to the tree, and the foxglove tree is drawn without flowers.

The palms have no branches, so they are fitted with their own dials: the height of the stem (height), the length of the fronds (crown width; from 1 to 8 m, and for the fan palms from 0.3 to 2.2 times that of the model, with their stalk), and the thickness (trunk). They stand straight, their crown starts where the lowest fronds are attached, and the page draws their trunk almost without narrowing and without the flare at the base. With short fronds (less than 3 m; for the fan palms, less than 0.6 times that of the model) they get no dates, fruits or flowers, which have a fixed size. A tree whose crown is narrower or wider than these fronds allow stays schematic.

### Updating

The images are made locally, on a computer with Node.js and Chrome (or Edge):

```
cd seedthree
npm install
npm run bake
```

`npm run bake` downloads SeedThree at the version written in `seedthree/species.json` (only the code and the textures of the species used, into `seedthree/vendor/`, not in the repository), reads the trees of `data/regions` and `data/world` (downloaded first from the data release: `python scripts/data_release.py download`, see [Where the data is kept](dati.md#where-the-data-is-kept)), draws the variants that are missing, removes those no longer used and rewrites `manifest.json`. Run it again after the data of new regions or new trees of these species, and after regenerating the species pages (their medians can move the typical tree to another variant; until then, "Typical tree" stays schematic): until then, trees that need a variant that does not exist yet stay schematic (the summary of "Update tree data" says how many, see below). It draws up to three species at a time, each in its own browser (`--jobs=1` for one at a time), and saves `manifest.json` after each species: if it stops, or if a species fails, running it again resumes from the missing ones. At the end it lists the species of SeedThree that have trees in the data but no drawings.

The classes and the limits (steps, height and crown/height limits, the stockiest and the most slender trunk) are written by `bake.mjs` in `manifest.json`, and the page and the summaries of the Actions read them from there, so all of them decide in the same way which variant a tree needs and which trees stay schematic anyway.

* **Adding a species**: add it to `species.json` (Latin name and key of the SeedThree preset), run `npm run bake` and check the drawings before publishing them. `npm run bake -- --only=datePalm` (SeedThree keys, separated by commas) works only on those species and leaves the others in `manifest.json` as they are (together with `--all` it redraws all the images of those species). Evergreen species also go in `evergreen`. A variety goes in `species` with its accepted name (`Washingtonia filifera var. robusta`), and its other names in `synonyms`. Some SeedThree presets are not a tree with one trunk, and the bake cannot fit them to the measurements: the common hornbeam (a young coppiced stool, 1–2 m tall), the shrubs (such as the common juniper, the lilac and the oleander), the climbers and the cacti. They are listed in `skip` in `species.json`, and the lists of missing species (`npm run bake`, `scripts/status.py`, the "Update reference lists" summary) leave them out
* **Changing the version of SeedThree**: change `commit` in `species.json` and run `npm run bake` (with another version everything is redrawn); `npm run bake -- --all` redraws everything with the same version, for example after a change to `bake/bake.js`. SeedThree is still a beta version and a new version can change the look of the models: try it outside the project first

### Landmarks

The detailed references are side views of models from the [3D Model Repository](https://3dmr.eu), from the ground to the top of the model:

* `seedthree/img/pisa.webp`: [Leaning Tower of Pisa](https://3dmr.eu/model/112) (revision 2), seen from the east. The model is simpler than the real tower: its galleries have columns without arches
* `seedthree/img/liberty.webp`: [Statue of Liberty](https://3dmr.eu/model/74) (revision 1), seen from the front: the statue and its pedestal, without the star-shaped base of Fort Wood. The model has no scale and no colours: it is brought to 73.18 m (pedestal 27.13 m + statue 46.05 m) and coloured by height (granite, oxidised copper, gilded flame). The usual 93 m includes the base of Fort Wood

They are made by:

```
cd seedthree
npm run landmarks
```

which downloads the models into `seedthree/vendor/` (not in the repository), draws them with Chrome and prints the width and height of each image in metres (19.97 × 57.06 m and 22.07 × 73.18 m). If a model or its revision changes (`MODELS` in `seedthree/landmarks.mjs`), these values go in `CMP_REF_IMG` in `index.html`. `npm run bake` does not touch these images. The schematic outline of the statue in `index.html` (`CMP_LIB_SVG`) was traced from the same model.

### Checks in the Actions

No Action makes or changes the images; two of them only write a few lines in their summary (`scripts/seedthree_report.py`, which reads the trees that the Action has just downloaded from the [data release](dati.md#where-the-data-is-kept), and stops if they are missing):

* **"Update tree data"**, at the end of every run: how many trees of the species with drawings stay schematic only because the variant of their class has not been prepared yet, per species (with the number of variants), and a reminder to run `npm run bake` again locally. The trees that stay schematic because of the rules above (no height, measurements outside the limits, variants that the model cannot draw) are not counted. The trees are those of all the regions and of the monumental trees map, not only those of the regions updated by that run. With no such tree, there is no line
* **"Update reference lists"**, by itself on the 1st of every month (when started by hand, only with the "Also check the SeedThree species" box ticked): the species of the SeedThree models in its latest version on GitHub that have trees on the site but no drawings yet, with the number of trees (and of those with `height`), or a short line saying there are none; and, for information only, whether SeedThree has a version newer than the one in `species.json` (the drawings stay at that version until it is changed by hand). Of SeedThree it downloads only the list of the presets and their small files, no textures. The monthly run does only this: the reference lists are updated only when the Action is started by hand

## License

SeedThree © SkyeShark, [MIT License](https://github.com/SkyeShark/SeedThree/blob/main/LICENSE) (copied in `seedthree/img/SeedThree-LICENSE.txt`): the images in `seedthree/img/` are renders of its models, with its bark textures.

The Tower of Pisa (`seedthree/img/pisa.webp`) is a render of [Leaning Tower of Pisa](https://3dmr.eu/model/112) by ysimonx on the 3D Model Repository, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), with CC0 textures from ambientCG. The Statue of Liberty (`seedthree/img/liberty.webp`, and the outline of the schematic drawing) comes from [Statue of Liberty](https://3dmr.eu/model/74), contributed by phandangle on the 3D Model Repository (model by vikramart2001 on Sketchfab), [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
