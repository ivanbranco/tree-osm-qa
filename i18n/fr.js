// DendrOSM – French texts (issue #103). How to translate: docs/translating.md
// The texts still to translate are already in this file, in English, each below a "// TODO translate" line (new
// ones are added at the end): replace the English text with the translation. To find them, search for "TODO".
// Names with "/" are texts inside a group (for example "josmMulti/zoom"); groups can also be written as blocks, as below.
// First version: machine translation (Mistral) by sylvain-m, to be proofread.
window.DENDROSM_I18N = {
    pageTitle: "DendrOSM – QA des arbres d'OpenStreetMap", title: "DendrOSM", github: "Code source", subtitle: "Contrôle qualité des arbres d'OpenStreetMap",
    osmAttribution: "© contributeurs <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>",
    grayBg: "Fond en niveaux de gris (touche B)",
    colorBg: "Fond en couleurs (touche B)",
    dice: "Une erreur au hasard (touche D)",
    locate: "Aller à ma position", locateOff: "Position indisponible",
    locateError: "position indisponible",
    editMenu: "Modifier", osmPage: "Page sur OpenStreetMap", editId: "Modifier avec iD", editJosm: "Ouvrir dans JOSM", editMapComplete: "Ouvrir dans MapComplete",
    fixJosm: "Corriger avec JOSM", fixRemoved: "(à retirer)", gphotos: "Google Photos",
    josmMulti: {
      zoom: z => `Pour corriger avec JOSM les arbres visibles, il faut un zoom d'au moins ${z}.`,
      none: "Aucun arbre visible n'a de correction à passer à JOSM. Charger quand même dans JOSM la zone visible ?",
      noneWide: "Aucun arbre visible n'a de correction à passer à JOSM.",
      ask: (n, all, max) => `Envoyer à JOSM les corrections de ${n} arbres${all > n ? ` (les ${max} premiers sur ${all} visibles)` : ""} ? JOSM les affiche une par une avant de les appliquer.`,
      fail: "JOSM ne répond pas : vérifier qu'il est ouvert avec le contrôle à distance activé et que le navigateur peut accéder au réseau local." },
    allRegions: "← Tous les pays", chooseRegion: "Choisir une région…",
    requestRegion: "+ Demander une nouvelle région…", reqAsk: "Voulez-vous ajouter cette région à DendrOSM ?",
    reqContact: (gh, osm) => `${gh("Ouvrir une issue")} ou ${osm("écrivez-moi")}`,
    scaleLow: "moins d'erreurs", scaleHigh: "plus d'erreurs", tipErr: p => ` · ${p} avec erreurs`,
    regionOpt: (name, n) => `${name} (${fmtN(n)} arbres)`,
    allTaxa: "Tous les genres et les espèces", unknown: "Inconnu", withSpecies: "Avec species", genusGroup: "Genre", speciesGroup: "Espèce",
    allIssues: "Toutes les erreurs", onlyIssues: "Seulement les erreurs", noIssues: "Aucune erreur",
    recentIssues: n => `Modifiés dans les ${n} derniers jours`,
    allOfGroup: g => `Toutes les erreurs de « ${g} »`,
    download: "Télécharger ces erreurs pour toute la région (GeoJSON)",
    speciesPages: "Fiches des espèces", speciesPage: "Fiche de l'espèce",
    issueGroups: { size: "Mesures", name: "Nom de l'espèce et du genre", wikidata: "Wikidata",
      links: "Liens, sources et arbres monumentaux", other: "Autres tags" },
    legend: "Légende", legMonument: "Arbre monumental", legSacred: "Arbre sacré", legLandmark: "Landmark", legIssues: "Avec problèmes",
    // TODO check "legMasaf": the English text changed and is now: "Wikidata/MASAF trees"
    legMonSacred: "Monumental et sacré", legMasaf: "Liste MASAF", legToggle: "Cliquez pour afficher ou masquer",
    legTrunk: "Tronc", legTrunkEst: "Tronc estimé", legStump: "Souche", legRow: "Alignement",
    legStems: "Plusieurs troncs", legIvy: "Couvert de lierre", legFruit: "Fleurs et fruits (saisonniers)", legXmas: "Sapin de Noël", legMart: "Martenitsa",
    legColors: "Couleurs des espèces (activées)", legColorsOff: "Couleurs des espèces (désactivées)",
    legSeasons: "Caducifolié (saisons)",
    legSeasonsToggle: "Cliquez pour désactiver ou réactiver les saisons (désactivées, les caducifoliés ont des feuilles toute l'année)",
    legColorsToggle: "Cliquez pour désactiver ou réactiver les couleurs des espèces (désactivées, les houppiers prennent la couleur du cycle foliaire)",
    legFruitAlways: "Fleurs et fruits (toujours)", legFruitOff: "Fleurs et fruits (masqués)",
    legFruitToggle: "Cliquez pour changer : fleurs et fruits seulement pendant leur saison, toujours, ou masqués",
    legTips: {
      legMonument: "denotation=natural_monument ou monument=tree, ou membre d'une relation avec ref:masaf (ensemble homogène de la liste MASAF)",
      legSacred: "ref:zapis=*, sacred_tree=*, place_of_worship=sacred_tree ou religion=shinto",
      legMonSacred: "denotation=natural_monument et aussi ref:zapis=*, sacred_tree=*, place_of_worship=sacred_tree ou religion=shinto (à partir du zoom 16)",
      // TODO check "legTips/legMasaf": the English text changed and is now: "Monumental trees of Wikidata (instance of Q811534) that no OpenStreetMap tree has in wikidata, and trees of the MASAF list of monumental trees of Italy that no OpenStreetMap element has in ref:masaf (from zoom 7)"
      legMasaf: "Arbres de la liste des arbres monumentaux d'Italie du MASAF qui, sur OpenStreetMap, n'ont pas encore de nœud avec leur ref:masaf ni d'arbre monumental du même genre à moins de 25 m (à partir du zoom 7)",
      legLandmark: "denotation=landmark",
      legIssues: "Au moins une erreur",
      legDeciduous: "leaf_cycle=deciduous ou semi_deciduous, ou estimé",
      legSeasons: "leaf_cycle=deciduous ou semi_deciduous, ou estimé. Avec les saisons actives, l'aspect suit la date du jour : feuilles d'avril à septembre, couleurs d'automne en octobre et novembre, arbre dénudé de décembre à mars (à partir du zoom 16, seul le contour). Chaque arbre change de phase jusqu'à 10 jours avant ou après. Toutes les phases avec leaf_type=broadleaved ; avec needleleaved, seulement la phase dénudée. Dans l'hémisphère sud, les mois se décalent de 6",
      legEvergreen: "leaf_cycle=evergreen ou semi_evergreen, ou estimé",
      legNoCycle: "leaf_cycle manquant et non estimé",
      legTrunk: "circumference=* ou diameter=*",
      legTrunkEst: "Estimé d'après height ou diameter_crown",
      legStems: "multi_stemmed=*",
      legIvy: "ivyclad=yes",
      legFruit: "Fruits : species=Malus domestica · Juglans regia · Citrus limon · Citrus sinensis · Citrus × aurantium · Olea europaea · Diospyros kaki. Fleurs : 22 espèces à fleurs voyantes (Aesculus, Cercis siliquastrum, Prunus avium, Jacaranda mimosifolia…), avec la couleur de flower:colour si présent",
      legStump: "natural=tree_stump",
      // TODO check "legTips/legRow": the English text changed and is now: "natural=tree_row with no mapped trees among its nodes: trees drawn along the line, about one every 7 m, with the row's leaf_type and leaf_cycle or estimated from the species, and flowers if species=* is a single species with flowers. They are not OpenStreetMap trees: they are not counted and cannot be opened (from zoom 16)"
      legRow: "natural=tree_row sans arbres cartographiés parmi ses nœuds : arbres dessinés le long de la ligne, un tous les 7 m environ, avec le leaf_type et le leaf_cycle de l'alignement ou estimés d'après l'espèce. Ce ne sont pas des arbres d'OpenStreetMap : ils ne sont pas comptés et on ne peut pas les ouvrir (à partir du zoom 16)",
      legXmas: "xmas:feature=tree (du 8 décembre au 6 janvier, à partir du zoom 16)",
      legMart: "Ne dépend pas des tags : en Bulgarie et en Macédoine du Nord, à partir du zoom 16, environ un arbre sur cinq (le plus souvent Prunus, Malus, Pyrus, Cydonia et Cornus ; jamais de conifères ni de palmiers). Ils apparaissent du 1er au 31 mars, chaque arbre un jour différent, et restent jusqu'au 15 avril",
      legColors: "Couleur du houppier selon l'espèce. Automne : rouge species=Quercus rubra · Liquidambar styraciflua · Nyssa sylvatica · Acer rubrum (octobre et novembre) ; jaune Ginkgo biloba (novembre) · Larix decidua (octobre et novembre) ; brun-orangé Taxodium distichum · Metasequoia glyptostroboides (octobre et novembre). Argenté Elaeagnus angustifolia (d'avril à octobre). Vert mat à taches argentées Populus alba, jaune à taches claires en automne. Bleuté Picea pungens · Eucalyptus cinerea · Eucalyptus pulverulenta (toute l'année). Dans l'hémisphère sud, les mois se décalent de 6. Les couleurs d'automne n'existent qu'avec les saisons actives (entrée « Caducifolié »)",
      legBroad: "leaf_type=broadleaved, ou estimé",
      legPalm: "leaf_type=palm · taxon:family, family ou taxon=Arecaceae · taxon:en=Palm · crown_type=I · genre ou espèce d'un palmier (Phoenix, Washingtonia, Trachycarpus…), même avec un autre leaf_type",
      legNeedle: "leaf_type=needleleaved, ou estimé",
      legNoLeaf: "leaf_type manquant et non estimé" }, legBroad: "Feuillu", legPalm: "Palmier",
    legNeedle: "Conifère", legNoLeaf: "Type de feuillage non précisé",
    legDeciduous: "Caducifolié", legEvergreen: "Persistant", legNoCycle: "Cycle foliaire non précisé",
    rank: "Stats Erreurs", rankWas: (n, d) => `${n}ᵉ place le ${d}`,
    rankByN: "Trier par nombre d'arbres avec erreurs", rankByP: "Trier par pourcentage d'arbres avec erreurs",
    trends: "Évolutions", chart: "Évolution des erreurs", chartTrees: "Évolution des arbres", chartAll: "Toutes les régions",
    chartNote: "Part des arbres avec au moins une erreur, à chaque mise à jour.",
    chartNoteTrees: "Nombre d'arbres (souches comprises), à chaque mise à jour.",
    chartTip: (d, p, e, c) => `${d} : ${p} (${e} arbres avec erreurs sur ${c})`,
    chartTreesTip: (d, c) => `${d} : ${c} arbres`,
    chartToTrees: "Afficher le nombre d'arbres", chartToErrors: "Afficher les erreurs",
    chartJoin: (d, names) => `${d} : ${names.length > 1 ? "entrent" : "entre"} ${names.join(", ")}`,
    comp: "Complétude",
    cp: { basic: "De base", basicSub: "les données essentielles", extra: "Mesures et photos", extraSub: "un supplément",
      inView: "Arbres visibles", optional: "Facultatif", photo: "Photo", taxon: "Espèce ou genre", of: "sur",
      noRegion: "Choisissez une région pour voir combien de ses arbres ont les données principales.",
      noTrees: "Aucun arbre visible.", loading: "Chargement des arbres…",
      partialQa: "À ce zoom la carte n'affiche que les arbres avec erreurs (à partir du zoom 9, aussi les monumentaux) : les barres comptent ceux-là. À partir du zoom 10, tous les arbres sont comptés.",
      partialWorld: "À ce zoom la carte n'affiche qu'une partie des arbres : les barres comptent ceux-là. À partir du zoom 7, tous les arbres sont comptés.",
      rowTitle: "Met en évidence sur la carte les arbres auxquels manque cette donnée",
      hl: n => `En évidence : sans ${n}`, hlMasaf: "En évidence : MASAF absents d'OSM", hlOff: "Retirer la mise en évidence",
      measured: "Les valeurs doivent être relevées sur place ou tirées d'une source, pas estimées.",
      ages: ["<5 ans", "5-10 ans", ">10 ans"],
      ageTip: k => `Les couleurs de la barre indiquent à quand remonte la donnée : la date de ${k === "circumference" ? "check_date:circumference=* (check_date:diameter=* pour un arbre avec le seul diameter)" : `check_date:${k}=*`} si elle existe, sinon celle de la dernière modification de l'arbre sur OSM. Vert il y a moins de 5 ans, jaune entre 5 et 10 ans, orange il y a plus de 10 ans. La dernière modification est celle de l'arbre, pas de la mesure : sans check_date, une mesure ancienne sur un arbre modifié récemment pour un autre tag compte en vert. En touchant la partie orange, ou « >10 ans » sous la barre, ces arbres sont mis en évidence.`,
      oldTitle: "Met en évidence sur la carte les arbres avec cette donnée de plus de 10 ans",
      hlOld: n => `En évidence : ${n} de plus de 10 ans`,
      masafTitle: "Liste MASAF déjà sur OSM", italy: "Italie", regions: "Par région",
      masafRowTitle: "Met en évidence sur la carte les arbres de la liste MASAF pas encore sur OSM",
      // TODO check "cp/masafTip": the English text changed and is now: "Trees of the MASAF list of monumental trees of Italy already on OpenStreetMap: those with an element carrying their code in ref:masaf."
      masafTip: "Arbres de la liste des arbres monumentaux d'Italie du MASAF déjà sur OpenStreetMap : ceux qui ont un élément portant leur code dans ref:masaf, ou un arbre monumental du même genre à moins de 25 m.",
      masafLeft: n => `${n} pas encore sur OSM`,
      masafSoon: "Le décompte « X sur Y » et les régions arriveront avec la prochaine mise à jour de la carte des monumentaux.",
      dio: "Plantes dioïques", sex: "Sexe", hlSex: "En évidence : dioïques sans sex=*",
      tips: {
        sex: (k, g, s) => `${k("sex")} : male ou female. Vaut pour les espèces dioïques, à fleurs mâles et femelles sur des arbres différents : la barre ne compte que les arbres de ces espèces visibles (genres ${g} ; espèces ${s}) et ne s'affiche que s'il y en a au moins un. On le reconnaît aux fleurs et aux fruits, pendant leur saison.`,
        // TODO check "cp/tips/species": the English text changed and is now: k => `${k("species")}: the scientific name, genus and epithet (e.g. Quercus robur). It is recognised from leaves, bark, flowers and fruits, or from a label on site. If only the genus is known, it goes in ${k("genus")}: a tree with only the genus counts too. A name with an error (e.g. species=Quercus sp.) does not count. The colours of the bar: green with the species, yellow with only the genus. Tapping the yellow part, or «genus only» below the bar, highlights those trees.`
        species: k => `${k("species")} : le nom scientifique, genre et épithète (ex. Quercus robur). On le reconnaît aux feuilles, à l'écorce, aux fleurs et aux fruits, ou à une étiquette sur place. Si l'on ne connaît que le genre, il va dans ${k("genus")} : un arbre avec le seul genre compte aussi.`,
        // TODO check "cp/tips/leaf_type": the English text changed and is now: k => `${k("leaf_type")}: broadleaved, needleleaved, palm or leafless. It can be seen by looking at the leaves. A tree without ${k("leaf_type")} counts too if the OSM wiki list gives the value for its species or genus.`
        leaf_type: k => `${k("leaf_type")} : broadleaved (feuillu), needleleaved (conifère), palm (palmier) ou leafless (sans feuilles). Se voit en regardant les feuilles.`,
        // TODO check "cp/tips/leaf_cycle": the English text changed and is now: k => `${k("leaf_cycle")}: deciduous (loses its leaves for part of the year) or evergreen (keeps them all year); there are also semi_deciduous and semi_evergreen. It can be seen on site in the cold or dry season. A tree without ${k("leaf_cycle")} counts too if the OSM wiki list gives a single value for its species or genus.`
        leaf_cycle: k => `${k("leaf_cycle")} : deciduous (perd ses feuilles une partie de l'année) ou evergreen (les garde toute l'année) ; il y a aussi semi_deciduous et semi_evergreen. Se constate sur place en saison froide ou sèche.`,
        height: k => `${k("height")} : en mètres, du sol au point le plus haut du houppier (ex. height=12). Se mesure avec un hypsomètre, un clinomètre ou un télémètre laser.`,
        circumference: k => `${k("circumference")} : circonférence du tronc en mètres, mesurée à 1,30 m du sol avec un mètre ruban (ex. circumference=2.4). Un arbre avec ${k("diameter")} compte aussi.`,
        diameter_crown: k => `${k("diameter_crown")} : diamètre du houppier en mètres (ex. diameter_crown=8). Se mesure au sol, d'un bord à l'autre du houppier en passant par le tronc.`,
        // TODO check "cp/tips/photo": the English text changed and is now: k => `A photo of the tree: ${k("wikimedia_commons")} (File:… or Category:…), ${k("panoramax")}, fotoshi:photo=* (or image:fotoshi=* or fotoshi=*) or ${k("image")}. The photo (P18) of the Wikidata item of ${k("wikidata")} counts too, and an iNaturalist photo of an observation in ref:inaturalist.org=* or linked to the tree on iNaturalist. The colours of the bar tell the licence of the tree's best photo: green an open licence (Commons, Panoramax, Fotoshi, iNaturalist with CC0, CC BY or CC BY-SA), yellow an unknown licence (${k("image")} with the address of another site), orange a non-open licence (iNaturalist with CC BY-NC or similar). The tree card and the gallery show only photos with an open licence. Tapping the yellow or orange part, or its entry below the bar, highlights those trees.`
        photo: k => `Une photo de l'arbre : ${k("wikimedia_commons")} (File:… ou Category:…), ${k("panoramax")}, fotoshi:photo=* (ou image:fotoshi=* ou fotoshi=*) ou ${k("image")}. La photo (P18) de l'élément Wikidata de ${k("wikidata")} compte aussi, et une photo iNaturalist avec licence ouverte (CC0, CC BY ou CC BY-SA) d'une observation dans ref:inaturalist.org=* ou liée à l'arbre dans iNaturalist.` } },
    rec: "Arbres records",
    rc: { names: { height: "Le plus haut", trunk: "Tronc le plus épais", slender: "Le plus élancé", stocky: "Le plus trapu", crown: "Houppier le plus large", oldest: "Le plus vieux", elevation: "Altitude la plus haute", isolated: "Le plus isolé" },
      how: { height: "La plus grande valeur de height=*.",
        trunk: "La plus grande circonférence du tronc : circumference=* ; à défaut, diameter=* (sans unité, en millimètres) multiplié par π. Les valeurs de multi_stemmed=* ne sont pas utilisées.",
        slender: "Le rapport le plus élevé entre la hauteur (height=*) et le diamètre du tronc (diameter=*, ou circumference=* divisée par π). Uniquement les arbres avec les deux mesures et d'au moins 2 m de haut.",
        stocky: "Le rapport le plus faible entre la hauteur (height=*) et le diamètre du tronc (diameter=*, ou circumference=* divisée par π). Uniquement les arbres avec les deux mesures et d'au moins 2 m de haut.",
        crown: "La plus grande valeur de diameter_crown=*.",
        oldest: "La date la plus ancienne de start_date=* ou, à défaut, de planted_date=*. Les dates approximatives comptent avec l'année la plus ancienne qu'elles indiquent (~1500 et before 1500 = 1500, 1850s = 1850, C16 = 1500, 1500..1600 = 1500) et s'affichent telles qu'écrites sur OSM. Les dates d'une même année sont ex æquo : d'abord la plus précise (1850-05-01, puis 1850, puis 1850s).",
        elevation: "L'altitude la plus haute au-dessus du niveau de la mer, d'après le modèle Copernicus GLO-30 : une grille de 30 m qui mesure la surface, houppiers et bâtiments compris (en Suisse swissALTI3D, le terrain avec une grille de 2 m). Calculée lors de la mise à jour de la région, dans certaines régions seulement.",
        isolated: "L'arbre le plus éloigné de tout autre arbre (natural=tree), bois (natural=wood, landuse=forest) ou alignement (natural=tree_row) d'OpenStreetMap, y compris hors de la région. Calculé avec QLever après la mise à jour de la région, sur les données OSM de QLever, qui peuvent avoir quelques jours de retard ; ne suit pas les filtres. Au-delà de 50 km, on écrit « plus de 50 km »." },
      howAll: "Les valeurs avec une unité (cm, ft…) sont converties. Les valeurs signalées par un contrôle comptent quand même, avec ⚠, et passent devant en cas d'ex æquo. Le petit triangle ouvre la liste des dix premiers.",
      warn: "Valeur signalée", ratio: (h, d) => `hauteur ${h} / tronc ⌀ ${d}`,
      none: "Aucun arbre avec cette mesure.", more: n => `et ${n} autres ex æquo`,
      topOpen: "Afficher les dix premiers", topClose: "Fermer la liste des dix premiers",
      topCmp: n => n > 2 ? "Voir les trois premiers comparés" : "Voir les deux premiers comparés",
      missingTop: n => n === 1 ? "La liste des dix premiers d'1 région n'est pas encore complète : elle arrive avec sa prochaine mise à jour."
        : `La liste des dix premiers de ${n} régions n'est pas encore complète : elle arrive avec leur prochaine mise à jour.`,
      evBtn: "Que s'est-il passé cette année-là", evSrc: "Source : Wikipédia",
      loading: "Chargement des arbres…", loadingRec: "Chargement des records…",
      unavailable: "Records pas encore disponibles : ils arrivent avec la prochaine mise à jour des données (action \"Update tree data\").",
      missing: n => `Il manque les records de ${n} régions : ils arrivent avec leur prochaine mise à jour.`,
      zoomIn: "Rapprochez-vous (à partir du zoom 7, quand la carte montre tous les arbres) pour voir les records des arbres à l'écran.",
      noTrees: "Aucun arbre à l'écran.",
      subAll: n => `Toutes les régions chargées sur DendrOSM (${n}).`, subNation: (name, n) => `${name} : les régions chargées sur DendrOSM (${n}).`,
      subRegion: name => `${name} : toute la région, pas seulement les arbres visibles.`,
      subWorld: "Arbres monumentaux visibles (pas ceux de la liste MASAF absents d'OSM).",
      onlyLoaded: "Les records ne concernent que les régions chargées sur le site.",
      updatedRange: (a, b) => `Données mises à jour entre le ${a} et le ${b}`,
      filter: f => `Filtre actif : ${f}`, rowTitle: "Ouvre la fiche de l'arbre et centre la carte",
      isoOver: km => `plus de ${km} km`, isoNothing: "Aucun arbre, bois ou alignement à cette distance",
      isoNear: { tree: "Le plus proche : un arbre", wood: "Le plus proche : un bois", forest: "Le plus proche : une forêt", tree_row: "Le plus proche : un alignement" },
      isoNone: "Pas encore calculé pour cette région.",
      isoNoFilter: "Ce record ne suit pas les filtres : il vaut pour tous les arbres." },
    rankEmpty: "Décomptes pas encore disponibles : lancez l'action \"Update tree data\".",
    loadError: "Erreur de chargement des données", noData: "Aucune donnée : lancez l'action de mise à jour",
    nodeNotInData: n => `nœud ${n} absent des données de la région`,
    nodeNoRegion: n => `nœud ${n} hors des régions disponibles`,
    nodeNoPos: n => `position du nœud ${n} indisponible depuis OpenStreetMap`,
    loadingAll: "chargement de tous les arbres…", loading: name => `Chargement de ${name}…`,
    countIssues: n => `Arbres à problèmes visibles : ${n} (zoomez pour voir les monumentaux)`,
    countMid: n => `À problèmes et monumentaux visibles : ${n} (zoomez pour les voir tous)`,
    countAll: n => `Arbres visibles : ${n}`,
    countWorldLow: n => `Arbres visibles : ${n} (zoomez pour les voir tous)`,
    updated: d => `Données mises à jour au ${d}`,
    oldData: n => `il y a ${n} jours`,
    requestUpdate: "Demander la mise à jour de la région",
    age: n => n < 1 ? "moins d'un an" : n === 1 ? "1 an" : `${n.toLocaleString(LOC)} ans`,
    ageRange: (a, b) => `${a.toLocaleString(LOC)}–${b.toLocaleString(LOC)} ans`,
    worldTitle: { monumental: "Carte des arbres monumentaux" },
    worldLink: { monumental: "Carte mondiale des arbres monumentaux" },
    backToQa: "Retour à l'outil QA", seeInQa: "voir dans l'outil QA",
    implicitMon: s => `Sur OSM il n'est pas signalé comme monumental, mais il l'est selon ${s}`,
    implicitMonTip: s => `denotation=natural_monument manque sur OSM ; sources : ${s}`,
    masafSizeMon: (c, s, n) => `Sur OSM il n'est pas signalé comme monumental, mais sa circonférence (${c}) atteint la circonférence minimale indiquée par le MASAF pour ${n} (${s})`,
    masafSizeMonTip: "Circonférences minimales indicatives du MASAF par espèce (tableau de janvier 2020). Sur OSM manquent denotation=natural_monument et ref:masaf",
    masafRows: { place: "Lieu", type: "Type", criteria: "Critères" }, openOnOsm: "Ouvrir sur OpenStreetMap",
    hint: {
      wdSpecies: n => `Sur Wikidata cet arbre est l'espèce ${n} : on pourrait ajouter species=${n} après une vérification sur place`,
      wdGenusOnly: g => `Sur Wikidata cet arbre n'a que le genre ${g} : l'espèce pourrait y être précisée, en citant une source compatible avec la licence de Wikidata.`,
      speciesFromWd: n => `species:wikidata indique ${n} : on pourrait ajouter species=${n}`,
      speciesWikidata: q => `On pourrait ajouter species:wikidata=${q}`,
      wikipediaNoWikidata: q => `L'article de species:wikipedia correspond à ${q} : on pourrait ajouter species:wikidata=${q}`,
      speciesFromWp: n => `species:wikipedia indique ${n} : on pourrait ajouter species=${n}`,
      speciesFromLa: n => `Le nom latin figure dans species:la mais species manque : on pourrait ajouter species=${n}`,
      speciesIt: v => `Sur OSM presque toutes les valeurs de species:it commencent par une majuscule : species:it=${v}`,
      nameEn: v => `En anglais un nom propre commence par une majuscule : name:en=${v}`,
      nameTaxon: (v, k, n, sci) => `name=${v} est le nom ${sci ? "scientifique" : "commun"} ${k === "genus" ? "d'un genre" : "d'une espèce"} : on pourrait ajouter ${k}=${n}, en laissant name`,
      note: v => `Note pour les contributeurs : ${v}`,
      // TODO check "hint/taxon": the English text changed and is now: (v, k, n, has, b, ep) => `taxon=${v} does not say which rank the name belongs to: ${!k ? "consider using a more precise tag if possible (species, genus, taxon:cultivar…)" : b ? `a genus and an epithet are the form of a species name (not in the wiki list), ${has ? "already in species=*: taxon could be removed" : `it could be written as species=${n} instead of taxon${ep ? ` and of species=${ep} (the epithet only)` : ""}. Check the name (synonyms, hybrid sign ×)`}` : has ? `it is a ${k} in the wiki list, already in ${k}=*: taxon could be removed` : `it is a ${k} in the wiki list, it could be written as ${k}=${n} instead of taxon${ep ? ` and of species=${ep} (the epithet only)` : ""}`}`
      taxon: (v, k, n, has, b) => `taxon=${v} ne dit pas à quel rang appartient le nom : ${!k ? "si possible, utiliser un tag plus précis (species, genus, taxon:cultivar…)"
        : b ? `genre et épithète ont la forme du nom d'une espèce (pas dans la liste du Wiki), ${has ? "déjà dans species=* : taxon pourrait être retiré"
          : `on pourrait écrire species=${n} à la place de taxon. Le nom est à vérifier (synonymes, signe d'hybride ×)`}`
        : has ? `c'est ${k === "species" ? "une espèce" : "un genre"} de la liste du Wiki, déjà dans ${k}=* : taxon pourrait être retiré`
        : `c'est ${k === "species" ? "une espèce" : "un genre"} de la liste du Wiki, on pourrait écrire ${k}=${n} à la place de taxon`}`,
      infra: (sp, what, main, tags, gen, check) => `species=${sp} comprend ${[...what].map(c => ({ s: "la sous-espèce", v: "la variété", c: "la cultivar" })[c])
        .join(", ").replace(/, ([^,]*)$/, " et $1")} : on pourrait écrire ${main}`
        + (tags.length ? ` avec ${tags.join(" et ")}` : "") + (gen ? " à la place de species" : "")
        + (check ? ". Vérifier qu'il s'agit d'une variété et non d'une cultivar, qui va dans taxon:cultivar" : ""),
      hybridSign: (k, v) => `Le signe d'hybride s'écrit × à la place de la lettre x : ${k}=${v}`,
      hybridList: v => `Dans la liste des espèces du Wiki, le nom est écrit avec le signe d'hybride : species=${v}`,
      notInList: (n, wiki, issue) => `species=${n} n'est pas dans la liste des espèces du Wiki. Si le nom est en usage, on pourrait
        ${wiki("l'ajouter à la liste")} ; s'il est un synonyme ou un nom tombé en désuétude d'une espèce de la liste, on peut ${issue("le signaler sur GitHub")}`,
      masafCriteria: v => `D'après la liste MASAF on pourrait ajouter masaf:criteria=${v}`,
      masafFar: (code, km, co) => `Dans la liste MASAF, les coordonnées de ${code}${co ? ` (${co})` : ""} sont à ${km} km de cet arbre`,
      importUndoc: v => `Arbre issu d'un import non documenté (source=${v})`,
      // TODO check "hint/importDoc": the English text changed and is now: v => `Imported tree (${v}):`
      importDoc: v => `Arbre importé (${v}) :`, importDocLink: "documentation de l'import",
      masafSize: (c, s, n) => `La circonférence (${c}) atteint le seuil MASAF pour ${n} (${s}) : ce pourrait être un arbre monumental`,
      commonsImage: f => `image=* pointe vers un fichier de Wikimedia Commons : on pourrait le remplacer par wikimedia_commons=${f}`,
      imagePage: (site, mly) => site === "mapillary.com" ? `image=* contient une photo de Mapillary : pour Mapillary il y a le tag mapillary=*${mly ? `, on pourrait utiliser mapillary=${mly}` : ""}`
        : `image=* est une page web (${site}), pas le fichier d'une image. Une photo peut aussi être chargée sur Wikimedia Commons ou Panoramax et reliée avec wikimedia_commons=* ou panoramax=*`,
      feetInchSpace: (k, v, fix) => `${k}=${v} : le Wiki indique d'écrire pieds et pouces sans espaces (${fix})`,
      leadDot: (k, v, fix) => `${k}=${v} : le nombre commence par un point ; avec un zéro devant (${fix}), c'est plus lisible`,
      oldMeasures: (n, list) => `${n > 1 ? "Mesures inchangées" : "Mesure inchangée"} depuis plus de 10 ans : ${list}. Après un nouveau relevé sur place, même avec les mêmes valeurs, on peut écrire la date du relevé dans check_date=* (tout l'arbre) ou dans check_date:height=*, check_date:circumference=* et similaire (une seule mesure)`,
      lowOld: (h, w) => `Arbre de moins de 2 m (height=${h}), avec la hauteur inchangée depuis plus de 5 ans (${w}). Après un nouveau relevé sur place, on peut mettre à jour height=* ou, si la hauteur est la même, écrire la date du relevé dans check_date:height=* ou check_date=*`,
      crownTrunkSame: (cd, trunk, d) => `Le houppier (diameter_crown=${cd}) est aussi large que le diamètre du tronc (${d}, d'après ${trunk}) : les deux mesures pourraient être vérifiées sur place`,
      crownNarrow: (cd, trunk, d) => `Le houppier (diameter_crown=${cd}) est plus étroit que le diamètre du tronc (${d}, d'après ${trunk}) : les deux mesures pourraient être vérifiées sur place`,
      crownWide: (cd, h, k) => `Le houppier (diameter_crown=${cd}) est large de plus de ${k} fois la hauteur (height=${h}) : les deux mesures pourraient être vérifiées sur place`,
      lastEdit: d => `dernière modification : ${d}`,
      leaf: (n, tags) => `Pour ${n}, on pourrait ajouter ${tags.join(" et ")}`,
      notable: "Cet arbre a un élément Wikidata, il est donc remarquable : il pourrait avoir denotation=natural_monument ou denotation=landmark",
      ginkgoSex: (south, seeds) => `Si ce ginkgo est un sujet femelle, on pourrait ajouter sex=female. ${south ? "D'octobre à mai" : "D'avril à novembre"} est une bonne période pour le vérifier : les femelles portent des ovules appariés au printemps et ${seeds("des graines charnues et malodorantes")} qui tombent en automne, souvent au sol sous le houppier.`,
      ginkgoSeedsAlt: "Graines de Ginkgo biloba",
      sexHint: (period, f, m) => `Si l'on reconnaît le sexe de cet arbre, on pourrait ajouter sex=female ou sex=male.${period ? ` ${period} est une bonne période pour le vérifier.` : ""} ${f} ${m}`,
      sexPeriod: (a, b) => `Entre ${a} et ${b}`,
      // TODO check "hint/monotypic": the English text changed and is now: (g, s, q) => `${g} has a single living species: species=${s}${q ? ` and species:wikidata=${q}` : ""} could be added`
      monotypic: (g, s) => `${g} n'a qu'une seule espèce vivante : on pourrait ajouter species=${s}`,
      highNoSpecies: (m, l) => `Arbre à environ ${m} m d'altitude sans species=*. Dans cette région, au-dessus de 1800 m, les espèces les plus répandues sont : ${l}`,
      sequoiaNote: "Dans ce pays, le nom commun « séquoia » désigne souvent aussi le séquoia géant (Sequoiadendron giganteum) : il vaut mieux vérifier que l'arbre n'en est pas un",
    },
    masafNote: (l, code) => `D'après la ${l("liste des arbres monumentaux d'Italie")} du MASAF (${code}) : pas encore sur OpenStreetMap.`,
    masafSource: "Source : Masaf - Direction générale de l'économie de montagne et des forêts - Difor4 - \"jeu de données AMI - Recensement des arbres monumentaux d'Italie vs. 11_2024\" (CC BY 4.0)",
    tipTrees: (name, n) => `${name} · ${fmtN(n)} arbres`, tipNoData: name => `${name} · données pas encore disponibles`,
    issueOpts: {
      circumference: "Circonférence > 43 m", height: "Hauteur > 116,22 m", crown: "Diamètre du houppier > 60,4 m",
      comma: "Virgule décimale (circumference, height, diameter_crown, diameter)",
      diameter_unit: "diameter sans unité trop petit pour des millimètres",
      unit_format: "Unité de mesure au format non standard (8 metres, 2 M, 150cm, 30 ft)",
      circ_diam_mismatch: "circumference et diameter ne concordent pas",
      trunk_overlap: "Tronc chevauchant celui d'un autre arbre", same_point: "Au même point qu'un autre arbre",
      number_invalid: "Valeur numérique non valide (texte, intervalle, zéro)", genus_mismatch: "Genre différent de l'espèce",
      name_taxon_missing: "Name est une espèce ou un genre, sans species/genus", name_taxon_mismatch: "Name désigne une autre espèce ou un autre genre",
      taxon_mismatch: "Taxon désigne une autre espèce ou un autre genre", name_botanical: "name:botanical (déprécié)",
      link_format: "Lien au format non valide", broken_link: "Lien inaccessible",
      website_wikipedia: "Article de Wikipédia dans website",
      commons_far: "Photo de Commons à plus de 500 m", wikidata_mismatch: "species:wikidata incohérent avec l'espèce",
      wikidata_not_taxon: "species/genus:wikidata n'est pas un taxon", wikidata_is_taxon: "wikidata est un taxon",
      wikidata_redirect: "Élément Wikidata redirigé", wikidata_deleted: "Élément Wikidata supprimé",
      wikidata_far: "Élément wikidata à plus de 1 km", wikidata_photo_far: "Photo de l'élément wikidata à plus de 500 m",
      wikidata_rank: "species/genus:wikidata avec le mauvais rang", wikidata_name_mismatch: "Nom sur Wikidata différent de species/genus",
      wikidata_tree_species: "Espèce différente de celle sur Wikidata",
      leaf_type_mismatch: "leaf_type différent de celui de l'espèce", leaf_cycle_mismatch: "leaf_cycle différent de celui de l'espèce",
      monument_denotation: "Source monumentale sans natural_monument",
      denotation_value: "denotation rare ou non valide", masaf_criteria: "masaf:criteria non valide",
      masaf_removed: "Arbre retiré de la liste MASAF", masaf_unknown: "ref:masaf absent de la liste MASAF",
      masaf_shared: "Code MASAF d'un arbre isolé sur plusieurs arbres", masaf_group_single: "Code MASAF d'un groupe sur un seul arbre",
      register_country: "Tag d'un registre d'un autre pays", start_date_invalid: "Date non valide ou dans le futur (start_date, planted_date, check_date, survey:date, source:date)",
      date_mismatch: "start_date et planted_date différents",
      wikipedia_is_taxon: "wikipedia est un taxon",
      undocumented_tag: "Tag non documenté (tree, type)", key_typo: "Clé mal orthographiée (heigth, Species, year_planted…)", fixme: "Tag fixme",
      circumference_species: "Circonférence > limite de l'espèce",
      height_species: "Hauteur > limite de l'espèce", species_typo: "Species peut-être mal orthographiée",
      species_epithet_case: "Species avec des majuscules erronées", species_common_name: "Species non scientifique (nom commun ?)",
      species_hybrid_end: "Signe d'hybride en fin de species",
      species_unidentified: "Espèce non identifiée (sp., spp.)", species_parentheses: "Parenthèses dans species", species_genus_abbr: "Species avec le genre abrégé", species_author: "Species avec l'auteur du nom",
      underscore: "Tiret bas (_) dans species ou genus", multiple_values: "Plusieurs valeurs (;) dans species ou genus", tag_in_value: "Tag écrit dans la valeur (=)",
      not_latin: "Species ou genus en alphabet non latin",
      species_lang_only: "species:xx sans species", taxon_lang_only: "taxon:xx sans taxon",
      not_a_tree: "Plante qui n'est pas un arbre (Agave, Rosa)",
      too_slender: "Arbre trop élancé (hauteur > 100 × circonférence)",
      too_slender_species: "Arbre trop élancé pour l'espèce", too_stocky: "Arbre trop trapu (circonférence > 3 × hauteur)",
      date_too_recent: "Mesures trop grandes pour la date (start_date, planted_date)",
      small_monument: "Arbre monumental très petit", stump_crown: "Souche avec houppier",
      species: "Species d'un seul mot", genus: "Genus non valide",
      species_lowercase: "Species avec initiale minuscule", genus_lowercase: "Genus avec initiale minuscule",
      genus_common_name: "Genus non scientifique (nom commun)", genus_typo: "Genus peut-être mal orthographié",
      genus_family: "Famille ou ordre dans genus", placeholder_value: "Species ou genus sans nom (-, ., Unknown)",
      stump_taxon: "Souche dans species ou genus (Stump, Souche…)", species_truncated: "Species interrompue à 30 caractères",
      leaf_type: "leaf_type non valide", leaf_cycle: "leaf_cycle non valide" },
    denotation: { natural_monument: "Arbre monumental", landmark: "Point de repère", avenue: "Arbre d'avenue",
      urban: "Arbre urbain", cluster: "Groupe d'arbres", agricultural: "Arbre agricole" },
    leafType: { broadleaved: "Feuillu", needleleaved: "Conifère", leafless: "Sans feuilles", palm: "Palmier" },
    leafCycle: { deciduous: "Caducifolié", semi_deciduous: "Semi-caducifolié", evergreen: "Persistant", semi_evergreen: "Semi-persistant" },
    rows: { species: "Espèce", iv_ssp: "Sous-espèce", iv_var: "Variété", iv_cv: "Cultivar", sp_common: "Nom commun", genus: "Genre", taxon: "Taxon", denotation: "Catégorie", leaf_type: "Type de feuillage",
      lt: "Type de feuillage (estimé)", leaf_cycle: "Cycle foliaire", lc: "Cycle foliaire (estimé)", circumference: "Circonférence", diameter: "Diamètre du tronc",
      height: "Hauteur", diameter_crown: "Diamètre du houppier", start_date: "Plantation", planted_date: "Plantation", multi_stemmed: "Cépée" },
    stems: { yes: "oui", no: "non", n: n => n === 1 ? "1 tronc" : `${n} troncs`, circ: (n, c) => `${n} troncs de circonférence ${c}` },
    sex: { male: "Sujet mâle", female: "Sujet femelle" },
    sexUnknown: "Sexe inconnu", sexUnknownText: "Espèce dioïque : chaque arbre est mâle ou femelle, mais pour celui-ci le sexe n'est pas indiqué (sex=*).",
    sexUnknownLink: "Mâle et femelle dans la fiche de l'espèce",
    sexTraits: {
      "Ginkgo biloba": { female: "Les femelles portent au printemps des ovules appariés au sommet d'un long pédoncule et, en automne, des graines charnues, jaunes et malodorantes qui tombent sous le houppier.",
        male: "Les mâles portent au printemps, avec les nouvelles feuilles, des cônes de pollen pendants et jaunâtres semblables à des chatons, et ne produisent pas de graines." },
      "Taxus baccata": { female: "Les femelles portent des graines isolées enveloppées d'un arille rouge et charnu, mûr de la fin de l'été à l'automne.",
        male: "Les mâles portent à la fin de l'hiver de petits cônes de pollen jaunâtres sous les rameaux, et n'ont pas d'arilles rouges." },
      "Ilex aquifolium": { female: "Les femelles ont des fleurs blanches à quatre pétales avec l'ovaire vert au centre et, de l'automne à l'hiver, des baies rouges.",
        male: "Les mâles ont des fleurs blanches à quatre pétales avec les étamines et sans ovaire, et ne portent pas de baies." },
      "Laurus nobilis": { female: "Les femelles, après la floraison jaune verdâtre du début du printemps, portent des baies ovales qui noircissent en automne.",
        male: "Les mâles ont au début du printemps des fleurs jaune verdâtre riches en étamines, et ne portent pas de baies." },
      "Juniperus communis": { female: "Les femelles portent les galbules (les « baies » de genièvre), vertes la première année et bleuâtres-noirâtres et pruineuses à maturité, la deuxième année.",
        male: "Les mâles portent au printemps de petits cônes de pollen jaunes, et n'ont pas de galbules." },
      "Acer negundo": { female: "Les femelles portent au printemps des fleurs verdâtres en grappes pendantes puis des samares (fruits ailés) qui restent souvent sur la plante jusqu'à l'hiver.",
        male: "Les mâles portent au printemps des touffes de fleurs pendantes aux longues étamines rougeâtres, et ne produisent pas de samares." },
      "Ceratonia siliqua": { female: "Les femelles portent les gousses (les caroubes), vertes puis brun foncé à maturité, de la fin de l'été à l'automne.",
        male: "Les mâles ont en automne des fleurs à étamines à l'odeur désagréable, et ne portent pas de caroubes." },
      Populus: { female: "Les femelles portent des chatons verts qui, à la fin du printemps, libèrent les graines enveloppées d'un duvet blanc cotonneux.",
        male: "Les mâles portent à la fin de l'hiver des chatons aux étamines, souvent rougeâtres, qui tombent après la floraison ; ils ne produisent pas de duvet." },
      Salix: { female: "Les femelles portent des chatons verdâtres qui, à la fin du printemps, libèrent les graines avec un duvet blanc.",
        male: "Les mâles portent à la fin de l'hiver ou au début du printemps des chatons aux étamines jaunes de pollen (les « chatons » du saule)." },
      Phoenix: { female: "Les femelles portent de grandes grappes de dattes, suspendues entre les feuilles.",
        male: "Les mâles portent des inflorescences de fleurs couleur crème riches en pollen, et ne produisent pas de dattes." },
      "Populus nigra": { female: "Les femelles portent au début du printemps des chatons jaune-vert qui, à la fin du printemps, libèrent les graines enveloppées d'un duvet blanc cotonneux.",
        male: "Les mâles portent au début du printemps, avant les feuilles, des chatons pendants à anthères rouge cramoisi, qui tombent après la floraison ; ils ne produisent pas de duvet." },
      Broussonetia: { female: "Les femelles portent au printemps des inflorescences sphériques et velues et, en été, des fruits globuleux rouge orangé.",
        male: "Les mâles portent au printemps des chatons pendants et cylindriques, et ne produisent pas de fruits." },
      Cephalotaxus: { female: "Les femelles portent des graines charnues semblables à des olives, vertes puis brun violacé à maturité, à l'automne de la deuxième année.",
        male: "Les mâles portent au printemps de petits cônes de pollen globuleux, en files sous les rameaux, et ne produisent pas de graines." },
      Cercidiphyllum: { female: "Les femelles ont au début du printemps, avant les feuilles, des fleurs à touffes de styles rouges puis de petites gousses recourbées en groupes, qui restent sur les rameaux jusqu'à l'hiver.",
        male: "Les mâles ont au début du printemps, avant les feuilles, des fleurs à touffes d'étamines rouges, et ne portent pas de gousses." },
      Chamaerops: { female: "Les femelles portent entre les feuilles des grappes de fruits semblables à de petites dattes, jaune orangé puis brunes à maturité, en automne.",
        male: "Les mâles portent au printemps des inflorescences denses de fleurs jaunes riches en pollen, et ne produisent pas de fruits." },
      Gymnocladus: { female: "Les femelles portent de grosses gousses épaisses et brun foncé, qui restent sur les rameaux tout l'hiver.",
        male: "Les mâles portent à la fin du printemps des grappes de fleurs blanc verdâtre plus courtes que celles des femelles, et ne produisent pas de gousses." },
      Hippophae: { female: "Les femelles portent des baies orangées denses le long des rameaux, de la fin de l'été à l'hiver.",
        male: "Les mâles ont au début du printemps, avant les feuilles, de petites fleurs brunâtres en petits groupes à la base des rameaux, et ne portent pas de baies." },
      Maclura: { female: "Les femelles portent en automne de gros fruits sphériques et rugueux, vert jaunâtre, grands comme une orange.",
        male: "Les mâles portent à la fin du printemps de petites grappes de fleurs verdâtres, et ne produisent pas de fruits." },
      Phellodendron: { female: "Les femelles portent des grappes de petites drupes noires, qui restent sur les rameaux même après la chute des feuilles.",
        male: "Les mâles portent au début de l'été des panicules de fleurs jaune-vert aux étamines, et ne produisent pas de fruits." },
      Pistacia: { female: "Les femelles portent des grappes de petites drupes, rouges avant maturité.",
        male: "Les mâles portent au printemps des grappes serrées de fleurs aux anthères rouges, et ne produisent pas de fruits." },
      Podocarpus: { female: "Les femelles portent des graines isolées au sommet d'un réceptacle charnu et renflé, rouge ou violacé à maturité.",
        male: "Les mâles portent des cônes de pollen cylindriques semblables à des chatons, et ne produisent pas de graines." },
      Torreya: { female: "Les femelles portent des graines charnues semblables à des olives ou à de petites prunes, vertes à stries violacées, qui mûrissent la deuxième année.",
        male: "Les mâles portent au printemps de petits cônes de pollen jaunâtres sous les rameaux, et ne produisent pas de graines." },
      Trachycarpus: { female: "Les femelles portent au printemps des inflorescences jaune verdâtre puis des grappes de fruits réniformes, bleuâtres-noirâtres à maturité.",
        male: "Les mâles portent au printemps de grandes inflorescences ramifiées d'un jaune vif, et ne produisent pas de fruits." },
      "Ailanthus altissima": { female: "Les femelles portent en été de grandes grappes de samares (fruits ailés) tordues, jaune-vert ou rougeâtres, qui restent brunes sur la plante jusqu'à l'hiver.",
        male: "Les mâles portent au début de l'été de grandes panicules de fleurs jaune verdâtre à l'odeur désagréable, et ne produisent pas de samares." },
      "Araucaria araucana": { female: "Les femelles portent de grands cônes sphériques, larges de 12–20 cm, dressés sur les rameaux hauts.",
        male: "Les mâles portent à l'extrémité des rameaux des cônes de pollen allongés et cylindriques, longs de 8–12 cm, bruns à maturité." },
      "Diospyros lotus": { female: "Les femelles portent en automne de petits fruits ronds, jaunes puis bleuâtres-noirâtres, qui restent sur les rameaux après la chute des feuilles.",
        male: "Les mâles ont à la fin du printemps de petites fleurs en groupes de deux ou trois, et ne produisent pas de fruits." },
      "Diospyros virginiana": { female: "Les femelles portent en automne des fruits ronds orangés, larges de 2–5 cm, qui restent sur les rameaux après la chute des feuilles.",
        male: "Les mâles ont à la fin du printemps de petites fleurs en groupes de deux ou trois, et ne produisent pas de fruits." },
      "Juniperus oxycedrus": { female: "Les femelles portent des galbules ronds, verts puis brun rougeâtre à maturité, la deuxième année.",
        male: "Les mâles portent entre la fin de l'hiver et le printemps de petits cônes de pollen jaunes, et n'ont pas de galbules." },
      "Juniperus virginiana": { female: "Les femelles portent de petits galbules bleus et pruineux, mûrs à l'automne de la première année.",
        male: "Les mâles portent à la fin de l'hiver de petits cônes de pollen brun jaunâtre au sommet des rameaux, et n'ont pas de galbules." },
      "Phytolacca dioica": { female: "Les femelles portent des grappes pendantes de fleurs verdâtres puis de baies aplaties, jaunes et enfin noirâtres.",
        male: "Les mâles portent des grappes pendantes de fleurs blanches à nombreuses étamines, et ne produisent pas de baies." },
      "Schinus molle": { female: "Les femelles portent des grappes pendantes de petites drupes rose-rouge, semblables à des grains de poivre, qui restent longtemps sur la plante.",
        male: "Les mâles portent des panicules pendantes de petites fleurs blanc jaunâtre, et ne produisent pas de fruits." },
    },
    sexPhotoAlt: { "Ginkgo biloba": { female: "Graines de Ginkgo biloba", male: "Cônes mâles de Ginkgo biloba" }, "Acer negundo": { female: "Fleurs femelles d'Acer negundo", male: "Inflorescences mâles d'Acer negundo" }, "Populus nigra": { female: "Chatons femelles de Populus nigra", male: "Chatons mâles de Populus nigra" }, "Populus alba": { female: "Chatons femelles de Populus alba", male: "Chatons mâles de Populus alba" }, "Taxus baccata": { female: "Graines de Taxus baccata avec l'arille rouge", male: "Cônes mâles de Taxus baccata" } },
    fromDiameter: " (d'après diamètre)",
    measChecked: kv => `Date de la dernière vérification de la mesure : ${kv}`,
    measAge: [kv => `Mesure vérifiée il y a de 5 à 10 ans (${kv})`, kv => `Mesure vérifiée il y a plus de 10 ans (${kv})`],
    cmp: { title: "Tronc comparé", close: "Fermer", pick: "Comparer au tronc typique (touche C)",
      pickScale: "Voir l'arbre à l'échelle (touche C)",
      svg: "Dessin à l'échelle du tronc, décrit ci-dessous",
      same: "Le tronc est aussi large que le tronc typique de l'espèce, à 10 % près.",
      times: k => `Le diamètre du tronc vaut ${k} fois celui du tronc typique de l'espèce.`,
      tree: "cet arbre", typical: "typique", typicalFor: "typique pour", osmMedian: "(médiane OSM)", person: "personne", house: "maison", pisa: "tour de Pise",
      desc: (h, d, c) => `Cet arbre : hauteur ${h}, circonférence ${c}, diamètre du tronc ${d}.`,
      typSpecies: (h, d, sp, r0) => `Tronc typique pour ${sp} haut de ${h} : diamètre ${d} (hauteur/circonférence = ${r0}, médiane des données OSM pour l'espèce).`,
      typAll: (h, d, r0) => `Tronc typique d'un arbre haut de ${h} : diamètre ${d} (hauteur/circonférence = ${r0}, médiane de toutes les données OSM).`,
      thin: "Le tronc de cet arbre fait moins de 1 px à cette échelle : il est dessiné large de 1 px, sous la flèche.",
      thinTyp: "Le tronc typique fait moins de 1 px à cette échelle : il est dessiné large de 1 px.",
      and: " et ", refs: x => `Références : ${x}.`,
      ref: { person: a => `une personne de ${a} de haut`, house: a => `une maison de deux étages haute de ${a}`, pisa: a => `la tour de Pise, haute de ${a}` },
      behind: "derrière le tronc", front: "devant le tronc",
      back: { dino: { name: "sauropode", of: "d'un sauropode", ref0: "Le sauropode", ref: (w, h, pos) => `un sauropode ${pos} (Giraffatitan, long d'environ ${w}, haut d'environ ${h})` },
        b747: { name: "Boeing 747", of: "d'un Boeing 747", ref0: "Le Boeing 747", ref: (w, h, pos) => `un Boeing 747 ${pos} (long de ${w}, haut de ${h})` },
        col: { name: "Colisée", of: "du Colisée", ref0: "Le Colisée", ref: (w, h, pos) => `le Colisée ${pos} (long de ${w}, haut de ${h})` } },
      backIs: (x, of) => `Le diamètre du tronc vaut environ ${x} de la longueur ${of}.`,
      colFrac: { "1/2": "la moitié", "1/3": "un tiers", "1/4": "un quart", "1/5": "un cinquième", "1/10": "un dixième", "2/3": "deux tiers", "3/4": "trois quarts" },
      colPct: n => `${n} %`,
      backSame: of => `Le diamètre du tronc est à peu près égal à la longueur ${of}.`,
      backTimes: (k, of) => `Le diamètre du tronc vaut environ ${k} fois la longueur ${of}.`,
      backFront: x => `${x} est dessiné devant le tronc, qui le recouvrirait sinon.`,
      note: "Dessin schématique : la hauteur comprend le houppier et le rétrécissement du tronc vers le haut n'est qu'indicatif.",
      topTitle: n => n > 2 ? "Les trois plus hauts comparés" : "Les deux plus hauts comparés",
      svgTop: "Dessin à l'échelle des troncs, décrit ci-dessous",
      topDesc: (h, d, c) => `hauteur ${h}, circonférence ${c}, diamètre du tronc ${d}.`,
      topEst: (h, d) => `hauteur ${h}, circonférence non cartographiée, diamètre du tronc estimé ${d}.`,
      topNoTrunk: h => `hauteur ${h}, circonférence non cartographiée.`,
      topWarn: "⚠ : hauteur signalée par un contrôle.",
      topEstNote: "Tronc plus clair au bord en pointillés (⌀ ~) : la circonférence n'est pas cartographiée et le diamètre est estimé d'après la hauteur ou le houppier, comme le tronc estimé sur la carte.",
      topNoTrunkNote: "Ligne en pointillés (⌀ ?) : la circonférence n'est pas cartographiée et il n'y a pas d'estimation du tronc ; seule la hauteur est dessinée.",
      topThin: "Les troncs sous une flèche font moins de 1 px à cette échelle : ils sont dessinés larges de 1 px.",
      plan: { title: "Tronc vu de dessus", pick: "Voir le tronc de dessus, avec le tronc typique de l'espèce", pickScale: "Voir le tronc de dessus, à l'échelle",
        svg: "Dessin à l'échelle du tronc vu de dessus, décrit ci-dessous", svgTrunks: "Dessin à l'échelle des troncs vus de dessus, décrit ci-dessous",
        svgCrowns: "Dessin à l'échelle des houppiers vus de dessus, décrit ci-dessous",
        topTrunks: n => n > 2 ? "Les trois troncs les plus épais comparés" : "Les deux troncs les plus épais comparés",
        topCrowns: n => n > 2 ? "Les trois houppiers les plus larges comparés" : "Les deux houppiers les plus larges comparés",
        desc: (c, d) => `Cet arbre : circonférence ${c}, diamètre du tronc ${d}.`,
        topTrunk: (c, d) => `circonférence ${c}, diamètre du tronc ${d}.`,
        topCrown: (d, lt) => `diamètre du houppier ${d}${lt ? `, ${lt.toLowerCase()}` : ""}.`,
        subj: { trunk: "Le diamètre du tronc", trunk1: "Le diamètre du tronc 1", crown1: "Le diamètre du houppier 1", circle: d => `Le diamètre de ${d}`, largest: "Le diamètre du plus grand tronc" },
        pickStems: "Voir les troncs de dessus, à l'échelle",
        stemsNoteNoC: "La position des troncs n'est pas cartographiée : ils sont dessinés proches.",
        stemsLeg: n => `${n} troncs`,
        descStems: (c, d) => `Cet arbre : circonférence ${c}, diamètre ${d}.`,
        stems: (n, cs, ds) => `${n} troncs : circonférences ${cs}, diamètres ${ds}.`,
        stemsSum: "La somme des circonférences des troncs est égale à la circonférence.",
        stemsMax: "La circonférence est égale à celle du plus grand tronc.",
        stemsSumIs: s => `La somme des circonférences des troncs est de ${s}.`,
        typSame: s => `${s} est égal à celui du tronc typique de l'espèce, à 10 % près.`,
        typTimes: (s, k) => `${s} vaut ${k} fois celui du tronc typique de l'espèce.`,
        stemsNote: "La position des troncs n'est pas cartographiée : ils sont dessinés proches, au centre du cercle.",
        is: (s, x, r) => `${s} vaut environ ${x} ${r.of}.`, same: (s, r) => `${s} est à peu près égal ${r.to}.`, times: (s, k, r) => `${s} vaut environ ${k} fois ${r.the}.`,
        ref: { person: { name: "personne", of: "de la largeur des épaules d'une personne", to: "à la largeur des épaules d'une personne", the: "la largeur des épaules d'une personne", ref: (w, h) => `les épaules d'une personne (${w} × ${h})` },
          car: { name: "voiture", of: "de la longueur d'une voiture", to: "à la longueur d'une voiture", the: "la longueur d'une voiture", ref: (w, h) => `une voiture (${w} × ${h})` },
          bus: { name: "autobus", of: "de la longueur d'un autobus", to: "à la longueur d'un autobus", the: "la longueur d'un autobus", ref: (w, h) => `un autobus urbain (${w} × ${h})` },
          tennis: { name: "court de tennis", of: "de la longueur d'un court de tennis", to: "à la longueur d'un court de tennis", the: "la longueur d'un court de tennis", ref: (w, h) => `un court de tennis (${w} × ${h}, avec les couloirs du double)` },
          pitch: { name: "terrain de football", of: "de la longueur d'un terrain de football", to: "à la longueur d'un terrain de football", the: "la longueur d'un terrain de football", ref: (w, h) => `un terrain de football (${w} × ${h})` },
          col: { name: "Colisée", of: "de la longueur du Colisée", to: "à la longueur du Colisée", the: "la longueur du Colisée", ref: (w, h) => `le Colisée (${w} × ${h} ; arène et gradins schématiques)` } },
        refs: x => `Référence, à la même échelle : ${x}.`,
        warnTrunk: "⚠ : circonférence signalée par un contrôle.", warnCrown: "⚠ : diamètre du houppier signalé par un contrôle.",
        crownNote: "Les houppiers ont la silhouette de la carte, avec la même aire que le cercle de diameter_crown.",
        note: "Dessin à l'échelle vu de dessus : les cercles sont l'un dans l'autre, sur le même centre, pour comparer leur taille.",
        note1: "Dessin à l'échelle vu de dessus." } },
    why: {
      circumference: "43 m est la plus grande circonférence enregistrée, chez les baobabas africains (Adansonia digitata ; source : Guinness World Records). La valeur est en mètres.",
      height: "116,22 m est la hauteur de l'arbre le plus haut mesuré, Hyperion (Sequoia sempervirens, Redwood National Park, Californie ; source : monumentaltrees.com). La valeur est en mètres.",
      crown: "60,4 m est le houppier le plus large d'un arbre vivant à tronc unique (record Guinness : Samanea saman « Chamchuri », Thaïlande, 2018). Les banians, qui ont plusieurs troncs, peuvent le dépasser.",
      circumference_species: p => `Le seuil est le record de l'espèce dans la page wiki OSM « Tree species records » (source : ${p.lim_c_src || "monumentaltrees.com"}). Ne s'applique que si la circonférence est inférieure au record mondial.`,
      height_species: p => `Le seuil est le record de l'espèce dans la page wiki OSM « Tree species records » (source : ${p.lim_h_src || "monumentaltrees.com"}). Ne s'applique que si la hauteur est inférieure au record mondial.`,
      too_slender: "Seuil : hauteur de plus de 100 fois la circonférence. Il est volontairement large, pour éviter les faux positifs.",
      too_slender_species: p => `Le rapport typique de cette espèce est ${Number(p.sp_ratio).toLocaleString(LOC)} (médiane des données OSM, page wiki « Tree species records »). Signalé au-delà de 4 fois cette valeur (et en tout cas au-delà de 40), uniquement pour les arbres d'au moins 10 m : les jeunes arbres fraîchement plantés sont élancés.`,
      too_stocky: "Seuil : circonférence de plus de 3 fois la hauteur. Les arbres réels les plus trapus, comme les oliviers monumentaux, ont un rapport hauteur/circonférence d'environ 0,5.",
      date_too_recent: "Seuils : circonférence au-delà de 4 m plus 0,3 m par année depuis la date, hauteur au-delà de 20 m plus 2,5 m par année. Ces marges laissent passer les transplantations de grands arbres, et les croissances prises en compte sont celles des espèces les plus rapides : les seuils sont volontairement larges, pour éviter les faux positifs. Compte la date la plus ancienne entre start_date et planted_date. Ne s'applique pas aux dates avec ~ ou before, aux palmiers, aux souches et à la circonférence des oliviers, ni aux mesures déjà signalées par une autre erreur.",
      small_monument: "L'arbre a denotation=natural_monument (ou monument=tree) ou une source monumentale (ref:masaf, ref:rami, monumentaltrees.com…), ou est membre d'une relation avec ref:masaf, mais mesure moins de 1,5 m de haut ou a une circonférence inférieure à 20 cm, les mesures d'un petit plant ou d'un chaume de bambou. Les seuils sont volontairement bas, pour éviter les faux positifs.",
      comma: "Dans OSM le séparateur décimal est le point (2.9, pas 2,9).",
      diameter_unit: "Sans unité, diameter est en millimètres (wiki OSM, Key:diameter) : cette valeur correspondrait à un tronc de moins de 1 cm. Si elle est en mètres, il faut écrire l'unité (ex. diameter=0.5 m) ; mieux vaut encore utiliser circumference, en mètres. La valeur n'est pas utilisée pour dessiner le tronc.",
      // TODO check "why/unit_format": the English text changed and is now: "In OSM a unit is written after the number, separated by a space and in lowercase (150 cm), and feet and inches with the ' and \" marks, without spaces: 30', 7'4\" (OSM wiki, Map features/Units; as in Osmose, 30 ft is reported too). Decimal feet (9.5') are written in feet and inches (9'6\"), as in the JOSM rules used by Osmose. For metres the unit can be omitted, except in diameter, where without a unit the value is in millimetres. The value is used to draw the tree anyway."
      unit_format: "Dans OSM une unité de mesure s'écrit après le nombre, séparée par une espace et en minuscules (150 cm), et les pieds et pouces avec les apostrophes ' et \", sans espaces : 30', 7'4\" (wiki OSM, Map features/Units ; comme Osmose, 30 ft est aussi signalé). Pour les mètres l'unité peut être omise, sauf dans diameter, où sans unité la valeur est en millimètres. La valeur est quand même utilisée pour dessiner l'arbre.",
      trunk_overlap: "Le tronc (d'après circumference ou diameter) chevauche celui d'un autre arbre, ou en contient un autre. S'il s'agit du même arbre cartographié deux fois, un seul nœud est à garder ; s'il s'agit des troncs d'un seul arbre, un seul nœud avec multi_stemmed=*.",
      same_point: "Deux nœuds natural=tree avec des coordonnées rigoureusement identiques. S'il s'agit du même arbre cartographié deux fois, un seul nœud est à garder.",
      circ_diam_mismatch: "La circonférence devrait valoir environ π × diamètre : un écart de plus de 20 % est signalé. diameter sans unité est en millimètres, circumference en mètres. Pour dessiner le tronc on utilise circumference.",
      number_invalid: "Une mesure est un seul nombre positif, éventuellement avec l'unité (150 cm). Texte, intervalles, listes et zéro ne sont pas des mesures.",
      species: "Le nom d'une espèce a au moins deux mots (Genre épithète). Si l'on ne connaît que le genre, il va dans genus=*.",
      genus: "Le nom d'un genre est un seul mot (ex. Quercus).",
      species_lowercase: "Un nom scientifique commence par le genre, qui a l'initiale en majuscule.",
      genus_lowercase: "Le nom d'un genre a l'initiale en majuscule.",
      species_typo: "Le nom n'est pas dans la liste des espèces du Wiki OSM, mais n'en diffère que d'une ou deux lettres d'une espèce qui y figure.",
      species_epithet_case: "Dans un nom scientifique seule l'initiale du genre est en majuscule : le reste du genre et l'épithète sont en minuscules (Taxus baccata). Le signe d'hybride est × (Platanus × hispanica), pas un X majuscule.",
      species_common_name: "species=* contient le nom scientifique (Genre épithète, avec l'épithète en minuscules). Le nom commun va dans species:xx (ex. species:fr).",
      species_hybrid_end: "Dans le nom d'un hybride le signe × se met entre le genre et l'épithète (Platanus × hispanica), ou avant le genre pour un hybride entre genres différents (× Chitalpa tashkentensis), pas à la fin du nom.",
      species_unidentified: "« sp. » et « spp. » (aussi « spec. », « n. sp. », « species », « unidentified species » après un genre connu) désignent une espèce non identifiée : dans OSM on n'indique que le genre.",
      species_parentheses: "Aucun nom scientifique ne contient de parenthèses.",
      species_genus_abbr: "Dans species=* le genre s'écrit en toutes lettres (Prunus avium, pas P. avium). Le genre proposé est celui de genus=*, s'il commence par cette lettre, ou bien l'unique genre de la liste du Wiki avec cette initiale et une espèce avec cette épithète.",
      species_author: "species=* ne contient que le nom, sans l'auteur qui a décrit l'espèce (L., Mill., …).",
      species_lang_only: "species:xx accompagne species=*, il ne le remplace pas : le nom scientifique est le même dans toutes les langues.",
      // TODO check "why/taxon_lang_only": the English text changed and is now: "taxon:xx is the name of taxon=* in a language: it goes alongside it, not instead of it. For a species or a genus there are more precise keys: species=* with species:xx, genus=* with genus:xx."
      taxon_lang_only: "taxon:xx est le nom de taxon=* dans une langue : il l'accompagne, il ne le remplace pas.",
      genus_common_name: "genus=* contient le nom scientifique du genre (ex. Salix), le même dans toutes les langues. Le nom commun va dans genus:xx (ex. genus:fr).",
      genus_typo: "Le genre n'est pas dans les listes du Wiki OSM, mais n'en diffère que d'une lettre d'un genre qui y figure (de deux pour les noms d'au moins 9 lettres). Ne sont pas signalés les noms de moins de 4 lettres et les noms avec plus d'un genre également proche.",
      genus_family: "genus=* contient le nom d'un genre. Les noms des familles se terminent en -aceae (Cupressaceae) et vont dans taxon:family=* ; ceux des ordres se terminent en -ales. Compte aussi une famille mal orthographiée ou dans une autre langue (Pinacae, Pinaceae : Pinaceae). Si species désigne déjà le genre, la famille ou l'ordre peut être retiré.",
      placeholder_value: "species=* et genus=* contiennent le nom scientifique. Une valeur sans lettres (-, .), qui signifie « inconnu » (Unknown, Desconocido, Inconnu…) ou qui décrit autre chose (New Tree Pit, Mixed Species) ne désigne ni une espèce ni un genre : si l'on ne la connaît pas, le tag est omis.",
      stump_taxon: "species=* et genus=* contiennent le nom scientifique. Une valeur qui signifie « souche » (Souche, Stump, Ceppo…) ne désigne ni une espèce ni un genre ; la souche d'un arbre coupé se cartographie avec natural=tree_stump.",
      species_truncated: "La valeur a exactement 30 caractères et se termine par les guillemets d'une cultivar ouverts et non refermés, ou par une lettre seule après un mot : la valeur de certains imports est coupée à 30 caractères.",
      stump_crown: "natural=tree_stump est la souche d'un arbre coupé, qui n'a pas de houppier : diameter_crown=* sur une souche est signalé. Pas la hauteur : un arbre coupé en haut reste une souche.",
      not_a_tree: "species=*, species:wikidata=* ou genus=* (ou, à défaut, le nom dans species:xx) désignent une plante qui n'est pas un arbre, comme l'agave américain (Agave americana, species:wikidata=Q161115) ou une autre espèce d'un genre sans arbres (Agave, Arundo, Musa), ou encore un arbuste (Juniperus horizontalis, les genres Rosa, Forsythia, Ribes…). Les plantes qui ne sont pas des arbres se cartographient avec natural=plant, les arbustes avec natural=shrub.",
      underscore: "Dans les noms scientifiques les mots sont séparés par des espaces.",
      multiple_values: "Un nœud natural=tree est un seul arbre, avec un seul genre et une seule espèce.",
      tag_in_value: "Ces tags ne contiennent pas « = » : la valeur a la forme d'un tag (clé=valeur).",
      not_latin: "Les noms scientifiques s'écrivent en alphabet latin.",
      genus_mismatch: "Le premier mot de species=* est le genre, et doit coïncider avec genus=*.",
      name_taxon_missing: "L'espèce ou le genre va dans species=* ou genus=* (le nom scientifique) ; name=* peut rester.",
      name_taxon_mismatch: "name=* est le nom commun ou scientifique d'une espèce ou d'un genre, et species=* ou genus=* désigne autre chose.",
      taxon_mismatch: "taxon=* et species=* (ou genus=*) désignent deux espèces ou deux genres différents : l'un des deux est à corriger.",
      name_botanical: "name:botanical=* est déprécié sur le Wiki d'OSM : le nom scientifique va dans species=* (espèce) ou genus=* (genre).",
      leaf_type: "Valeurs documentées : broadleaved, needleleaved, leafless, palm.",
      leaf_cycle: "Valeurs documentées : deciduous, semi_deciduous, evergreen, semi_evergreen.",
      leaf_type_mismatch: "Comparaison avec la liste des espèces du Wiki OSM ou, si l'espèce n'y est pas, avec la liste des genres. Pour les palmiers (Arecaceae), palm et broadleaved sont valables tous les deux ; palm est admis aussi pour les plantes à l'aspect de palmier (Yucca, Cordyline, Dracaena, Cycas, Musa…), pas pour les autres feuillus. Pour Tamarix, needleleaved et broadleaved sont valables, pour Cycas aussi palm. Avec leaf_type=palm, le genre est pris aussi dans taxon.",
      leaf_cycle_mismatch: "Comparaison avec la liste des espèces du Wiki OSM ou, si l'espèce n'y est pas, avec la liste des genres. Les valeurs semi_ valent comme les pleines.",
      // TODO check "why/link_format": the English text changed and is now: "wikidata needs a QID (Q…), wikimedia_commons a Commons title rather than the address of the page (File:… with the file extension, such as .jpg, or Category:…), written without characters encoded as in an address (%22…), panoramax a UUID, image a single http(s) address or a single Commons file (File:…); a Commons address goes without parameters (?uselang=…)."
      link_format: "wikidata attend un QID (Q…), wikimedia_commons un titre de Commons et pas l'adresse de la page (File:… avec l'extension du fichier, comme .jpg, ou Category:…), panoramax un UUID, image une seule adresse http(s) ou un seul fichier de Commons (File:…).",
      website_wikipedia: "website=* ou url=* avec l'adresse d'un article de Wikipédia : pour les articles il y a le tag wikipedia=*, qui désigne l'article de l'arbre individuel.",
      broken_link: "Sont signalés : pages 404 ou 410, sites qui n'existent plus et fichiers absents de Commons. Ne sont pas signalés 403, 429, erreurs de serveur et dépassements de délai, qui sont souvent des blocages à l'encontre des programmes automatiques.",
      commons_far: "Les coordonnées du fichier de Commons relié (wikimedia_commons ou image) sont à plus de 500 m de l'arbre. On utilise la position du sujet si le fichier l'indique, sinon la position de prise de vue.",
      // TODO check "why/monument_denotation": the English text changed and is now: "ref:masaf, ref:rami, ref:monumentaltrees, ref:CRFOP, ref:gid, ref:usop, heritage:operator=icnf or anf, monumentaltrees.com pages and Wikidata items with a monumentaltrees.com ID (P9704) or instance of monumental tree (Q811534) or that are a tree with a heritage designation (P1435) indicate a monumental tree, which in OSM has denotation=natural_monument. monument=tree without denotation=natural_monument is reported too, alone or with another source. On tree stumps ref:CRFOP and ref:gid are not reported."
      monument_denotation: "ref:masaf, ref:rami, ref:monumentaltrees, ref:CRFOP, ref:gid, ref:usop, heritage:operator=icnf ou anf, les fiches de monumentaltrees.com et les éléments Wikidata avec l'identifiant de monumentaltrees.com (P9704) ou instance de plante monumentale (Q811534) ou avec une protection (P1435) indiquent un arbre monumental, qui dans OSM a denotation=natural_monument. monument=tree sans denotation=natural_monument est aussi signalé, seul ou avec une autre source. Sur les souches, ref:CRFOP et ref:gid ne sont pas signalés.",
      register_country: "Tags des registres nationaux d'arbres monumentaux : ref:masaf, masaf:criteria et ref:rami (Italie), ref:icnf et heritage:operator=icnf (Portugal), heritage:operator=anf (Luxembourg), ref:CRFOP et ref:gid (Pologne), ref:usop (Tchéquie). Signalés sur les arbres des régions d'autres pays.",
      masaf_criteria: "Codes admis : a–g, a1, a2, a2.1, a2.2, a2.3, séparés par des virgules sans espaces.",
      masaf_removed: "Le code ref:masaf correspond à un arbre que la liste des arbres monumentaux d'Italie donne comme retiré. Source : Masaf - Direction générale de l'économie de montagne et des forêts - Difor4 - \"jeu de données AMI - Recensement des arbres monumentaux d'Italie vs. 11_2024\" (CC BY 4.0).",
      masaf_unknown: "Le code ref:masaf n'est pas dans la liste des arbres monumentaux d'Italie, ni parmi les arbres inscrits ni parmi ceux retirés. Le zéro initial du premier numéro ne compte pas (01/G114/CN/01 vaut comme 001/G114/CN/01). Source : Masaf - Direction générale de l'économie de montagne et des forêts - Difor4 - \"jeu de données AMI - Recensement des arbres monumentaux d'Italie vs. 11_2024\" (CC BY 4.0).",
      masaf_shared: "La liste MASAF donne le code comme un arbre isolé, mais dans la région le même ref:masaf figure sur plusieurs arbres (les souches ne comptent pas). La comparaison se fait entre les arbres de la même région.",
      masaf_group_single: "La liste MASAF donne le code comme un groupe, un alignement, une avenue ou un ensemble homogène, mais dans la région le ref:masaf n'est que sur cet arbre, et sur aucune relation. Pour le Wiki (IT:Key:ref:masaf, « Gli insiemi omogenei »), le groupe se cartographie avec une relation type=site avec ref:masaf, natural=tree_group et denotation=natural_monument, qui a pour membres les arbres. Uniquement dans les régions italiennes.",
      start_date_invalid: "Formes du Wiki OSM (Key:start_date) : 1850, 1850-05, 1850-05-01, ~1850, 1850s, early/mid/late 1850s, C19, early/mid/late C19, before 1850, after 1850 et les intervalles 1850..1900. Valables aussi pour planted_date. check_date et survey:date (date du dernier relevé), y compris celle d'une seule mesure (check_date:height, check_date:circumference, check_date:diameter, check_date:diameter_crown), et source:date (date de la source) s'écrivent AAAA-MM-JJ (2024-09-02), ou AAAA-MM et AAAA. Sont aussi signalées les dates qui n'existent pas (2020-02-30) et celles postérieures à la date de mise à jour des données.",
      date_mismatch: "L'arbre a start_date et planted_date de valeurs différentes (espaces en trop exclus). Pour l'âge dans la fiche et pour « Le plus vieux », le site utilise start_date. Non signalé si l'une des deux dates n'est pas valide (« start_date ou planted_date non valide ou dans le futur »).",
      wikipedia_is_taxon: p => `wikipedia=* relie l'article de l'arbre individuel ; l'article ${p.wp_genus ? "du genre se relie avec genus:wikipedia=*" : "de l'espèce se relie avec species:wikipedia=*"}. L'élément Wikidata relié à l'article est un taxon (il a un nom scientifique, P225).`,
      // TODO check "why/denotation_value": the English text changed and is now: "Compared with usage on Taginfo: reported are values used at most 10 times, values with an invalid format, values with spaces around the \";\" that separates multiple values and common values with other text attached. Also reported are values that are the scientific name of a genus or a species (denotation=acer), which belong in genus or species."
      denotation_value: "Comparaison avec les usages sur Taginfo : sont signalées les valeurs utilisées au plus 10 fois, celles au format non valide, celles avec des espaces autour du « ; » qui sépare plusieurs valeurs et les valeurs courantes avec du texte collé.",
      undocumented_tag: "tree=* et type=* ne sont pas documentés pour les arbres dans le Wiki OSM.",
      key_typo: "La clé ne fait pas partie de celles utilisées pour les arbres, mais n'en diffère que par des majuscules, une lettre (deux dans les clés d'au moins 12 lettres) ou deux lettres voisines inversées. Sont aussi signalés les synonymes de planted_date : year_planted, date:planted, date_planted, planted:date et planted (sauf planted=yes et planted=no), et les clés différentes des registres d'arbres monumentaux : ref:mipaaf (ref:masaf), ref:drusop et ref:drusop:tree (ref:usop). Les clés dans OSM sont en minuscules. La valeur n'est pas utilisée pour dessiner l'arbre.",
      fixme: "fixme=* (ou FIXME=*) décrit quelque chose à vérifier ou corriger dans les données de l'arbre (wiki OSM, Key:fixme). Une fois résolu, le tag est à retirer.",
      wikidata_mismatch: "Comparaison avec le QID que la liste des espèces du Wiki OSM associe à species=*.",
      wikidata_not_taxon: "Un taxon sur Wikidata a un nom scientifique (P225) : cet élément n'en a pas.",
      wikidata_redirect: "Sur Wikidata l'élément a été fusionné avec un autre et son QID renvoie vers celui-ci (redirect). Vaut pour wikidata=* et pour toutes les clés *:wikidata (species:wikidata, genus:wikidata, taxon:cultivar:wikidata…). « Corriger avec JOSM » écrit le QID de destination.",
      wikidata_deleted: "L'élément avec ce QID a été supprimé de Wikidata. Vaut pour wikidata=* et pour toutes les clés *:wikidata.",
      wikidata_is_taxon: "wikidata=* relie l'élément de l'arbre individuel ; l'espèce se relie avec species:wikidata=*.",
      wikidata_far: "Les coordonnées de l'élément sur Wikidata (P625) sont à plus de 1 km de l'arbre.",
      wikidata_photo_far: "L'élément sur Wikidata n'a pas de coordonnées, mais son image (P18) a des coordonnées sur Commons, à plus de 500 m de l'arbre. On utilise la position du sujet si le fichier l'indique, sinon la position de prise de vue.",
      wikidata_rank: "species:wikidata désigne une espèce (ou un rang inférieur), genus:wikidata un genre (rang : P105).",
      wikidata_name_mismatch: "Comparaison avec le nom scientifique de l'élément sur Wikidata (P225), genre et épithète seulement.",
      wikidata_tree_species: "Comparaison avec l'espèce de l'arbre sur Wikidata (P10241, individu du taxon) : species, species:wikidata et, sans species, taxon, species:la, species:wikipedia, name." },
    issue: {
      circumference_species: (v, sp) => `circonférence > ${v} (limite pour ${sp})`,
      height_species: (v, sp) => `hauteur > ${v} (limite pour ${sp})`,
      comma: t => `virgule décimale dans ${t}`,
      diameter_unit: v => `diameter=${v} sans unité : en millimètres le tronc ferait moins de 1 cm`,
      unit_format: (k, v, fix) => `${k}=${v} : ` + (fix.length > 1 ? "unité de mesure au format non standard" : `format standard ${fix[0]}`),
      circ_diam_mismatch: (c, d, cd) => `circumference=${c}, mais diameter=${d} correspond à une circonférence de ${cd}`,
      trunk_overlap: (id, d, s, k) => k === "i" ? `le nœud est à l'intérieur du tronc du nœud ${id} (distance ${d}, rayon du tronc ${s})`
        : k === "c" ? `le tronc contient le nœud ${id} (distance ${d}, rayon du tronc ${s})`
        : `le tronc chevauche celui du nœud ${id} (distance ${d}, somme des rayons ${s})`,
      same_point: ids => `au même point ${ids.length > 1 ? "des nœuds" : "du nœud"} ${ids.join(", ")}`,
      number_invalid: t => `valeur non numérique, intervalle ou zéro dans ${t}`,
      link_format: t => `format non valide dans ${t}`,
      monument_denotation: t => `${t} sans denotation=natural_monument`,
      register_country: (t, c) => `${t} : tag d'un registre national (${c}) sur un arbre d'un autre pays`,
      monWd: { Q811534: "plante monumentale", P9704: "fiche sur monumentaltrees.com", her: label => `protégé : ${label}` },
      crown: v => `diamètre du houppier ${v} > 60,4 m (record pour un arbre vivant à tronc unique)`,
      species_typo: (sp, s) => `species=${sp} n'est pas dans la liste des espèces : peut-être ${s} ?`,
      species_unidentified: (sp, g) => `species=${sp} désigne une espèce non identifiée : utiliser genus=${g} sans species`,
      species_epithet_case: (sp, s) => `species=${sp} : seule l'initiale du genre prend une majuscule, species=${s}`,
      species_hybrid_end: (sp, s) => `species=${sp} : le signe d'hybride × se met entre le genre et l'épithète, pas à la fin` + (s ? ` : species=${s}` : ""),
      species_parentheses: sp => `species=${sp} contient des parenthèses, absentes des noms scientifiques`,
      species_genus_abbr: (sp, f) => `species=${sp} a le genre abrégé` + (f ? ` : species=${f}` : ""),
      // TODO check "issue/species_common_name": the English text changed and is now: (sp, s, g, kv, known) => `species=${sp} is not a scientific name (Genus epithet)` + (s && known ? `: it is a common name, use species=${s}` + (kv ? ` and ${kv}` : "") : s ? `: species=${s}?` : g ? `: use genus=${g}` + (kv ? ` and ${kv}` : "") + " without species" : "")
      species_common_name: (sp, s, g, kv, known) => `species=${sp} n'a pas la forme d'un nom scientifique (Genre épithète)`
        + (s && known ? ` : c'est le nom commun de ${s}, utiliser species=${s}` + (kv ? ` et ${kv}` : "") : s ? ` : species=${s} ?`
          : g ? ` : utiliser genus=${g}` + (kv ? ` et ${kv}` : "") + " sans species" : ""),
      species_author: (sp, c) => `species=${sp} contient l'auteur du nom` + (c ? ` : species=${c}` : ""),
      underscore: kv => `${kv} contient un tiret bas (_) à la place de l'espace`,
      multiple_values: kv => `${kv} contient plusieurs valeurs séparées par « ; »`,
      tag_in_value: kv => `${kv} contient « = » : probablement un tag écrit dans la valeur`,
      not_latin: kv => `${kv} n'est pas en alphabet latin, comme les noms scientifiques : le nom dans la langue locale va dans species:xx (ex. species:fr)`,
      species_lang_only: kv => `il y a ${kv} mais species=* manque (le nom scientifique)`,
      // TODO check "issue/taxon_lang_only": the English text changed and is now: kv => `${kv} is present without taxon=*: the common name goes in species:xx or genus:xx, together with species=* or genus=*`
      taxon_lang_only: kv => `il y a ${kv} mais taxon=* manque`,
      // TODO check "issue/taxon_lang_mv": the English text changed and is now: (kv, kind, n, nkv, add) => `${kv} without taxon=*: use ${nkv}` + (add ? ` and ${add}` : "")
      taxon_lang_mv: (kv, kind, n, nkv, add) => `il y a ${kv} mais taxon=* manque : ${kind === "g" ? `c'est le nom du genre ${n}`
        : `c'est le nom de l'espèce ${n}`}, utiliser ${nkv}` + (add ? ` et ${add}` : ""),
      // TODO check "issue/genus_common_name": the English text changed and is now: (g, n, lang, kv, s) => `genus=${g} is a common name${lang ? ` in ${langName(lang)}` : ""}: use genus=${n}` + (kv ? ` and ${kv}` : "") + (s ? `; ${n} has a single species: add species=${s}` : "")
      genus_common_name: (g, n, lang, kv, s) => `genus=${g} est le nom commun${lang ? ` en ${langName(lang)}` : ""} du genre ${n} : utiliser genus=${n}` + (kv ? ` et ${kv}` : "")
        + (s ? ` ; ${n} n'a qu'une seule espèce : ajouter species=${s}` : ""),
      genus_typo: (g, s) => `genus=${g} n'est pas dans les listes des genres : peut-être ${s} ?`,
      genus_family: (g, rank, kv, same, sp) => `genus=${g} est le nom ${rank === "order" ? "d'un ordre" : "d'une famille"}, pas d'un genre`
        + (sp ? ` : species désigne déjà un taxon plus précis, ${rank === "order" ? "l'ordre" : "la famille"} peut être retiré`
          : kv ? ` : utiliser ${kv} sans genus` : same ? " : taxon:family existe déjà, genus peut être retiré" : ""),
      placeholder_value: kv => `${kv} ne désigne ni une espèce ni un genre`,
      stump_taxon: (kv, stump) => stump ? `${kv} signifie « souche », ne désigne ni une espèce ni un genre`
        : `${kv} signifie « souche » : une souche se cartographie avec natural=tree_stump à la place de natural=tree`,
      species_truncated: sp => `species=${sp} s'interrompt après 30 caractères`,
      stump_crown: v => `diameter_crown=${v} sur une souche`,
      // TODO check "issue/not_a_tree": the English text changed and is now: (sp, nat) => nat === "shrub" ? `${sp} is a shrub, not a tree: use natural=shrub instead of natural=tree` : nat === "plant_or_shrub" ? `${sp} is not a tree: use natural=plant or natural=shrub (depending on the species) instead of natural=tree` : `${sp} is not a tree: use natural=plant instead of natural=tree`
      not_a_tree: (sp, nat) => nat === "shrub" ? `${sp} est un arbuste, pas un arbre : utiliser natural=shrub à la place de natural=tree`
        : `${sp} n'est pas un arbre : utiliser natural=plant à la place de natural=tree`,
      // TODO check "issue/species_lang_genus": the English text changed and is now: (k, v, g, add) => `${k}=${v} is the name of ${add ? "a genus" : `the genus ${g}`}: use ${k.replace("species:", "genus:")}=${genName(v)}` + (add ? ` and genus=${g}` : "")
      species_lang_genus: (k, v, g, add) => `${k}=${v} est le nom du genre ${g} : utiliser ${k.replace("species:", "genus:")}=${genName(v)}` + (add ? ` et genus=${g}` : ""),
      species_lang_gx: (k, v, g, g2) => `${k}=${v} est le nom du genre ${g}, mais il y a genus=${g2}`,
      // TODO check "issue/species_lang_gdup": the English text changed and is now: (k, v, g, gk, add) => `${k}=${v} is the name of ${add ? "a genus" : `the genus ${g}`}, already in ${gk}: remove ${k}` + (add ? ` and add genus=${g}` : "")
      species_lang_gdup: (k, v, g, gk, add) => `${k}=${v} est le nom du genre ${g}, qui figure déjà dans ${gk} : retirer ${k}` + (add ? ` et ajouter genus=${g}` : ""),
      species_lang_gkx: (k, v, g, gkv) => `${k}=${v} est le nom du genre ${g}, mais il y a ${gkv}`,
      // TODO check "issue/species_lang_sp": the English text changed and is now: (k, v, s, g2, ssp) => g2 ? `${k}=${v} is the name of the ${ssp ? "subspecies " + ssp : "species " + s}, but genus=${g2} is present` : `${k}=${v} without species=*: add species=${s}` + (ssp ? ` and taxon:subspecies=${ssp}` : "")
      species_lang_sp: (k, v, s, g2, ssp) => `${k}=${v} est le nom de ${ssp ? "la sous-espèce " + ssp : "l'espèce " + s}`
        + (g2 ? `, mais il y a genus=${g2}` : ` : ajouter species=${s}` + (ssp ? ` et taxon:subspecies=${ssp}` : "")),
      species_lang_single: (k, v, g, s) => `${k}=${v} est le nom du genre ${g} ; ${g} n'a qu'une seule espèce : ajouter species=${s}`,
      // TODO check "issue/species_lang_sci": the English text changed and is now: (k, v, s, g2) => g2 ? `${k}=${v} is the scientific name ${s}, but genus=${g2} is present` : `${k}=${v} is a scientific name: add species=${s}`
      species_lang_sci: (k, v, s, g2) => `${k}=${v} est le nom scientifique ${s}` + (g2 ? `, mais il y a genus=${g2}` : ` : ajouter species=${s}`),
      species_lang_gof: (k, v, g) => `${k}=${v} désigne une espèce du genre ${g}, mais sans dire laquelle : ajouter genus=${g}`,
      wikidata_not_taxon: kv => `${kv} n'est pas un taxon sur Wikidata`,
      wikidata_redirect: (kv, to) => `${kv} sur Wikidata renvoie vers ${to}`,
      wikidata_deleted: kv => `${kv} : l'élément a été supprimé de Wikidata`,
      wikidata_is_taxon: q => `wikidata=${q} est un taxon : wikidata désigne l'arbre individuel, l'espèce va dans species:wikidata`,
      wikidata_far: (q, km) => `wikidata=${q} : les coordonnées de l'élément sur Wikidata sont à ${km} km de cet arbre`,
      wikidata_photo_far: (q, f, m, obj) => `wikidata=${q} : l'image de l'élément (${f}) a sa ${obj ? "position du sujet" : "position de prise de vue"} à ${m} m de cet arbre`,
      wikidata_rank: (kq, rank, want, q, g) => `${kq} sur Wikidata a le rang « ${rank} », pas ${want}`
        + (q ? ` : utiliser genus:wikidata=${q}` + (g ? ` et genus=${g}` : "") : ""),
      broken_link: (kv, why) => `${kv} : ${why}`,
      website_wikipedia: (k, v, wp, same) => same ? `${k}=* répète l'article de wikipedia=${wp} : il peut être retiré`
        : wp ? `${k}=* est un article de Wikipédia (${v}) différent de wikipedia=${wp}`
        : `${k}=* est un article de Wikipédia : si l'article est celui de cet arbre, on écrit wikipedia=${v} ; un article sur un lieu ou une liste d'arbres ne va pas dans wikipedia=*`,
      commons_far: (f, m, obj) => `${f} : la ${obj ? "position du sujet" : "position de prise de vue"} indiquée sur Commons est à ${m} m de cet arbre`,
      linkWhy: { "404": "page inexistante (404)", "410": "page supprimée (410)", dns: "le site n'existe plus",
        missing: "fichier inexistant sur Commons" },
      wikidata_name_mismatch: (kq, name, val) => `${kq} sur Wikidata est ${name}, pas ${val}`,
      wikidata_tree_species: (q, name, osm) => `sur Wikidata l'arbre${q ? ` (wikidata=${q})` : ""} est ${name}${osm ? `, les tags de l'arbre indiquent ${osm} : à vérifier sur place` : ""}`,
      rankSpecies: "espèce", rankGenus: "genre",
      ranks: { Q7432: "espèce", Q34740: "genre", Q35409: "famille", Q68947: "sous-espèce", Q767728: "variété", Q279749: "forme",
        Q36602: "ordre", Q3238261: "sous-genre", Q3181348: "section", Q5998839: "sous-section", Q3025161: "série",
        Q227936: "tribu", Q164280: "sous-famille" },
      undocumented_tag: kv => `tag non documenté ${kv} : vérifier s'il peut être remplacé par un autre tag`,
      key_typo: (k, kn, v) => `${k}=${v} : clé non utilisée pour les arbres, peut-être ${kn}=${v} ?`,
      fixme: v => `à vérifier ou corriger : ${v}`,
      too_slender: (h, c, r) => `arbre trop élancé : hauteur ${h}, circonférence ${c} (hauteur/circonférence = ${r}) ; l'une des deux mesures est probablement erronée`,
      too_slender_species: (h, c, r, sp, r0) => `arbre trop élancé pour ${sp} : hauteur ${h}, circonférence ${c} (hauteur/circonférence = ${r}, typique ${r0})`,
      too_stocky: (h, c, r) => `arbre trop trapu : hauteur ${h}, circonférence ${c} (hauteur/circonférence = ${r}) ; l'une des deux mesures est probablement erronée`,
      date_too_recent: (k, v, age, m) => `d'après ${k}=${v} l'arbre a ${age === 0 ? "moins d'un an" : age === 1 ? "1 an" : `${age} ans`}, mais il a ${m}`,
      drC: (v, lim) => `circonférence ${v} (limite à cet âge : ${lim})`, drH: (v, lim) => `hauteur ${v} (limite à cet âge : ${lim})`,
      small_monument: m => `arbre monumental très petit : ${m}`,
      smH: v => `hauteur ${v}`, smC: v => `circonférence ${v}`,
      masaf_criteria: (v, bad) => `masaf:criteria=${v} : ${bad.length > 1 ? "codes non valides" : "code non valide"} ${bad.join(", ")} (admise a–g, a1, a2, a2.1–a2.3, séparées par des virgules sans espaces)`,
      masaf_removed: (code, why) => `L'arbre a été retiré de la liste MASAF ${why}`,
      masaf_unknown: code => `ref:masaf=${code} n'est pas dans la liste MASAF`,
      masaf_shared: (code, ids) => `ref:masaf=${code} est un arbre isolé dans la liste MASAF, mais figure aussi ${ids.length > 1 ? `sur les nœuds ${ids.join(", ")}` : `sur le nœud ${ids[0]}`}`,
      masaf_group_single: (code, kind) => `ref:masaf=${code} a le type « ${kind} » dans la liste MASAF, mais n'est que sur cet arbre`,
      start_date_invalid: (k, v, future) => future ? `${k}=${v} est dans le futur`
        : /^(check_date(:.+)?|survey:date|source:date)$/.test(k) ? `${k}=${v} n'est pas sous la forme AAAA-MM-JJ (ou AAAA-MM, AAAA) ou n'est pas une date qui existe`
        : `${k}=${v} n'est pas sous l'une des formes du Wiki`,
      date_mismatch: (sd, pd) => `start_date=${sd} et planted_date=${pd} sont différents`,
      wikipedia_is_taxon: (v, q, g) => `wikipedia=${v} est l'article d'un taxon (${q}) : wikipedia désigne l'arbre individuel, l'article ${g ? "du genre va dans genus:wikipedia" : "de l'espèce va dans species:wikipedia"}`,
      masafRemovedWhy: { death: "pour cause de mort naturelle", felled: "pour cause d'abattage", requirements: "pour perte des critères",
        downgraded: "après déclassement", other: "" },
      empty: "(vide)",
      den_format: v => `denotation=${v} : format non valide`,
      den_space: v => `denotation : espace avant ou après « ${v} » (plusieurs valeurs se séparent par « ; » sans espaces)`,
      den_glued: (v, pre) => `denotation=${v} : semble être « ${pre} » avec du texte collé`,
      den_rare: (v, n) => n == 0 ? `denotation=${v} ne figure pas sur Taginfo` : n == 1 ? `denotation=${v} utilisé une seule fois dans OSM`
        : `denotation=${v} utilisé seulement ${n} fois dans OSM`,
      wikidata_other: (wd, exp, sp) => `species:wikidata=${wd} correspond à ${exp}, pas à ${sp}`,
      wikidata_expected: (wd, sp, exp) => `species:wikidata=${wd} ne correspond pas à ${sp} (attendu ${exp})`,
      leaf_type_mismatch: (v, f, e) => `leaf_type=${v}, mais pour ${f} la liste wiki indique ${e}`,
      leaf_cycle_mismatch: (v, f, e) => `leaf_cycle=${v}, mais pour ${f} la liste wiki indique ${e}`,
      genus_mismatch: (g, sp, fix) => `genus (${g}) différent du genre de species (${sp})` + (fix ? ` : genus=${fix}` : ""),
      name_taxon_missing: (nm, k, n, tag, v, sci) => `name=${nm} est le nom ${sci ? "scientifique" : "commun"} ${k === "genus" ? "d'un genre" : "d'une espèce"}, mais ${k}=* manque : ${k}=${n}`,
      name_taxon_mismatch: (nm, k, n, tag, v, sci) => sci ? `name=${nm} est le nom scientifique ${k === "genus" ? "d'un genre" : "d'une espèce"}, mais ${tag}=${v}`
        : `name=${nm} est le nom commun de ${n}, mais ${tag}=${v}`,
      taxon_mismatch: (tx, tag, v) => `taxon=${tx}, mais ${tag}=${v}`,
      // TODO check "issue/name_botanical": the English text changed and is now: (v, k, n, has, b, lk, mis) => mis ? `name:botanical=${v}${mis[0] ? ` (${mis[0]})` : ""} is deprecated and points to a different species or genus than ${mis[1]}` : `name:botanical=${v} is deprecated: ${!k ? "use species=* or genus=*" : has ? `${has} is already present, name:botanical can be removed` : b ? `use species=${n} (not in the wiki list: check the name, synonyms, hybrid sign ×)` : lk ? `it is the common name of ${n}: use species=${n} and ${lk}=${v}` : `use ${k}=${n}`}`
      name_botanical: (v, k, n, has, b) => `name:botanical=${v} est déprécié : ${!k ? "utiliser species=* ou genus=*"
        : has ? `il y a déjà ${has}, name:botanical peut être retiré`
        : b ? `utiliser species=${n} (absent de la liste du Wiki : le nom est à vérifier, synonymes, signe d'hybride ×)`
        : `utiliser ${k}=${n}`}`,
      species: "species d'un seul mot", species_as_genus: (sp, g) => `species=${sp} est un genre : utiliser genus=${g} sans species`,
      species_binom: (g, sp, b) => `genus=${g} et species=${sp} donnent ensemble ${b} : utiliser species=${b}`,
      // TODO check "issue/species_common_genus": the English text changed and is now: (sp, g, kv) => `species=${sp} is the common name of a genus: use genus=${g}` + (kv ? ` and ${kv}` : "") + " without species"
      species_common_genus: (sp, g, kv) => `species=${sp} est le nom commun du genre ${g} : utiliser genus=${g}` + (kv ? ` et ${kv}` : "") + " sans species",
      species_lowercase: "species avec initiale minuscule",
      genus_lowercase: "genus avec initiale minuscule", circumference: "circonférence > 43 m", height: "hauteur > 116,22 m",
      genus: "genus en plusieurs mots", leaf_type: "leaf_type non valide", leaf_cycle: "leaf_cycle non valide" },
    genusOf: g => `le genre ${g}`, or: " ou ",
    recMasaf: (l, ref) => `Arbre inscrit dans la ${l("liste des arbres monumentaux d'Italie")} du MASAF (${ref})`,
    recMasafRemoved: (l, ref) => `Arbre autrefois inscrit dans la ${l("liste des arbres monumentaux d'Italie")} du MASAF (${ref})`,
    recMasafGroup: (l, ref, name, rel) => `Fait partie d'un ensemble homogène inscrit dans la ${l("liste des arbres monumentaux d'Italie")} du MASAF (${ref})${name ? `, « ${name} »` : ""} · ${rel("relation sur OpenStreetMap")}`,
    recMasafGroupRemoved: (l, ref, name, rel) => `Fait partie d'un ensemble homogène autrefois inscrit dans la ${l("liste des arbres monumentaux d'Italie")} du MASAF (${ref})${name ? `, « ${name} »` : ""} · ${rel("relation sur OpenStreetMap")}`,
    recRami: (l, ref) => `Arbre inscrit au ${l("registre RAMI")} (${ref})`,
    recIcnf: (l, ref) => `Arbre d'intérêt public, protégé au Portugal par l'${l("ICNF")}${ref ? ` (${ref})` : ""}`,
    recAnf: l => `Arbre protégé au Luxembourg par l'${l("ANF")}`,
    recCrfop: (l, ref) => `Monument naturel (pomnik przyrody) inscrit au ${l("registre CRFOP")} de Pologne${ref ? ` (${ref})` : ""}`,
    recUsop: (l, ref) => `Arbre monumental (památný strom) inscrit au ${l("registre ÚSOP")} de Tchéquie (${ref})`,
    recTrobi: (l, refs) => `Arbre inscrit au ${l("Tree Register of Britain and Ireland")} (${refs})`,
    recChampion: (where, what) => `Champion tree : arbre de record pour son espèce${where ? ` en ${where}` : ""}${what ? ` (${what})` : ""}`,
    recClMonument: (l, n, y) => `Espèce déclarée Monumento Natural au Chili (${l(`décret ${n} de ${y}`)})`,
    recSacred: (l, kind) => kind ? `Arbre sacré : ${l(SACRED_WP[kind], SACRED_NAME[kind])}` : "Arbre sacré",
    recMart: l => `Sur cet arbre la carte a accroché une ${l("martenitsa")}, le fil blanc et rouge qu'en Bulgarie et en Macédoine du Nord on attache aux arbres à l'arrivée du printemps.`,
    martWp: "https://fr.wikipedia.org/wiki/Martenitsa",
    recLean: l => `Les arbres de cette espèce ${l("s'inclinent vers l'équateur")} : la carte dessine le houppier en goutte, décalé de ce côté.`,
    leanWp: "https://fr.wikipedia.org/wiki/Araucaria_columnaris",
    recCriteria: list => `Critères de monumentalité MASAF : ${list}`,
    masafCriteria: { a: "âge et/ou dimensions", a1: "âge", a2: "dimensions", "a2.1": "circonférence", "a2.2": "hauteur",
      "a2.3": "largeur du houppier", b: "forme ou port particuliers", c: "valeur écologique", d: "rareté botanique",
      e: "architecture végétale", f: "valeur paysagère", g: "valeur historique, culturelle ou religieuse" },
    recMt: l => `Recensé sur ${l}`,
    recInat: (l, n) => `${n > 1 ? "Observations" : "Observation"} sur ${l}`,
    stump: "Souche", stumpOf: b => `${b} (souche)`, unknownSpecies: "Espèce inconnue",

    // ---- Added in English on 2026-11-29 by scripts/i18n_missing.py: replace the English text with the translation ----
    "issueOpts/photo_shared": "Même photo qu'un arbre situé à plus de 500 m",
    "issueOpts/ref_shared": "Même wikidata ou ref:inaturalist.org qu'un arbre situé à plus de 500 m",
    "issueOpts/in_building": "À l'intérieur d'un bâtiment, sans covered, indoor ni location",
    "cmp/st/on": "Dessin détaillé",
    "cmp/st/off": "Dessin schématique",
    "cmp/st/note": sp => `Dessin détaillé : modèle de ${sp} généré avec SeedThree et ramené aux mesures cartographiées ; il ne reproduit pas la forme de l'arbre réel.`,
    "cmp/st/noCrown": "Le diamètre du houppier n'est pas cartographié : il s'agit du houppier typique du modèle.",
    "cmp/st/typCrown": (w, rc) => `L'arbre typique a aussi le houppier typique pour son tronc : diamètre ${w} (diamètre du houppier / circonférence = ${rc}, médiane des données OSM pour l'espèce).`,
    "cmp/st/typCrownModel": "L'arbre typique a le houppier typique du modèle.",
    "cmp/st/mixed": "Les arbres des espèces sans modèle, ou avec des mesures que le modèle ne peut pas représenter, restent schématiques.",
    "cmp/st/refsNote": "Le tronc a la circonférence cartographiée à 1,3 m au-dessus du sol et l'écorce de l'espèce ; la hauteur comprend le houppier.",
    // TODO translate
    "cmp/st/cut": "The wood-coloured circle is the mapped circumference, at 1.3 m above the ground; around it, the bark of the model below that height (the flare at the base).",
    // TODO translate
    "cmp/st/cuts": "Trunks cut at 1.3 m above the ground: the wood-coloured circle is the mapped circumference; around it, the bark of the model below that height.",
    "cmp/st/crowns": "Houppiers vus de dessus : le cercle est le diamètre du houppier cartographié.",
    "cmp/st/planNote": "Dessin à l'échelle vu de dessus, côte à côte.",
    // TODO translate
    "why/photo_shared": "The same photo (Commons file in wikimedia_commons or image, address in image, mapillary, panoramax, fotoshi:photo, image:fotoshi or fotoshi) is also on another tree or tree stump of the region, more than 500 m from this one. A photo can show several nearby trees, such as a row: under 500 m it is not reported.",
    // TODO translate
    "why/ref_shared": "The same item of wikidata=* (which indicates the single tree) or the same observation of ref:inaturalist.org is also on another tree or tree stump of the region, more than 500 m from this one. Items that are a taxon already have their own error and are not compared.",
    // TODO translate
    "why/in_building": "The node is inside a building (a way or relation with building=*), at least 1 m from the wall, and the tree has no covered=*, indoor=* or location=*. A tree under a roof has covered=yes, one inside (a greenhouse, an atrium) indoor=yes, one on a roof location=roof. building=no and buildings mapped as nodes do not count. The comparison with buildings is computed separately and can be a few weeks behind: a tree moved since then is not flagged.",
    // TODO translate
    "issue/photo_shared": (tag, nodes, more) => `${tag}: the same photo is also on ${nodes.length + more > 1 ? "nodes" : "node"} ${nodes.join(", ")}${more ? ` and ${more} more` : ""}`,
    // TODO translate
    "issue/ref_shared": (tag, nodes, more) => `${tag} is also on ${nodes.length + more > 1 ? "nodes" : "node"} ${nodes.join(", ")}${more ? ` and ${more} more` : ""}`,
    // TODO translate
    "issue/in_building": (el, bt, m) => `inside building ${el} (building=${bt}), ${m} from the wall`,
    "recInatAll": (n, l) => `${l(`${n} observations`)} sur iNaturalist`,

    // ---- Added in English on 2026-11-29 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "hint/synonymSsp": (n, b, s) => `${n} is a synonym of ${s}: species=${b} + taxon:subspecies=${s}`,

    // ---- Added in English on 2026-11-29 by scripts/i18n_missing.py: replace the English text with the translation ----
    "keysBtn": "Raccourcis clavier (touche ?)",
    "keysTitle": "Raccourcis clavier",
    "keyZ": "Avec une fiche ouverte : centre la carte sur l’arbre ; appuyer à nouveau permet de revenir à la vue précédente.",
    "keyC": "Avec une fiche ouverte : comparaison du tronc, si l'arbre possède l'info",
    "keyB": "OpenStreetMap ou fond en niveaux de gris",
    "keyD": "La fiche aléatoire d'un arbre avec des erreurs",
    "keyJ": "Avec une région ouverte, à partir du zoom 17 : transmet à JOSM les corrections des arbres visibles (jusqu'à 25)",
    "keyE": "Mode expert : encercle les arbres visibles avec un indice et sans erreur ; la touche J fonctionne à partir du zoom 10 avec jusqu’à 100 arbres.",
    "keyEnter": "Sur une ligne de la légende ou des records, sur ♂ / ♀ et sur les photos : l'ouvre ou le met en évidence",
    "keyEsc": "Ferme une fiche ou une fenêtre",
    "keyMove": "Permet de déplacer la carte et de zoomer.",
    "keyNote": "Les touches ne font rien pendant la saisie dans un champ.",
    "issueOpts/lang_name_caps": "Nom dans une langue en majuscules",
    "why/lang_name_caps": "Les noms communs suivent la règle de la majuscule dans la langue, généralement seulement l'initiale.",
    "issue/lang_name_caps": kv => `${kv} est entièrement en majuscules`,

    // ---- Added in English on 2026-11-30 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "inatBox": "iNaturalist observations",
    // TODO translate
    "inat/title": sp => `iNaturalist observations to link: ${sp}`,
    // TODO translate
    "inat/intro": (sp, field, acc) => `Observations of <i>${sp}</i> on iNaturalist without the field “${field}”, with a public location and a known accuracy of up to ${acc} m. An observation no longer appears when the field contains the link of the node.`,
    // TODO translate
    "inat/noRegion": "Choose a region: the observations are shown only in the covered regions. The regions with observations to link have the colour of the most accurate one with a tree of the species nearby (red when none has one; green when the colour has not been worked out yet), those without are grey. The regions with an observation already in ref:inaturalist.org of a tree are blue, with a star.",
    // TODO translate
    "inat/topTitle": "Regions with the most observations to link",
    // TODO translate
    "inat/countsDate": d => `Counts of ${d}: an observation linked after this date is still counted.`,
    // TODO translate
    "inat/requestUpdate": "Request an update",
    // TODO translate
    "inat/legRef": "observation already in ref:inaturalist.org of a tree",
    // TODO translate
    "inat/refTitle": "Already linked from OSM",
    // TODO translate
    "inat/refText": "This tree already has the observation in ref:inaturalist.org: only the field on the observation is missing.",
    // TODO translate
    "inat/refList": "Already in ref:inaturalist.org",
    // TODO translate
    "inat/refShort": id => `node ${id}`,
    // TODO translate
    "inat/clusterHint": "The circles with a number group the observations to link (from the counts), in the colour of the most accurate one with a tree of the species nearby (red when none has one): a click zooms in. The stars stay out of the circles.",
    // TODO translate
    "inat/tip": (name, n) => `${name} · ${n === 1 ? "1 observation" : `${fmtN(n)} observations`} to link`,
    // TODO translate
    "inat/zoomIn": z => `Zoom in (zoom ${z}) to see the observations.`,
    // TODO translate
    "inat/loading": "Loading from iNaturalist…",
    // TODO translate
    "inat/error": "iNaturalist does not respond.",
    // TODO translate
    "inat/tooMany": (n, max) => `There are ${n} observations in view, ${max} are shown: zoom in to see them all.`,
    // TODO translate
    "inat/none": "No observations to link in view.",
    // TODO translate
    "inat/near": "To link",
    "inat/far": "Pas d'arbres à proximité",
    "inat/legTree": sp => `${sp} sur OSM (ou seulement le genre)`,
    // TODO check "inat/legNear": the English text changed and is now: "observation with trees nearby, by accuracy"
    "inat/legNear": "observation avec des arbres à proximité",
    "inat/legFar": "observation sans arbre à proximité",
    "inat/cand": (n, d) => n === 1 ? `1 arbre à ${d} m` : `${n} arbres, le plus proche à ${d} m`,
    "inat/noCandShort": "pas d'arbre à proximité",
    "inat/by": (user, date) => `par ${user}${date ? ", " + date : ""}`,
    "inat/acc": m => `précision ${m} m`,
    "inat/candTitle": (sp, r) => `${sp} sur OSM dans un rayon de ${r} m`,
    "inat/genusOnly": "sans espèce",
    "inat/copy": "Copier le lien du point OSM",
    "inat/copied": "Copié",
    // TODO translate
    "inat/card": "Card",
    // TODO translate
    "inat/howTo": field => `On the observation, the field “${field}” takes the link of the node.`,
    // TODO translate
    "issueOpts/inat_field_number": "iNaturalist observation linked with the node number only",
    // TODO translate
    "why/inat_field_number": "On iNaturalist, the field “OpenStreetMap (OSM)” of an observation contains only the number of this node, not its link (https://www.openstreetmap.org/node/…). The fix is made on the observation, not on OSM.",
    // TODO translate
    "issue/inat_field_number": (obs, id) => `iNaturalist observation ${obs}: the field “OpenStreetMap (OSM)” needs the link https://www.openstreetmap.org/node/${id}, not just ${id}`,

    // ---- Added in English on 2026-11-30 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "preparingAll": "preparing trees…",
    // TODO translate
    "inat/openAt": (osm, id) => `Open this spot in ${osm} or ${id}`,

    // ---- Added in English on 2026-11-30 by scripts/i18n_missing.py: replace the English text with the translation ----
    "keyEInat": "Mode expert : affiche également en noir les observations qui n’apparaissent généralement pas.",
    "inat/allName": "toutes les espèces",
    "hint/inatAg": (ag, k) => k > 1 ? ` (identifications concordantes : jusqu’à ${ag})` : ` (identifications concordantes : ${ag})`,
    "hint/inatMore": n => ` et ${n} de plus`,
    "hint/inatCheck": "À vérifier sur place : la licence des données iNaturalist n’autorise pas leur copie sur OSM.",
    "hint/inatSpecies": (os, k, n, ag) => `Sur iNaturalist ${k > 1 ? `observations ${os} sont` : `observation ${os} est`} identifiée(s) comme <i>${n}</i>${ag}; sur OSM, l'espèce est manquante.`,
    "hint/inatGenus": (os, k, n, ag) => `Sur iNaturalist ${k > 1 ? `observations ${os} sont` : `observation ${os} est`} identifiée(s) uniquement au niveau du genre <i>${n}</i>${ag}; sur OSM, l'espèce et le genre sont manquants.`,
    "hint/inatInfra": (os, k, n, r) => `Sur iNaturalist ${k > 1 ? `observations ${os} sont` : `observation ${os} est`} identifiée(s) comme <i>${n}</i> (${r}); sur OSM taxon:subspecies, taxon:variety et taxon:cultivar sont manquants.`,
    "hint/inatRanks/subspecies": "sous-espèce",
    "hint/inatRanks/variety": "variété",
    "hint/inatRanks/form": "forme",
    "hint/inatRanks/infrahybrid": "hybride de niveau infra-spécifique",
    "hint/inatCultivar": (os, k, cv) => `Sur iNaturalist ${k > 1 ? `observations ${os} give` : `observation ${os} gives`} le cultivar “${cv}” dans un champ de l'observation; sur OSM taxon:cultivar est manquant.`,
    "hint/inatDead": (o, d) => `Sur iNaturalist, l'observation ${o}${d ? ` of ${d}` : ""} a l'annotation « Vivant ou mort : Mort » ; sur OSM, c'est un arbre (natural=tree), pas une souche (natural=tree_stump).`,
    "hint/inatSex": (os, k, v) => `Sur iNaturalist ${k > 1 ? `observations ${os} have` : `observation ${os} has`} l'annotation « Sexe : ${v} » ; sur OSM, le sexe est manquant.`,
    "hint/inatSexes/female": "Femelle",
    "hint/inatSexes/male": "Mâle",
    "issueOpts/inat_species": "Espèces différentes de celle d'une observation iNaturalist",
    "issueOpts/inat_far": "Observation iNaturalist à plus de 500 m de distance",
    "issueOpts/inat_missing": "Observation référencée par ref:inaturalist.org introuvable",
    "issueOpts/inat_other_node": "Observation référencée par ref:inaturalist.org liée à un autre nœud",
    "issueOpts/inat_sex": "sexe différent de l'annotation sur iNaturalist",
    "why/inat_species": "Le taxon d'une observation d'arbre sur iNaturalist (ref:inaturalist.org ou lié au champ « OpenStreetMap (OSM) ») ne correspond pas à l'espèce, ni au genre s'il n'y a que le genre ; dans ce cas, c'est le genre qui est comparé. Seules les plantes des genres répertoriés dans le wiki sont comparées : le champ permet également de lier les insectes, lichens ou plantes grimpantes observés sur l'arbre. Les synonymes des listes sont considérés comme appartenant à la même espèce. Le message indique le nombre d'identifications concordantes sur iNaturalist, y compris celle de l'observateur. Une correction peut être nécessaire sur OSM ou sur iNaturalist.",
    "why/inat_far": "Une observation de l'arbre sur iNaturalist (ref:inaturalist.org ou liée au champ « OpenStreetMap (OSM) ») présente des coordonnées erronées de plus de 500 m par rapport à l'arbre, dépassant ainsi la précision indiquée. Les observations dont la localisation est masquée ne sont pas prises en compte.",
    "why/inat_missing": "iNaturalist ne renvoie pas l'observation correspondant à ce numéro de référence inaturalist.org : elle n'existe pas ou elle n'est pas visible.",
    "why/inat_other_node": "Une observation de ref:inaturalist.org indique dans le champ iNaturalist « OpenStreetMap (OSM) » le lien d'un autre nœud, et non de celui-ci.",
    "why/inat_sex": "sex=* indique un genre et une observation iNaturalist de l'arbre, de la même espèce, comporte l'annotation « Sexe » avec l'autre genre.",
    "issue/inat_species": (os, k, name, ag, osm, tot, on, sp) => { const w = n => n <= 10 ? ["zéro", "une", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix"][n] : String(n);
        const who = k === 1 ? (tot > 1 ? `Une observation parmi ${w(tot)} (${os}) indique` : `Observation ${os} indique`)
          : tot === k ? `${k === 2 ? "Les deux observations" : `Toutes les ${w(k)} observations`} (${os}) indiquent`
          : `${cap(w(k))}${tot ? ` sur ${w(tot)}` : ""} observations (${os}) indiquent`;
        return `${who} ${name}, mais ${sp ? "OSM a" : "le genre sur OSM est"} ${on}`; },
    "issue/inat_far": (obs, m) => `Observation iNaturalist ${obs} : les coordonnées sont à ${m} m de cet arbre`,
    "issue/inatFarMore": n => `${n} autres observations iNaturalist à plus de 500 m de distance`,
    "issue/inat_missing": obs => `ref:inaturalist.org=${obs}: observation non trouvée sur iNaturalist`,
    "issue/inat_other_node": (obs, nodes) => `Observation iNaturalist ${obs} : le champ « OpenStreetMap (OSM) » indique ${nodes.length > 1 ? "nœuds" : "nœud"} ${nodes.join(", ")}`,
    "issue/inat_sex": (obs, v, sex) => `Observation iNaturalist ${obs} : annotation « Sexe : ${v} » ; sur OSM sex=${sex}`,

    // ---- Added in English on 2026-12-01 by scripts/i18n_missing.py: replace the English text with the translation ----
    "notOnOsmGroup": "Arbres non répertoriés sur OSM",
    "fotoshiIssues": "Photographié sur Fotoshi",
    "countFotoshi": n => `Arbres Fotoshi absents d'OSM dans la vue : ${n}`,
    "fsTitle": "Arbre photographié sur Fotoshi",
    "fsNote": "D'après Fotoshi, aucun arbre n'est répertorié sur OpenStreetMap à proximité de ce point. Veuillez vérifier l'emplacement et les arbres environnants avant de l'ajouter.",
    "fsReview": "Examiner et ajouter à OSM",
    "issueOpts/access_value": "Accès rare ou invalide",
    "issueOpts/access_conflict": "accès différent de celui de la zone",
    "rows/access": "Accès",
    "access/yes": "public",
    "access/permissive": "ouvert avec la permission du propriétaire",
    "access/public": "public",
    "access/designated": "ouvert",
    "access/private": "privé",
    "access/no": "interdit",
    "access/customers": "clients seulement",
    "access/permit": "avec un permis",
    "access/destination": "destination uniquement",
    "access/delivery": "livraisons uniquement",
    "access/residents": "résidents seulement",
    "access/members": "réservé aux membres",
    "access/employees": "employés seulement",
    "access/students": "étudiants seulement",
    "access/children": "enfants seulement",
    "access/visitors": "visiteurs seulement",
    "access/guests": "invités seulement",
    "access/military": "militaire",
    "access/restricted": "limité",
    "access/discouraged": "découragé",
    "access/agricultural": "véhicules agricoles uniquement",
    "access/forestry": "véhicules forestiers uniquement",
    "accessArea": el => `selon la zone ${el}`,
    "accessAreaTip": (kv, el) => `${kv} sur la zone ${el}, qui contient l'arbre (l'arbre n'a pas de tag access=*)`,
    "why/access_value": "Comparé à l'usage de access=* sur les nœuds sur Taginfo : sont signalées les valeurs utilisées au maximum 10 fois, les valeurs au format invalide et les valeurs contenant des espaces autour du \";\" qui sépare plusieurs valeurs.",
    "why/access_conflict": "L'arbre a un access=* ouvert à tous (yes, permissive, public, designated) et la zone qui le contient un access=* fermé (private, no), ou l'inverse. Pour la zone, foot=* compte s'il est présent, sinon access=* ; avec plusieurs zones, la plus petite. Les routes, les bâtiments et les parkings ne sont pas pris en compte. La comparaison avec les zones OSM est calculée séparément et peut avoir quelques semaines de retard.",
    "issue/genus_sp": (g, s, has) => `genus=${g} est le nom d'une espèce, pas d'un genre : ${has ? "l'espèce est renseignée, le genre pourrait être supprimé." : `utiliser species=${s} plutôt que genus`}`,
    "issue/acc_format": v => `access=${v} : format invalide`,
    "issue/acc_space": v => `access : espace avant ou après "${v}" (les valeurs multiples sont séparées par ";" sans espace)`,
    "issue/acc_rare": (v, n) => n == 0 ? `access=${v} non trouvé sur Taginfo` : n == 1 ? `access=${v} utilisé une seule fois sur OSM`
        : `access=${v} utilisé seulement ${n} fois sur OSM`,
    "issue/access_conflict": (v, el, kv) => `access=${v}, mais la zone contenant l'arbre (${el}) a ${kv}`,

    // ---- Added in English on 2026-12-02 by scripts/i18n_missing.py: replace the English text with the translation ----
    "hint/inatAccess": (os, k, f) => `Sur iNaturalist ${k > 1 ? `observations ${os} donnent` : `observation ${os} donne`} un lieu privé (${f.map(([a, b]) => `“${a}: ${b}”`).join(", ")}); sur OSM l'accès est manquant, sur l'arbre et sur la zone autour de celui-ci.`,
    "issueOpts/inat_access": "accès incompatible avec la localisation sur iNaturalist",
    "why/inat_access": "L'attribut access=* de l'arbre indique qu'on peut y entrer (yes, public, designated) et une observation de l'arbre par iNaturalist indique un lieu privé dans un champ tel que « Public ou privé ? », ou access=private ou access=no et l'observation indique un lieu public.",
    "issue/inat_access": (obs, f, v, acc) => `Observation iNaturalist ${obs}: attribut “${f}: ${v}”; sur OSM access=${acc}`,

    // ---- Added in English on 2026-12-02 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "hint/genusLang": (kv, g, many, caps) => `No genus=*, but ${kv} ${many ? "are common names" : "is the common name"} of the genus ${g}: genus=${g} could be added${caps ? `, and ${caps} written with a capital initial` : ""}`,

    // ---- Added in English on 2026-12-05 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "keySInat": "Switches from the chosen species to all species, and back",
    // TODO translate
    "backTo": n => `Back to ${n}`,
    // TODO translate
    "inat/legTreeAll": "tree on OSM of the species of the open observation (or only of the genus)",
    // TODO translate
    "inat/legAcc": m => `up to ${m} m`,
    // TODO translate
    "inat/legAccOver": m => `over ${m} m`,
    // TODO translate
    "inat/noAcc": "accuracy not given",
    // TODO translate
    "inat/allOn": "Hidden ones too (E key): the observations that usually do not appear are shown in black.",
    // TODO translate
    "inat/legHid": "observation that usually does not appear",
    // TODO translate
    "inat/hidList": "Usually not shown",
    // TODO translate
    "inat/hidTitle": "Low accuracy",
    // TODO translate
    // TODO check "inat/hidWhy": the English text changed and is now: (why, max) => why === "noAcc" ? "The observation does not give the accuracy of its location." : `The accuracy of the location is over ${max} m.`
    "inat/hidWhy": (why, max) => why === "noAcc" ? "The observation does not give the accuracy of its location."
        : why === "acc" ? `The accuracy of the location is over ${max} m.`
        : "The observer allows only curators, or only themselves, to add fields.",
    // TODO translate
    "inat/hidShort": (why, acc) => why === "noAcc" ? "accuracy not given" : `accuracy ${acc} m`,
    // TODO translate
    "inat/noCandTitle": (sp, r) => `No ${sp} tree (or genus only) on OSM within ${r} m`,
    // TODO translate
    "inat/skip": "Can't be matched?",
    // TODO translate
    "inat/skipTitle": "Observation impossible to match",
    // TODO translate
    "inat/skipIntro": "If the tree of this observation is impossible to identify, mark it on iNaturalist: it will no longer appear among those to match.",
    // TODO translate
    "inat/skipSure": "Use it only if you are sure.",
    // TODO translate
    "inat/skipSureText": "Identifying it must be impossible, not hard: fences, buildings, street lamps or benches in the background may be enough for someone surveying on the ground.",
    // TODO translate
    "inat/skipHow": "How:",
    // TODO translate
    "inat/skipSteps": (obs, field) => `open ${obs} → <i>Observation Fields</i> → search <b>${field}</b> → choose the value:`,
    // TODO translate
    "inat/skipObs": "the observation on iNaturalist",
    // TODO translate
    "inat/skipValues/ambiguous": "there are several trees of the same species nearby and the photo doesn't show which one it is (only a leaf, a fruit, the bark…).",
    // TODO translate
    "inat/skipValues/tree gone": "the tree is no longer there.",
    // TODO translate
    "inat/skipValues/not in place": "what the photo shows is not a tree growing at that spot (fruit or branch photographed elsewhere, potted plant, cut wood): the location may be right, but there is no tree there to link.",
    // TODO translate
    "inat/skipValues/wrong location": "the photo shows a tree growing in the ground, but there is none near the location of the observation that matches it.",
    // TODO translate
    "inat/skipValues/in forest": "the tree is in a forest, where trees are usually not mapped one by one and it would be hard to tell it from the others.",
    // TODO translate
    "hint/heightRange": v => `height=${v} is a range: height=* is a single measurement, a range of heights can be written in height:range=*`,
    // TODO translate
    "gal/pick": n => `All photos (${n})`,
    // TODO translate
    "gal/title": "Photos of the tree",
    // TODO translate
    "gal/close": "Close",
    // TODO translate
    "gal/prev": "Previous photo",
    // TODO translate
    "gal/next": "Next photo",
    // TODO translate
    "gal/all": "All",
    // TODO translate
    "gal/noDate": "No date",
    // TODO translate
    "gal/loading": "Loading photos…",
    // TODO translate
    "gal/seasons/spring": "Spring",
    // TODO translate
    "gal/seasons/summer": "Summer",
    // TODO translate
    "gal/seasons/autumn": "Autumn",
    // TODO translate
    "gal/seasons/winter": "Winter",
    // TODO translate
    "gal/tropics": "In the tropics photos are not split by season.",
    // TODO translate
    "gal/seasonNote": "Meteorological seasons at the tree's latitude (shifted by six months in the southern hemisphere), from the date the photo was taken.",

    // ---- Added in English on 2026-12-06 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/f/all": "all",
    // TODO translate
    "fd/f/post": "posts",
    // TODO translate
    "fd/f/cs": "edits",
    // TODO translate
    "fd/f/tree": "trees with errors",
    // TODO translate
    "fd/f/photo": "photos",
    // TODO translate
    "fd/f/obs": "observations",
    // TODO translate
    "fd/btn/all": "All",
    // TODO translate
    "fd/btn/post": "Posts on Mastodon",
    // TODO translate
    "fd/btn/cs": "Tree edits: with DendrOSM, with MapComplete (trees theme), with StreetComplete and the others",
    // TODO translate
    "fd/btn/tree": "Edited trees with errors",
    // TODO translate
    "fd/btn/photo": "Recently taken tree photos",
    // TODO translate
    "fd/btn/obs": "iNaturalist observations to link",
    // TODO translate
    "fd/kind/cs": "Edits",
    // TODO translate
    "fd/kind/tree": "Trees",
    // TODO translate
    "fd/kind/photo": "Photos",
    // TODO translate
    "fd/dosTitle": "Edits made with DendrOSM",
    // TODO translate
    "fd/errTrees": n => n === 1 ? "1 edited tree with errors" : `${fmtN(n)} edited trees with errors`,
    // TODO translate
    "fd/moreErr": n => n === 1 ? "and 1 more" : `and ${fmtN(n)} more`,
    // TODO translate
    "fd/regionsIn": (n, t) => `trees and photos: ${n} of ${t} regions, the others from their next update`,
    // TODO translate
    "fd/photos": n => n === 1 ? "1 photo taken" : `${fmtN(n)} photos taken`,
    // TODO translate
    "fd/allPhotos": "Show all photos",
    // TODO translate
    "fd/today": "Today",
    // TODO translate
    "fd/yesterday": "Yesterday",
    // TODO translate
    "fd/everywhere": "All regions",
    // TODO translate
    "fd/lastDays": n => `last ${n} days`,
    // TODO translate
    "fd/treesAt": d => `trees: data as of ${d}`,
    // TODO translate
    "fd/loading": "loading…",
    // TODO translate
    "fd/fail": s => `${s} not responding`,
    // TODO translate
    "fd/none": n => `Nothing in the last ${n} days.`,
    // TODO translate
    "fd/more": n => `Show more (${n})`,
    // TODO translate
    "fd/noComment": "(no comment)",
    // TODO translate
    "fd/changesets": n => `${fmtN(n)} ${n === 1 ? "changeset" : "changesets"}`,
    // TODO translate
    "fd/trees": n => n === 1 ? "1 edited tree" : `${fmtN(n)} edited trees`,
    // TODO translate
    "fd/withErr": n => `${fmtN(n)} with errors`,
    // TODO translate
    "fd/toLink": n => n === 1 ? "1 new observation to link" : `${fmtN(n)} new observations to link`,
    // TODO translate
    "fd/obsMax": n => `Only the ${n} most recently uploaded observations.`,
    // TODO translate
    "issueOpts/min_height": "min_height equal to or greater than height",
    // TODO translate
    "why/min_height": "For a tree on a roof or a terrace, min_height is the height of its base above the ground and height that of its top: the tree is height − min_height tall, and min_height is less than height (OSM wiki, Key:min_height). With these values height is used as it is written.",
    // TODO translate
    "issue/min_height": (mh, h) => `min_height=${mh} equal to or greater than height=${h}`,

    "modeSwitch": "Changer de carte",
    "modeName/qa": "Contrôle qualité",
    "modeName/monumental": "Arbres monumentaux",
    "modeName/inat": "Observations iNaturalist",
    "modeName/everydoor": "Plugin Every Door",
    "modeDesc/qa": "Erreurs et conseils sur les arbres OSM",
    "modeDesc/monumental": "Tous les arbres monumentaux du monde",
    "modeDesc/inat": "À relier aux arbres OSM",
    "modeDesc/everydoor": "Pour cartographier les arbres sur le terrain",
    "cmp/liberty": ["Statue", "de la Liberté"],
    "cmp/ref/liberty": a => `la Statue de la Liberté, haute de ${a} avec son piédestal`,

    // ---- Added in English on 2026-12-08 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "cp/lics": ["open licence", "unknown licence", "non-open licence"],
    // TODO translate
    "cp/licTitle": ["", "Highlight on the map the trees with photos of unknown licence only", "Highlight on the map the trees with photos of non-open licence only"],
    // TODO translate
    "cp/hlLic": ["", "Highlighted: photos of unknown licence", "Highlighted: photos of non-open licence"],
    // TODO translate
    "cp/photoOn": host => `Photo on ${host}`,
    // TODO translate
    "cp/hlAccess": "Highlighted: no access=*",
    // TODO translate
    "cp/accs": ["open to all", "limited or other", "closed"],
    // TODO translate
    "cp/accTitle": ["Highlight on the map the trees open to all", "Highlight on the map the trees with limited access or another value", "Highlight on the map the trees closed to the public"],
    // TODO translate
    "cp/hlAcc": ["Highlighted: open to all", "Highlighted: limited access or other", "Highlighted: closed to the public"],
    // TODO translate
    "cp/tips/access": k => `${k("access")}: who can reach the tree, for example yes (everyone), private (only with the owner's permission), customers (customers only). A tree without ${k("access")} inside an area (park, garden, property) that has it counts too: the area's value applies, or its ${k("foot")}, as in the «Access» row of the tree card. The colours of the bar tell the value: green open to all (yes, permissive, public, designated), yellow other values (customers, residents, several values together…), orange closed (private, no). Tapping a part of the bar, or its entry below, highlights those trees.`,
    // TODO translate
    "viewTrees": "View: trees",
    // TODO translate
    "viewPhotos": "View: photos",
    // TODO translate
    "viewCirc": "View: circumference",
    // TODO translate
    "viewHeight": "View: height",
    // TODO translate
    "phCount": n => n === 1 ? "1 photo" : `${fmtN(n)} photos`,
    // TODO translate
    "sizeNone": "No measurements in view",
    // TODO translate
    "sizeTip": (circ, n) => `Circle colour: ${circ ? "circumference" : "height"} of the tree, from the smallest (green) to the largest (red) among the ${n} trees with this measurement in view. Smaller grey circles: trees without the measurement or with a measurement flagged as an error. Light blue border: sacred tree.`,
    // TODO check "inat/skipValues/sapling": the English text changed and is now: "the photo shows a self-sown sapling, not yet a tree, which is usually not mapped (a young tree planted with a stake is mapped instead, and can be linked)." (it was "inat/skipValues/seedling", with "seedling" in place of "sapling")
    "inat/skipValues/sapling": "la photo montre un semis spontané, pas encore un arbre, qui n'est généralement pas cartographié (un jeune arbre planté avec un tuteur peut être cartographié et relié).",
    // TODO translate
    "langSwitch": "Language and units",
    // TODO translate
    "hint/wdNoNode": (qs, k) => `On Wikidata ${k > 1 ? `the items ${qs} have` : `the item ${qs} has`} no “OpenStreetMap node ID” (P11693): the number of this node could be added there.`,
    // TODO translate
    "issueOpts/species_lang_mismatch": "species:xx points to another species or genus",
    // TODO translate
    "issueOpts/wikidata_other_node": "wikidata item linked to another node",
    // TODO translate
    "issueOpts/wikidata_links_node": "Wikidata item giving the node not in wikidata",
    // TODO translate
    "why/species_lang_mismatch": "The name in a language (species:it, species:pl…) is the common name of a species or genus, and species=* points to another species or genus.",
    // TODO translate
    "why/wikidata_other_node": "The item of wikidata=* is a tree, no other node of the region has the same wikidata, and on Wikidata its “OpenStreetMap node ID” (P11693) gives another node, not this one.",
    // TODO translate
    "why/wikidata_links_node": "A Wikidata item that is a tree gives this node in “OpenStreetMap node ID” (P11693), and on OSM wikidata is missing or has another value. No “Fix with JOSM”: Wikidata data is not copied to OSM without checking its legal status.",
    // TODO translate
    "issue/wikidata_other_node": (q, ns) => `wikidata=${q}: on Wikidata the item has ${ns.length > 1 ? "nodes" : "node"} ${ns.join(", ")} as “OpenStreetMap node ID”, not this one`,
    // TODO translate
    "issue/wikidata_links_node": (q, other) => `On Wikidata ${q} has this node as “OpenStreetMap node ID”; on OSM ${other ? "wikidata has another value" : "wikidata is missing"}`,
    // TODO translate
    "issue/species_lang_mismatch": (rows, sp) => `${rows.map(([kv, n]) => `${kv} is the common name of ${n}`).join("; ")}, but species=${sp}`,

    // ---- Added in English on 2026-12-09 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/allPosts": "all posts",
    // TODO translate
    "fd/noPosts": "No posts.",
    // TODO translate
    "fd/olderPosts": "Show older posts",
    // TODO translate
    "legWd": "Wikidata trees",
    // TODO translate
    "cp/taxa": ["species", "genus only", ""],
    // TODO translate
    "cp/taxTitle": ["", "Highlight on the map the trees with only the genus", ""],
    // TODO translate
    "cp/hlGenus": "Highlighted: genus only",
    // TODO translate
    "inat/grToggle": "Groups of observations",
    // TODO translate
    "inat/grIntro": (n, u, r) => `Group: at least ${n} observations by at least ${u} different people, all within ${r} m of the centre. The colour tells what is on OSM in the circle.`,
    // TODO translate
    "inat/grList": "Groups of observations",
    // TODO translate
    "inat/grLabel": (n, u) => `${n} obs. · ${u} people`,
    // TODO translate
    "inat/grText": (n, u, r) => `${n} observations by ${u} people within ${r} m`,
    // TODO translate
    "inat/grIn": (st, sp) => st === "none" ? "No tree on OSM in the circle." : st === "sp" ? `In the circle there is a ${sp} tree on OSM:`
        : st === "nosp" ? "In the circle there is a tree on OSM without the species:" : "In the circle there is a tree of another species on OSM:",
    // TODO translate
    "inat/grLeg/none": "no tree on OSM",
    // TODO translate
    "inat/grLeg/nosp": "tree without species",
    // TODO translate
    "inat/grLeg/sp": "tree of the species",
    // TODO translate
    "inat/grLeg/other": "tree of another species",
    // TODO translate
    "inat/grLegTitle": "group of observations, in the circle:",
    // TODO translate
    "inat/grShort": (st, id) => st === "none" ? "no tree" : st === "sp" ? `tree ${id} of the species` : st === "nosp" ? `tree ${id} without species` : `tree ${id} of another species`,
    // TODO translate
    "wdNote": (l, q) => `Wikidata item ${l(q)}: no tree on OpenStreetMap has wikidata=${q}.`,
    // TODO translate
    "issueOpts/wikidata_masaf": "Wikidata item of the MASAF code not in wikidata",
    // TODO translate
    "why/wikidata_masaf": "On Wikidata an item has the code of ref:masaf as “catalog code” (P528) of the list of monumental trees of Italy, and on OSM wikidata is missing or is not that item. No “Fix with JOSM”: Wikidata data is not copied to OSM without checking its legal status.",
    // TODO translate
    "issue/wikidata_masaf": (code, qs, other) => `On Wikidata ${qs.join(", ")} ${qs.length > 1 ? "have" : "has"} the MASAF code ${code}; on OSM ${other ? "wikidata has another value" : "wikidata is missing"}`,

    // ---- Added in English on 2026-12-10 by scripts/i18n_missing.py: replace the English text with the translation ----
    "care/title": "Respectez les arbres que vous visitez",
    "care/intro": "De nombreux arbres monumentaux sont anciens et plus fragiles qu’ils n’en ont l’air. Quelques gestes simples permettent de les préserver :",
    "care/items": ["Ne grimpez pas sur le tronc et ne vous asseyez pas dans les cavités, même pour prendre une photo",
        "Restez derrière les barrières, si l’arbre en est équipé",
        "Ne marchez pas sur la zone des racines, surtout après la pluie, lorsque le sol se compacte facilement",
        "Ne gravez rien, n’accrochez rien et ne laissez rien dans les cavités du tronc",
        "Ne cueillez pas de branches, de fruits ou d’écorce, même s’ils sont tombés",
        "De nombreux arbres se trouvent sur des terrains privés : vérifiez les conditions d’accès sur la fiche descriptive de l’arbre avant de vous y rendre"],
    "care/ok": "D'accord",
    "care/close": "Fermer",
    "fd/newPosts": "Nouveaux posts",
    "inat/thumb": "Montrer cette photo",
    "inat/morePhotos": n => n === 1 ? "1 photo supplémentaire sur iNaturalist" : `${n} photos supplémentaires sur iNaturalist`,
    "lidar/link": "Mesure sur LiDAR",
    "lidar/label": "Mesure sur le LiDAR HD de l'IGN, dans Scopus",
    "lidar/hTitle": "Hauteur issue du LiDAR HD d'IGN",
    "lidar/hIntro": "Scopus s'ouvre avec un profil de 40 m autour de l'arbre :",
    "lidar/cTitle": "Diamètre de la couronne d'après le LiDAR HD de l'IGN",
    "lidar/cIntro": "Deux profils de 40 m autour de l'arbre, l'un nord-sud et l'autre est-ouest. Pour chacun d'eux :",
    "lidar/steps": ["cliquer «Valider»;", "s'il y a des arbres à proximité, rétrécissez la bande à l'aide des poignées bleues;"],
    "lidar/hStep": "À l'aide de la règle, cliquez sur le sommet, puis sur le sol en dessous : la hauteur correspond au « Dénivelé » (ne tenez pas compte du signe moins).",
    "lidar/cStep": "À l'aide de la règle, cliquez sur les deux bords de la couronne et relevez la distance horizontale.",
    "lidar/cMean": "Le diamètre correspond à la moyenne des deux mesures.",
    "lidar/date": "La date du vol figure dans « Point sélectionné » → Acquisition.",
    "lidar/tags": tags => `Tags: ${tags}.`,
    "lidar/flight": "date du vol",
    "lidar/open": "Ouvrir Scopus →",
    "lidar/openTwo": (ns, ew) => `Ouvrir Scopus: ${ns} · ${ew}`,
    "lidar/ns": "nord-sud →",
    "lidar/ew": "est-ouest →",

    // ---- Added in English on 2026-12-11 by scripts/i18n_missing.py: replace the English text with the translation ----
    "hint/wdPhotoWhat/img": "image (P18)",
    "hint/wdPhotoWhat/win": "vue hivernale (P5252)",
    "hint/wdPhotoWhat/sph": "image panoramique (P4640)",
    "hint/wdNoPhoto": (q, what, rest) => `Sur Wikidata, l'élément ${q} n'a pas de ${what} : ${rest}`,
    "hint/wdPhotoFile": f => `la photo Commons ${f} pourrait y être ajoutée.`,
    "hint/wdPhotoCat": (c, n) => n > 1 ? `l'une des ${n} photos de la catégorie ${c} de Commons pourrait y être ajoutée.` : `la photo de la catégorie ${c} de Commons pourrait y être ajoutée.`,
    "hint/wdPhotoUpload": (f, src) => `la photo ${src} ${f} a une licence acceptée par Commons : elle pourrait être téléchargée sur Commons puis ajoutée à l'élément.`,
    "hint/wdPhotoTaken": d => ` (prise le ${d})`,
    // TODO check "gal/hd": the English text changed and is now: size => `Load the photo in high definition${size ? ` (${size})` : ""}`
    "gal/hd": size => `Charger la photo à 360° en haute définition${size ? ` (${size})` : ""}`,
    "gal/hdOn": "Photo haute définition",

    // ---- Added in English on 2026-12-11 by scripts/i18n_missing.py: replace the English text with the translation ----
    "issueOpts/wikidata_ended": "élément Wikidata avec une date de fin",
    "why/wikidata_ended": "L'élément wikidata=* est un arbre et il a une date de dissolution (P576), fin (P582) ou mort (P570), même si “valeur inconnue”. Ne convient pas aux souches (natural=tree_stump).",
    "issue/wikidata_ended": (q, y) => `wikidata=${q}: sur Wikidata, l'élément a une date de fin (${y || "inconnue"})`,

    // ---- Added in English on 2026-12-12 by scripts/i18n_missing.py: replace the English text with the translation ----
    "issueOpts/near_point": "À moins de 30 cm d'un autre arbre",
    "why/near_point": "Deux nœuds natural=tree à moins de 30 cm de distance, mais pas au même point. Les paires déjà signalées pour des troncs qui se chevauchent ne sont pas rapportées, ni les paires dont les deux troncs sont mesurés (circonférence ou diamètre) avec différentes valeurs. S'il s'agit du même arbre cartographié deux fois, ne conservez qu'un seul nœud ; s'il s'agit des troncs d'un seul arbre, conservez-en un seul, un nœud avec multi_stemmed=*.",
    "issue/near_point": (id, d) => `${d} du nœud ${id}`,

    // ---- Added in English on 2026-12-12 by scripts/i18n_missing.py: replace the English text with the translation ----
    "panelFold": "Réduire le panneau",
    "panelUnfold": "Développer le panneau",

    // ---- Added in English on 2026-12-14 by scripts/i18n_missing.py: replace the English text with the translation ----
    "legGShape": "Forme du houppier",
    "legGColor": "Couleur du houppier",
    "legGEdge": "Contour",
    "legGTrunk": "Tronc",
    "legGOther": "Autre",

    // ---- Added in English on 2026-12-15 by scripts/i18n_missing.py: replace the English text with the translation ----
    "sources": "Sources",
    "sourceAll": "général",

    // ---- Added in English on 2026-12-15 by scripts/i18n_missing.py: replace the English text with the translation ----
    "copyTags": "Copier les tags",
    "copiedTags": "Tags copiés",
    "copyTagsRemove": k => `Retirer à la main : ${k}`,
    "cp/seasons": ["hiver", "printemps", "été", "automne"],
    "cp/season": s => `Photos ${s === "printemps" ? "au" : "en"} ${s}`,
    "cp/seasonParts": ["ces 5 dernières années", "plus anciennes", ""],
    "cp/seasonTitle": ["", "Met en évidence sur la carte les arbres dont les photos de cette saison ont toutes plus de 5 ans", ""],
    "cp/hlSeason": s => `En évidence : pas de photos ${s === "printemps" ? "au" : "en"} ${s}`,
    "cp/hlSeasonOld": s => `En évidence : photos ${s === "printemps" ? "au" : "en"} ${s} de plus de 5 ans`,
    // TODO check "cp/tips/season": the English text changed and is now: () => `Trees with at least one photo taken in the current season, of any year: the same photos as the «Photo» row (Commons category files included), but only those with the day they were taken (the date taken of Commons files, not the upload date; the observation day for iNaturalist). Seasons are the meteorological ones (winter from December to February…), shifted by six months south of the equator; the name in the row is the one of the hemisphere of the map centre. Trees between the tropics do not count, as seasons are not told apart that way there. The colours of the bar: green a photo from the last 5 years, yellow only older photos. Tapping the yellow part, or «older» below the bar, highlights those trees. ${WORLD ? "Dates are updated with the monumental trees map." : "Dates are updated with the region; Commons categories count once they have been read again. This row appears only in Expert mode."}`
    "cp/tips/season": () => `Arbres ayant au moins une photo prise durant la saison actuelle, quelle que soit l'année : il s'agit des mêmes photos que celles de la ligne « Photo » (fichiers de la catégorie Commons inclus), mais uniquement celles dont la date de prise de vue est indiquée (date de prise de vue pour les fichiers Commons, et non date de chargement ; jour d'observation pour iNaturalist). Les saisons correspondent aux saisons météorologiques (hiver de décembre à février…), décalées de six mois au sud de l'équateur ; le nom dans la ligne est celui de l'hémisphère du centre de la carte. Les arbres situés entre les tropiques ne sont pas comptabilisés, car les saisons n'y sont pas différenciées de cette manière. Les couleurs de la barre sont les suivantes : vert pour les photos des 5 dernières années, jaune si toutes les photos sont plus anciennes. Appuyer sur la partie jaune, ou sur « plus anciennes » sous la barre, met ces arbres en évidence. Les dates sont mises à jour avec la carte des arbres monumentaux.`,
    // TODO check "hint/panoAnnot": the English text changed and is now: (links, n, id, spring) => `On Panoramax ${n > 1 ? `${n} photos have` : "a photo has"} a box linked to this tree (${links}), but the node has no panoramax=*: panoramax=${id} could be added${spring ? ", taken in spring" : ""}`
    "hint/panoAnnot": (links, n, id) => `Sur Panoramax ${n > 1 ? `${n} photos ont` : "une photo a"} un cadre lié à cet arbre (${links}), mais le nœud n'a pas de panoramax=* : panoramax=${id} pourrait être ajouté`,

    // ---- Added in English on 2026-12-17 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "expertOn": "Expert mode on",
    // TODO translate
    "expertOff": "Expert mode off",
    // TODO translate
    "cp/privOff": "Exclude trees with private access (access=private or no, of the tree or of the area containing it)",
    // TODO translate
    "cp/privOn": "Include trees with private access",
    // TODO translate
    "cp/privCount": (n, s) => n === 1 ? "1 tree with private access excluded" : `${s} trees with private access excluded`,
    // TODO translate
    "cp/privNone": "No trees with private access in view",
    // TODO translate
    "issue/den_genus": (v, g) => `denotation=${v}: name of a genus (genus=${g})`,
    // TODO translate
    "issue/den_species": (v, s) => `denotation=${v}: name of a species (species=${s})`,

    // ---- Added in English on 2026-12-17 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "updatedRegion": (d, region, world) => `Data updated on ${d} (${region}; rest of the world on ${world})`,

    // ---- Added in English on 2026-12-17 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "requestMapUpdate": "Request an update of the map",

    // ---- Added in English on 2026-12-17 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/fsPhoto": "Tree not on OSM, photographed on Fotoshi",

    // ---- Added in English on 2026-12-17 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/mcTitle": "Edits made with MapComplete (trees theme)",

    // ---- Added in English on 2026-12-21 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/otherTitle": "Other tree edits",
    // TODO translate
    "fd/csTitle": "Edits with DendrOSM as source or hashtag",
    // TODO translate
    "fd/photoWorld": "Photos of monumental trees, by date taken",
    // TODO translate
    "fd/soFar": "so far",
    // TODO translate
    "fd/treesPh": n => n === 1 ? "1 tree photographed" : `${fmtN(n)} trees photographed`,
    // TODO translate
    "fd/nPosts": n => n === 1 ? "1 post" : `${fmtN(n)} posts`,
    // TODO translate
    "fd/photosUntil": d => `photos up to ${d}`,
    // TODO translate
    "fd/olderMonths": "Show earlier months",
    // TODO translate
    "fd/noPhotos": "No photos with a date taken.",
    // TODO translate
    "fd/photosFail": "photos not available",
    // TODO translate
    "fd/onlyTaxon": s => `${s} only`,
    // TODO translate
    "chartDashTitle": "Open the Dashboard: the whole history and more charts",
    // TODO translate
    "inatChart": "Linked observations",
    // TODO translate
    "inatChartTrees": "Linked trees",
    // TODO translate
    "inatChartObjs": "Linked OSM objects",
    // TODO translate
    "inatChartWorld": "Worldwide",
    // TODO translate
    "inatChartNote": "iNaturalist observations (all species) linked to trees with the «OpenStreetMap (OSM)» field, at each update.",
    // TODO translate
    "inatChartNoteTrees": "Trees with at least one iNaturalist observation linked with the «OpenStreetMap (OSM)» field, at each update.",
    // TODO translate
    "inatChartNoteWorld": "All iNaturalist observations with the «OpenStreetMap (OSM)» field, also outside the regions and not on trees.",
    // TODO translate
    "inatChartNoteWorldObjs": "OSM objects with at least one iNaturalist observation linked with the «OpenStreetMap (OSM)» field, also outside the regions and not trees.",
    // TODO translate
    "inatChartFew": "This area has fewer than two dates so far: the worldwide total is shown.",
    // TODO translate
    "inatChartSeed": "Dates up to 17/12/2026: ",
    // TODO translate
    "inatChartSeedBy": "sylvain-m's log",
    // TODO translate
    "inatChartTip": (d, n) => `${d}: ${n} observations`,
    // TODO translate
    "inatChartTreesTip": (d, n) => `${d}: ${n} trees`,
    // TODO translate
    "inatChartObjsTip": (d, n) => `${d}: ${n} OSM objects`,
    // TODO translate
    "inatChartToTrees": "Show the linked trees",
    // TODO translate
    "inatChartToObs": "Show the observations",
    // TODO translate
    "hint/taxonSpecies": (kv, keys, n, has, b) => `${kv}: the species is written in species=*, ${has ? `the name is already in species=${n}: ${keys.join(" and ")} could be removed`
        : `species=${n} could be written instead of ${keys.join(" and ")}${b ? ". A genus and an epithet are the form of a species name (not in the wiki list): check the name (synonyms, hybrid sign ×)" : ""}`}`,
    // TODO translate
    "hint/synonymVar": (n, b, s) => `${n} is a synonym of ${s}: species=${b} + taxon:variety=${s}`,

    // ---- Added in English on 2026-12-23 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "editVespucci": "Open in Vespucci",
    // TODO translate
    "vespucciPaste": "Copies the tags: in Vespucci use “Paste from clipboard”",
    // TODO translate
    "openWith": "Open with…",
    // TODO translate
    "fd/scTitle": "Edits made with StreetComplete (leaf type, genus or species)",
    // TODO translate
    "fd/byUsers": n => n === 1 ? "by 1 user" : `by ${fmtN(n)} users`,

    // ---- Added in English on 2026-12-23 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "sourceValues/tape_measure": "tape measure",

    // ---- Added in English on 2026-12-26 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "legTips/legSeasonsLeaves": "leaf_cycle=deciduous or semi_deciduous, or estimated. In this region deciduous trees keep their leaves all year, with no autumn colours or bare phase",

    // ---- Added in English on 2026-12-26 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/kind/region": "New region",
    // TODO translate
    "fd/kind/regions": "New regions",

    // ---- Added in English on 2026-12-28 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/kind/page": "New species page",
    // TODO translate
    "fd/kind/pages": "New species pages",
    // TODO translate
    "fd/kind/site": "New page",
    // TODO translate
    "fd/kind/ed": "New version",
    // TODO translate
    "fd/kind/upd": "Updates",
    // TODO translate
    "fd/news/nSp": n => `${fmtN(n)} species`,
    // TODO translate
    "fd/news/plugin": v => `Every Door plugin ${v}`,
    // TODO translate
    "fd/news/list": "full list of species",
    // TODO translate
    "fd/news/updPage": s => `${s} page`,
    // TODO translate
    "fd/news/updPages": n => `${fmtN(n)} species pages`,
    // TODO translate
    "fd/news/map": "monumental trees map",
    // TODO translate
    "fd/news/mapDiff": (s, n) => n === 1 ? `${s}1 tree` : `${s}${fmtN(n)} trees`,

    // ---- Added in English on 2026-12-28 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "issue/leaf_swap": (k, v, o, use, rm) => `${k}=${v} is a value of ${o}` + (use.length ? `: use ${use.join(" and ")}` : "") + (rm ? ` without ${rm}` : ""),

    // ---- Added in English on 2026-12-28 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "cp/hlTaxon": "Highlighted: no correct species or genus",

    // ---- Added in English on 2026-12-28 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "measPhone": (lo, hi) => `Estimated error of the phone measurement: between ${lo} and ${hi}`,
    // TODO translate
    "issue/taxon_lang_cv": (kv, cv, nkv) => `${kv} without taxon=*, with taxon:cultivar=${cv}: use ${nkv}`,

    // ---- Added in English on 2026-12-29 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/kind/tab": "New in the Dashboard",
    // TODO translate
    "fd/news/rule": "10-20-30 rule in the cities",
    // TODO translate
    "fd/news/ruleSub": "The most common species, genera and families, city by city",
    // TODO translate
    "measErr": (lo, hi, avg) => `Estimated error of the measurement: between ${lo} and ${hi}` + (avg ? `. Average error: ${avg}` : ""),

    // ---- Added in English on 2026-12-29 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "hint/wdNoValue": (q, v, k) => k > 1 ? `On Wikidata the item ${q} lacks values that OSM has: ${v}. They could be added there, citing a source compatible with the Wikidata licence: those on OSM cannot be copied.`
        : `On Wikidata the item ${q} lacks a value that OSM has: ${v}. It could be added there, citing a source compatible with the Wikidata licence: the one on OSM cannot be copied.`,
    // TODO translate
    "hint/wdPart/diameter": "with P518 = trunk",
    // TODO translate
    "hint/wdPart/diameter_crown": "with P518 = tree crown",

    // ---- Added in English on 2026-12-30 by scripts/i18n_missing.py: replace the English text with the translation ----
    // TODO translate
    "fd/byMonth": m => `${m} photographers`,
    // TODO translate
    "fd/byHow": "How many trees each person photographed this month, by date taken. The photos linked to trees on OSM count. The name is the author given with the photo.",
    // TODO translate
    "fd/byTrees": n => n === 1 ? "1 tree" : `${fmtN(n)} trees`,
    // TODO translate
    "fd/byMore": n => `${fmtN(n)} more`,
    // TODO translate
    "fd/byLess": "close",
    // TODO translate
    "fd/byNone": "No photos yet",
    // TODO translate
    "fd/byOnly": s => `Only photos by ${s}`,
    // TODO translate
    "hint/taxonInfra": (v, what, add, has, b, check, keys) => {
        const list = a => a.join(", ").replace(/, ([^,]*)$/, " and $1");
        return `taxon=${v} includes ${list([...what].map(c => ({ s: "the subspecies", v: "the variety", c: "the cultivar" })[c]))}: `
          + (add.length ? `it could be written as ${add.join(" + ")} instead of taxon${has.length ? ` (${list(has)} ${has.length > 1 ? "are" : "is"} already there)` : ""}`
            : `${list(has)} are already there, taxon could be removed`)
          + (b ? ". The species is not in the wiki list: check the name (synonyms, hybrid sign ×)" : "")
          + (check ? ". Check that it is a variety and not a cultivar, which goes in taxon:cultivar" : "")
          + (keys.length ? `. Without taxon, ${list(keys)} would be left on ${keys.length > 1 ? "their" : "its"} own` : ""); },
};
