// Sezione «Foto» delle schede delle specie (modello scripts/species_template.html): una griglia con una foto per albero,
// da data/species-photos/<scheda>.json (scripts/species_photos.py, che le mette già in ordine), con il filtro per stagione.
// Un clic apre l'albero sulla mappa. Senza il file, o senza foto, la sezione non si vede. Script classico, caricato prima
// del codice della pagina, di cui usa D, LANG, LOC, esc, fmt, plain, creditName e treeLink. La pagina mette html() dove
// va la sezione e poi chiama fill(), a ogni disegno (anche al cambio di lingua).
"use strict";

const SpeciesPhotos = (() => {
  const TX = {
    it: { title: "Foto", lead: n => `${n === 1 ? "La foto di un albero di questa specie." : `Una foto per albero, di ${fmt(n)} alberi di questa specie.`} Un clic apre l'albero sulla mappa.`,
      season: ["Inverno", "Primavera", "Estate", "Autunno"], all: "Tutte", more: "Mostra altre", open: "Apri l'albero sulla mappa", by: u => `caricata da ${u}` },
    en: { title: "Photos", lead: n => `${n === 1 ? "The photo of one tree of this species." : `One photo per tree, from ${fmt(n)} trees of this species.`} A click opens the tree on the map.`,
      season: ["Winter", "Spring", "Summer", "Autumn"], all: "All", more: "Show more", open: "Open the tree on the map", by: u => `uploaded by ${u}` }
  };
  const ORDER = [1, 2, 3, 0];   // stagioni nei tasti: dalla primavera
  const SPARE = 12;             // foto che non si caricano sostituite con altre: oltre, la fonte non risponde e si smette
  // simboli delle fonti: gli stessi di index.html (COMMONS_ICON, PANORAMAX_ICON, INAT_ICON, FOTOSHI_ICON)
  const ICON = {
    c: '<svg class="cm-mark" viewBox="-320 -540 640 860" aria-hidden="true"><circle r="100" fill="currentColor"/><g stroke="currentColor"><path fill="none" stroke-width="84" d="m-173-189a256,256 0 1,0 354,6c-71-71-177-35-199-190"/><path stroke-width="22" d="m-181-181 54,54m254,254 54,54m-362,0 54-54m254-254 54-54m75,181h-76m-360,0h-76m256,180v76"/><path fill="currentColor" d="m-78-78-83-22 61-61zm156,0 22-83 61,61zm32,78 75-43v86zm-32,78 22,83 61-61zm-78,32 -43,75h86zm-78-32 -22,83 -61-61zm-32-78 -75-43v86zm87-515c0,0-36,135-80,185s116-62 170-5-90-180-90-180"/></g></svg>',
    x: '<span class="pmx-mark" aria-hidden="true"><svg viewBox="103 -388 1298 1298" aria-hidden="true"><path fill="#fff" d="M 1275.8,-13.2 c 0,-1.3 0,-2 0,-3.3 -1.3,-3.3 -5.3,-5.3 -8.6,-4 l -37.1,13.9 V 7.3 14 l 32.5,-15.3 V 529.3 h -32.5 v 13.3 h 39.1 c 4,0 6.6,-2.7 7.3,-6.6 V -11.9 c 0,0 0,-0.7 -0.7,-1.3 z M 1108.7,53.1 v -13.9 l -33.2,12.6 c -0.7,0 -0.7,0.7 -1.3,0.7 0,0 -113.4,69.6 -115.4,71 -2,1.3 -4,3.3 -4,6 v 37.8 l -109.4,65 c -2,0.7 -3.3,3.3 -3.3,5.3 l -0.7,31.8 -59.7,35.2 c -3.3,2 -2,6.6 -2,9.9 0,3.3 0,72.3 0,72.3 l -25.2,-9.3 c -1.3,-0.7 -3.3,-0.7 -4.6,0 l -22.6,9.3 c 0,0 0,-71.6 0,-72.3 0,-4 0.7,-7.3 -2.7,-9.3 l -59.7,-35.2 -0.7,-31.8 c 0,-2 -1.3,-4 -3.3,-5.3 L 552.2,168.5 v -39.1 c 0,-2.7 -1.3,-4.6 -4,-6 l -8.6,-4 -130.7,-78.9 c -0.7,0 -0.7,-0.7 -1.3,-0.7 l -9.3,-4 v 14.6 l 4,2 31.2,19.9 -25.2,-11.3 c -0.7,0 -0.7,0 -0.7,0 l -9.3,-5.3 v 15.9 459 13.3 h 6 c 2,0 3.3,-0.7 5.3,-2 2,-1.3 342.9,-150.6 342.9,-150.6 0,0 346.9,151.9 348.9,152.6 2,0.7 7.3,0 7.3,0 V 530.6 71.7 57.7 l -60.4,26.5 31.8,-19.9 z M 502.4,485.5 451.4,508.1 V 343.6 l 51.1,9.3 z m 35.8,-290.5 v 273.9 l -22.6,9.9 V 347.6 c 0,-3.3 -2,-6 -5.3,-6.6 l -64.3,-11.3 c -2,-0.7 -4,0 -5.3,1.3 -2,1.3 -2.7,3.3 -2.7,5.3 v 177.1 l -26.5,11.9 V 77 l 119.4,53.1 7.3,4 z m 13.9,-11.3 47.1,27.9 -47.1,-20.6 z m 35.8,183.7 27.9,4 0.7,63 -27.9,11.9 z m 61.7,-76.9 c 0,0.7 0,2 0,2.7 v 126.7 l -22.6,9.9 -0.7,-63 c 0,-3.3 -2,-5.3 -4.6,-6 L 582.7,354.9 c -2,0 -3.3,0 -4.6,1.3 -1.3,1.3 -2,2.7 -2,4.6 l 0.7,90.9 -24.5,10.6 V 205 l 97.5,43.1 z m 13.3,-6 11.9,7.3 -11.9,-4 z m 33.2,115.4 -11.3,5.3 v -31.2 l 11.3,1.3 z m 17.9,-8 -8.6,3.3 V 370.1 c 0,-2.7 -2,-4.6 -4.6,-4.6 l -20.6,-1.3 c -1.3,0 -2.7,0.7 -3.3,1.3 -0.7,0.7 -1.3,2 -1.3,3.3 v 40.5 l -12.6,5.3 V 302.5 l 51.1,17.2 z m 108.1,11.9 -11.3,-5.3 v -24.5 l 11.3,-0.7 z m 21.9,9.9 -13.3,-6 v -39.1 c 0,-1.3 -0.7,-2.7 -1.3,-3.3 -0.7,-0.7 -2,-1.3 -3.3,-1.3 l -20.6,1.3 c -2.7,0 -4.6,2 -4.6,4.6 v 24.5 l -8,-3.3 v -73 l 51.1,-16.6 z m 0,-125.4 -22.6,7.3 22.6,-13.3 z m 72.3,157.2 -27.9,-12.6 0.7,-63.7 27.9,-4 z m 38.5,17.2 -27.2,-11.9 0.7,-91.5 c 0,-2 -0.7,-3.3 -2,-4.6 -1.3,-1.3 -2.7,-1.3 -4.6,-1.3 l -39.1,6 c -2.7,0.7 -4.6,3.3 -4.6,6 l -0.7,63 -19.9,-8.6 v -126.7 -45.1 l 97.5,-43.1 z m 0,-271.9 -57,25.2 57,-33.8 z M 1001.9,484.9 V 350.9 l 51.1,-8.6 V 506.8 Z M 1094.7,77.6 V 526 l -28.5,-12.6 V 335 c 0,-2 -1.3,-4 -2.7,-5.3 -1.3,-1.3 -3.3,-2 -5.3,-1.3 l -64.3,11.3 c -3.3,0.7 -5.3,3.3 -5.3,6.6 v 132.7 l -19.9,-8.6 -0.7,-335.6 z M 243.1,-0.6 274.9,14 V 10 -4 l -28.5,-9.9 -7.3,-3.3 c -2.7,-0.7 -4.6,-0.7 -6.6,0.7 -2,0.7 -3.3,3.3 -3.3,5.3 V 536.6 c 0,4 2.7,6.6 6.6,6.6 h 39.1 V 530 h -31.8 z M 1169.7,118.1 c -20.6,0 -37.1,-16.6 -37.1,-37.1 V -51 H 974.7 c -20.6,0 -37.1,-16.6 -37.1,-37.1 0,-20.6 16.6,-37.1 37.1,-37.1 h 195 c 20.6,0 37.1,16.6 37.1,37.1 V 80.9 c 0,20.6 -16.6,37.1 -37.1,37.1 z M 530.3,647.4 H 335.3 c -20.6,0 -37.1,-16.6 -37.1,-37.1 V 441.1 c 0,-20.6 16.6,-37.1 37.1,-37.1 20.6,0 37.1,16.6 37.1,37.1 v 132 h 157.9 c 20.6,0 37.1,16.6 37.1,37.1 0,20.6 -16.6,37.1 -37.1,37.1 z M 335.3,118.1 c -20.6,0 -37.1,-16.6 -37.1,-37.1 V -88.2 c 0,-20.6 16.6,-37.1 37.1,-37.1 h 195 c 20.6,0 37.1,16.6 37.1,37.1 0,20.6 -16.6,37.1 -37.1,37.1 H 372.4 V 80.9 c 0,20.6 -16.6,37.1 -37.1,37.1 z M 1169.7,647.4 H 974.7 c -20.6,0 -37.1,-16.6 -37.1,-37.1 0,-20.6 16.6,-37.1 37.1,-37.1 H 1132.5 V 441.1 c 0,-20.6 16.6,-37.1 37.1,-37.1 20.6,0 37.1,16.6 37.1,37.1 v 169.1 c 0,20.6 -16.6,37.1 -37.1,37.1 z"/></svg></span>',
    i: '<svg class="in-mark" viewBox="0 -1 59 211" aria-hidden="true"><path fill="#74AC00" d="M41.3,77.63 L41.3,209 L5.9,209 L5.9,80.47 Z M32.07,2.47 C43.69,-0.86 57.65,-0.21 59,0.9 L58.72,1.14 C55.57,3.75 48.18,8.12 47.87,29.2 L47.86,29.87 C47.76,42.59 41.35,51.11 33.97,55.45 C26.5,59.84 5.78,61.95 0,59.27 C3.69,56.08 5.1,45.3 5.87,37.87 L6.16,34.91 L6.27,33.95 C7.47,23.51 11.52,8.37 32.07,2.47 Z"/></svg>',
    f: '<svg class="fs-mark" viewBox="0 0 174.38 174.38" aria-hidden="true"><path fill="currentColor" d="M19.85 49.59H2.57V1.71h47.88v17.27h-30.6v30.61zM171.8 49.59h-17.27V18.98h-30.61V1.71h47.88v47.88zM171.8 170.94h-47.88v-17.28h30.6v-30.6h17.28v47.88zM50.45 170.94H2.57v-47.88h17.28v30.6h30.6v17.28zM0 87.33 87.31 0l87.07 87.06-87.33 87.32-12.6-12.6 74.71-74.72-61.85-61.84-62.1 62.11 36.33 36.33 36.34-36.33-11.87-11.87-18.16 18.17-.02-.01-6.28 6.29-12.58-12.58 6.28-6.29-.01-.02 30.77-30.77 37.08 37.08-61.55 61.54L0 87.33z"/></svg>'
  };
  const SOURCE = { c: "Wikimedia Commons", x: "Panoramax", i: "iNaturalist", f: "Fotoshi" };
  const CSS = `
.pf-seg{margin-bottom:12px;flex-wrap:wrap}
.pf-seg small{opacity:.75;font-size:11.5px;margin-left:3px}
.pf-grid{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:14px 10px}
.pf{margin:0;min-width:0}
.pf .box{position:relative;border-radius:8px;overflow:hidden;background:#e8ece8}
.pf .im{display:block;aspect-ratio:3/4}
.pf .im img{display:block;width:100%;height:100%;object-fit:cover}
.pf .im:focus-visible{outline:3px solid #1a5fb4;outline-offset:-3px}
.pf .cr{position:absolute;right:4px;bottom:4px;max-width:calc(100% - 8px);background:#000a;color:#fff;font-size:10.5px;line-height:1.3;padding:2px 5px;border-radius:3px;display:flex;align-items:center;white-space:nowrap;text-decoration:none}
.pf .cr:hover{text-decoration:underline}
.pf .cr .who{overflow:hidden;text-overflow:ellipsis;min-width:0}
.pf .cr .lic{flex-shrink:0}
.pf .cr .who+.lic{margin-left:.3em}
.pf .cr svg{flex-shrink:0}
.pf .cr .fs-mark{width:9px;height:9px;margin-right:4px}
.pf .cr .cm-mark{width:8px;height:11px;margin-right:4px}
.pf .cr .in-mark{width:4px;height:13px;margin-right:4px}
.pf .cr .pmx-mark{width:11px;height:11px;flex-shrink:0;margin-right:4px;border-radius:50%;display:flex;background:linear-gradient(330deg,#8F2A85 13.4%,#2570B6 86.6%)}
.pf .cr .pmx-mark svg{width:100%;height:100%}
.pf figcaption{margin-top:5px;font-size:12.5px;line-height:1.35;color:var(--muted)}
.pf figcaption b,.pf figcaption span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pf figcaption b{color:var(--ink);font-weight:600}
.pf-more{display:block;margin:16px auto 0;padding:6px 16px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--green);font:inherit;font-size:14px;cursor:pointer}
.pf-more:hover{border-color:var(--green)}
.pf-more[hidden]{display:none}
@media (max-width:900px){.pf-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media (max-width:700px){.pf-grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:12px 8px}
  .pf-seg small{display:none}.pf-seg button{padding-left:8px;padding-right:8px}
  /* celle strette: autore sulla prima riga del credito, licenza sulla seconda */
  .pf .cr{flex-wrap:wrap;font-size:10px;left:4px}.pf .cr .who{flex:1 1 0}.pf .cr .who+.lic{margin-left:0;flex:1 0 100%}}`;

  let P = null, data = null, filter = null, list = [], at = 0, spare = SPARE;
  const box = () => document.getElementById("photos");

  const src = x => x.k === "c" ? `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(x.f)}?width=400`
    : x.k === "x" ? `https://api.panoramax.xyz/api/pictures/${x.f}/thumb.jpg`
    : x.k === "i" ? `https://inaturalist-open-data.s3.amazonaws.com/photos/${x.f.replace(".", "/medium.")}`
    : `https://cdn.fotoshi.com/thumbnails/${x.f}.jpeg`;
  const origin = x => x.k === "c" ? `https://commons.wikimedia.org/wiki/File:${encodeURIComponent(x.f)}`
    : x.k === "x" ? `https://api.panoramax.xyz/#focus=pic&pic=${x.f}`
    : x.k === "i" ? `https://www.inaturalist.org/observations/${x.o}` : `https://www.fotoshi.com/photo/${x.f}`;
  // autore e licenza; finché non si conoscono, il nome della fonte
  function credit(x) {
    const who = x.a || (x.by ? TX[LANG].by(x.by) : "");
    const lic = x.k !== "i" ? x.l || "" : x.l === "cc0" ? "CC0" : String(x.l || "").toUpperCase().replace(/^CC-/, "CC ");
    const name = who || (lic ? "" : SOURCE[x.k]), short = who && lic && innerWidth > 700 ? `(${lic})` : lic;
    return { title: [name, who && lic ? `(${lic})` : lic].filter(Boolean).join(" "),
      html: ICON[x.k] + (name ? `<span class="who">${esc(name)}</span>` : "") + (short ? `<span class="lic">${esc(short)}</span>` : "") };
  }
  function fig(x) {
    const when = x.d ? new Date(x.d + "T00:00:00").toLocaleDateString(LOC, { month: "long", year: "numeric" }) : "";
    const place = (data.places[x.r || x.c] || [])[LANG === "it" ? 0 : 1];
    const [name = D.name, ...rest] = [x.n, place, when].filter(Boolean), sub = rest.join(" · "), cr = credit(x);
    return `<figure class="pf" data-i="${data.photos.indexOf(x)}"><div class="box"><a class="im" href="${esc(treeLink(x))}" title="${esc(TX[LANG].open)}">
      <img src="${esc(src(x))}" alt="${esc(`${D.name}, ${name}`)}" loading="lazy"></a><a class="cr" href="${esc(origin(x))}" target="_blank" rel="noopener" title="${esc(cr.title)}">${cr.html}</a></div>
      <figcaption><b title="${esc(name)}">${esc(name)}</b><span title="${esc(sub)}">${esc(sub)}</span></figcaption></figure>`;
  }

  // Autore e licenza delle foto di Commons e di Panoramax appena mostrate, come la galleria della mappa (galDetails in
  // index.html): una richiesta per fonte, più una per i file di Commons senza autore («caricata da …»)
  const commons = (q, xs) => fetch(`https://commons.wikimedia.org/w/api.php?format=json&formatversion=2&origin=*&action=query&prop=imageinfo&${q}&titles=`
    + encodeURIComponent(xs.map(x => "File:" + x.f).join("|"))).then(r => r.json()).then(r => {
      const asked = new Map((r.query?.normalized || []).map(n => [n.to, n.from]));
      return (r.query?.pages || []).map(pg => [xs.find(x => "File:" + x.f === (asked.get(pg.title) || pg.title)), pg.imageinfo || []]).filter(([x]) => x);
    });
  async function askCommons(xs) {
    for (const [x, [ii]] of await commons("iiprop=extmetadata&iiextmetadatafilter=Artist|Attribution|LicenseShortName", xs))
      if (ii?.extmetadata) Object.assign(x, { a: creditName(ii.extmetadata), l: plain(ii.extmetadata.LicenseShortName?.value) });
    const anon = xs.filter(x => x.l && !x.a);
    if (anon.length) for (const [x, versions] of await commons("iiprop=user&iilimit=max", anon)) x.by = versions.at(-1)?.user;
  }
  async function askPanoramax(xs) {
    const r = await fetch(`https://api.panoramax.xyz/api/search?ids=${xs.map(x => x.f).join(",")}&limit=${xs.length}`).then(r => r.json());
    for (const f of r.features || []) {
      const x = xs.find(x => x.f === f.id), prov = f.providers || [], who = prov.filter(p => !p.id).map(p => p.name).filter(Boolean);
      if (x) Object.assign(x, { a: (who.length ? who : prov.map(p => p.name).filter(Boolean).slice(0, 1)).join(", "),
        l: String(f.properties?.license || "").replace(/^CC-/, "CC ").replace(/-(\d)/, " $1") });
    }
  }
  function credits(xs) {
    for (const [k, ask] of [["c", askCommons], ["x", askPanoramax]]) {
      const todo = xs.filter(x => x.k === k && !x.asked);
      todo.forEach(x => { x.asked = 1; });
      if (todo.length) ask(todo).catch(() => {}).then(() => box()?.querySelectorAll(".pf").forEach(f => {
        const x = data.photos[f.dataset.i], a = f.querySelector(".cr");
        if (todo.includes(x)) { const c = credit(x); a.innerHTML = c.html; a.title = c.title; }
      }));
    }
  }

  const step = () => innerWidth > 900 ? 12 : innerWidth > 700 ? 8 : 6;   // due righe
  function add(n) {
    const part = list.slice(at, at + n);
    at += part.length;
    box().querySelector(".pf-grid").insertAdjacentHTML("beforeend", part.map(fig).join(""));
    box().querySelector(".pf-more").hidden = at >= list.length;
    for (let i = 0; i < part.length; i += 50) credits(part.slice(i, i + 50));   // il massimo per richiesta
  }
  function show(n) {   // dall'inizio, con il filtro scelto
    list = data.photos.filter(x => !x.dead && (filter === null || x.s === filter));
    at = 0;
    box().querySelector(".pf-grid").innerHTML = "";
    box().querySelectorAll(".pf-seg button").forEach(b => b.setAttribute("aria-pressed", b.dataset.s === String(filter ?? "")));
    add(n);
  }
  function draw() {
    const el = box(), X = TX[LANG], all = data.photos, dated = all.filter(x => x.d);
    // tra i tropici le foto non hanno stagione: se sono più della metà di quelle con il giorno, niente filtro
    const seasons = dated.filter(x => x.s == null).length > dated.length / 2 ? [] : ORDER.filter(s => all.some(x => x.s === s));
    const chip = (s, t, n) => `<button type="button" data-s="${s}">${t}<small>${fmt(n)}</small></button>`;
    el.innerHTML = `<h2>${X.title}</h2><p class="lead">${X.lead(all.length)}</p>`
      + (seasons.length > 1 ? `<div class="seg pf-seg">${chip("", X.all, all.length)}${seasons.map(s => chip(s, X.season[s], all.filter(x => x.s === s).length)).join("")}</div>` : "")
      + `<div class="pf-grid"></div><button type="button" class="pf-more">${X.more}</button>`;
    el.hidden = false;
    el.addEventListener("click", e => {
      const b = e.target.closest("button");
      if (b?.matches(".pf-more")) add(step());
      else if (b) { filter = b.dataset.s === "" ? null : +b.dataset.s; show(step()); }
    });
    el.addEventListener("error", e => {   // foto che non c'è più: in fondo se ne aggiunge un'altra
      const f = e.target.closest(".pf");
      if (!f || !spare) return;
      spare--;
      data.photos[f.dataset.i].dead = 1;
      f.remove();
      add(1);
    }, true);
    show(Math.max(at, step()));
  }

  return {
    html: () => '<section id="photos" hidden></section>',
    fill() {
      if (!P) {
        document.head.insertAdjacentHTML("beforeend", `<style>${CSS}</style>`);
        P = fetch(`../data/species-photos/${encodeURIComponent(D.slug)}.json`).then(r => r.ok ? r.json() : null).catch(() => null);
      }
      if (data) { draw(); return; }   // pagina ridisegnata (lingua, menu accanto al nome): subito, così non si sposta
      const el = box();
      P.then(d => { if (d?.photos?.length && el === box()) { data = d; draw(); } });
    }
  };
})();
