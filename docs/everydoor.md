[← DendrOSM](../README.md)

# Every Door plugin

A plugin for [Every Door](https://every-door.app/), an Android and iOS OpenStreetMap editor. It adds trees with the species and the tags that follow from it, using the same reference lists as DendrOSM, and draws trees on the Every Door map with the crown shapes of the DendrOSM map.

Written and tested with Every Door 7.1.

## Installing

Open this link on the phone, with Every Door installed:

https://plugins.every-door.app/i/dendrosm?url=https%3A%2F%2Fivanbranco.github.io%2Ftree-osm-qa%2Feverydoor%2Fdendrosm.edp

Or download [`dendrosm.edp`](https://ivanbranco.github.io/tree-osm-qa/everydoor/dendrosm.edp) and open it with Every Door. The plugin is then listed in "Settings → Plugins", where it can be disabled or deleted.

After updating an installed copy, close Every Door completely (remove it from the recent apps, or force stop it in the Android settings) and open it again: until then the type search keeps the order of results of the previous version, and presets new in this version come after all the others.

If the plugin cannot be enabled, the reason is in "Settings → About → System Log".

## Tree types

Every Door shows an object according to its type. With the plugin, the type of a tree is its leaf type and leaf cycle, and each type has its own icon: the shape comes from the leaf type and is the one of the DendrOSM legend, the colour comes from the leaf cycle. The colours are not those of the map: deciduous is orange, evergreen dark green, and a tree without `leaf_cycle` grey-green.

![Icons of the plugin next to the DendrOSM map legend](img/everydoor-icons.png)

The type and the icon are decided in this order:

1. A palm: `leaf_type=palm`, or `taxon:family`, `family` or `taxon=Arecaceae`, `taxon:en=Palm`, `crown_type=I`, or a palm species of the species list. This counts more than the other leaf tags, as on the map
2. `leaf_type` and `leaf_cycle` both present: Broadleaved deciduous, Broadleaved evergreen, Needleleaved deciduous, Needleleaved evergreen
3. Otherwise the species, if it is in the [species list](https://wiki.openstreetmap.org/wiki/Tag:natural%3Dtree/List_of_Species), and then the genus, if it is in the [genus list](https://wiki.openstreetmap.org/wiki/Tag:natural%3Dtree/List_of_Genus,_Leaf_cycle,_Leaf_type): the tree gets the type that the list gives for it
4. Only `leaf_type`: Broadleaved or Needleleaved, in grey-green. Only `leaf_cycle`: Deciduous or Evergreen, as a circle
5. None of these: the Tree type of Every Door, with a grey-green circle

Stumps (`natural=tree_stump`) have their own type, with the X of the map.

Every Door compares values exactly as they are written: `species=Quercus ilex` is recognised, `species=quercus ilex` or a name with the author is not.

## Species and genera

All the species and genera of the two lists can be found from the type search (the + button of the micromapping mode, or the title of the editor of an existing tree), by scientific name or by common name in Italian and English. The common names come from Wikidata and are not reviewed: 595 species have an English one, 186 an Italian one. The synonyms of `scripts/whitelist.json` lead to the species too, for example `Platanus acerifolia` to `Platanus × hispanica`. Typing the name of a genus lists the genus first, then its species.

For a tree whose species and genus are not known, "Tree (unknown species)" is the first result when typing "tree" or "albero", before the species with these words in their common name. It sets only `natural=tree`.

Choosing a species sets `natural=tree`, `species`, `species:wikidata`, `leaf_type` and `leaf_cycle`, with the values of the species list. Choosing a genus sets `natural=tree`, `genus`, `leaf_type`, and `leaf_cycle` only when it is the same for the whole genus. Other tags of the tree are kept.

On a tree that already has the species but not the tags that follow from it, choosing the same species again adds them.

When changing from a species to a genus, `species` and `species:wikidata` of the previous species remain and must be removed by hand. An existing `genus` is never changed.

## On the map

In the micromapping mode trees and stumps have the icons above instead of coloured dots, and the legend names the types. Every Door counts a separate legend entry for each species or genus whose type is taken from the list, so the same type name can appear more than once, and it shows icons for at most six entries at a time: beyond that, objects are black dots.

The plugin adds no mode of its own.

## How it is built

`everydoor/build_plugin.py` writes `everydoor/dendrosm.edp` from `scripts/species_list.json`, `scripts/genus_list.json`, the palm genera of `scripts/fetch_trees.py`, the synonyms of `scripts/whitelist.json` and the common names in `everydoor/names.json` (downloaded from Wikidata by `everydoor/fetch_names.py`). The version is `major.minor` (from 8.1; earlier versions were whole numbers, up to 8), set so that Every Door updates an installed copy: the script downloads the plugin published at plugins.every-door.app and keeps its version if the content is the same, or raises the minor number if it changed (8.9 is followed by 8.10), so builds that were never uploaded don't make the number grow. The major number is changed by hand in `everydoor/version.json` for an important new feature. Without a connection the script uses the counter in `everydoor/version.json`, which goes up when the content changes. With `--preview` it also redraws the image above. A version uploaded to plugins.every-door.app is announced in the [Feed](pannello.md#feed) of the site, after its next daily update.

The plugin has no code: Every Door 7.1 plugins are a configuration file, so wrong values cannot be fixed automatically. The order of the search results is the order of the presets in the file: Every Door 7.1 lists plugin presets as they were loaded, before its own presets, and shows at most 14 results.
