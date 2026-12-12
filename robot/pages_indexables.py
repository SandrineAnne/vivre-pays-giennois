#!/usr/bin/env python3
"""Pages lisibles par les moteurs de recherche et les assistants d'IA, une par commune.

    python3 pages_indexables.py DOSSIER_SITE https://adresse.publique/du/site/ "Nom du porteur" [--ouvert]

Le site principal est une application d'une seule page : son contenu est fabriqué par JavaScript
à partir de data.json. Un moteur ou un assistant d'IA qui lit la page n'y voit presque rien.
Ce script écrit, à partir des mêmes données publiques :
- site/communes/<commune>/index.html : une vraie page HTML par commune (texte, chiffres datés,
  sources), avec données structurées schema.org qui correspondent au texte visible ;
- site/communes/index.html : la liste des communes ;
- site/sitemap.xml et site/robots.txt ;
- dans site/index.html : balises de partage (Open Graph), données structurées du site,
  liens vers les pages communes lisibles sans JavaScript, adresse canonique ;
- l'installation sur l'écran d'accueil et la consultation sans réseau (manifeste, icônes tirées de
  l'emblème, service worker « réseau d'abord » pour les données : jamais de chiffres périmés quand
  le réseau répond ; les fonds IGN en zoom ne sont pas mis en cache).
Sans --ouvert (prototype non validé), tout est marqué « noindex » et robots.txt ferme le site.
À relancer après chaque construction ; le robot de nuit le relance si robot/publication.json existe
({"site": "site", "url": "https://…/", "porteur": "…", "ouvert": false}). Bibliothèque standard
uniquement (Playwright facultatif, pour dessiner les icônes).
Aucune donnée personnelle : les soignants sont comptés, jamais nommés.
"""
import html, json, os, re, sys, unicodedata
from datetime import date

if "--config" in sys.argv:   # utilisé par le robot de nuit : robot/publication.json
    _c = json.load(open(sys.argv[sys.argv.index("--config") + 1], encoding="utf-8"))
    sys.argv = [sys.argv[0], _c["site"], _c["url"], _c["porteur"]] + (["--ouvert"] if _c.get("ouvert") else [])
if len(sys.argv) < 4:
    sys.exit(__doc__)
SITE, URL, PORTEUR = os.path.abspath(sys.argv[1]), sys.argv[2].rstrip("/") + "/", sys.argv[3]
OUVERT = "--ouvert" in sys.argv
D = json.load(open(os.path.join(SITE, "data.json"), encoding="utf-8"))
PAGE = open(os.path.join(SITE, "index.html"), encoding="utf-8").read()
e = html.escape


def json_sur(o):
    """JSON à placer dans une balise <script> : aucun « < » ne peut refermer la balise ni en ouvrir une autre."""
    return json.dumps(o, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def slug(t):
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def js_objet(nom):
    """Lit une constante JS simple {"clé":"texte",…} de la page (textes des communes)."""
    m = re.search(rf"const {nom}=(\{{.*?\}});", PAGE, flags=re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except ValueError:
        return dict(re.findall(r'"([^"]+)":"((?:[^"\\]|\\.)*)"', m.group(1)))


def fr(n):
    return f"{n:,}".replace(",", " ")


def date_fr(iso):
    a, m, j = (iso or "")[:10].split("-") if iso and len(iso) >= 10 else ("", "", "")
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
            "octobre", "novembre", "décembre"]
    return f"{int(j)} {mois[int(m) - 1]} {a}" if a else ""


TITRE_SITE = re.search(r"<title>(.*?)</title>", PAGE).group(1).replace(" — prototype", "")
TXT = js_objet("TXT")
EPCI = (D.get("cfg") or {}).get("epci") or {}
MAJ = D.get("maj") or date.today().isoformat()
ROBOTS = "index, follow, max-image-preview:large" if OUVERT else "noindex, nofollow"
couleur = re.search(r"--faience:(#[0-9a-fA-F]{6})", PAGE)
COUL = couleur.group(1) if couleur else "#0b5a40"
CSP = re.search(r'<meta http-equiv="Content-Security-Policy"[^>]*>', PAGE)
CSP = CSP.group(0) if CSP else ""
IMG = next((f"img/{f}" for f in sorted(os.listdir(os.path.join(SITE, "img")))
            if f.endswith((".webp", ".jpg")) and "360" not in f), "") if os.path.isdir(os.path.join(SITE, "img")) else ""
ecoles_par_uai = {x[8]: x for x in D["ecoles"] if len(x) > 8}
sect = (D.get("sect") or {}).get("uni") or {}
TYPES_ECOLE = {"M": "École maternelle", "E": "École élémentaire ou primaire", "C": "Collège", "L": "Lycée"}
EQUIP = {"mairie": "mairie", "poste": "bureau ou agence postale", "sante": "lieu de santé", "sport": "équipement sportif",
         "culture": "lieu culturel", "gare": "gare", "emploi": "zone d'activités", "loisir": "lieu de loisirs", "secu": "secours"}
SOIN = [("Médecin généraliste", "médecin généraliste", "médecins généralistes"), ("Infirmier", "infirmier", "infirmiers"),
        ("Kinésithérapeute", "kinésithérapeute", "kinésithérapeutes"), ("Chirurgien-dentiste", "chirurgien-dentiste", "chirurgiens-dentistes")]

CSS = f"""body{{margin:0;font:16px/1.6 system-ui,sans-serif;color:#181818;background:#fff}}main,header,footer{{max-width:760px;margin:0 auto;padding:0 20px}}
header{{padding-top:18px}}a{{color:{COUL}}}h1{{color:{COUL};line-height:1.2}}h2{{color:{COUL};font-size:1.2rem;margin-top:1.8em}}
dl{{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px}}dt{{font-weight:700}}dd{{margin:0}}.btn{{display:inline-block;background:{COUL};color:#fff;
padding:.6em 1.2em;border-radius:999px;text-decoration:none;font-weight:700}}footer{{font-size:.85rem;color:#555;border-top:1px solid #ddd;margin-top:40px;padding:16px 20px 40px}}
:focus-visible{{outline:3px solid {COUL};outline-offset:2px}}@media (prefers-color-scheme:dark){{body{{background:#111;color:#eee}}a,h1,h2{{color:#9fd9c0}}.btn{{background:#9fd9c0;color:#111}}footer{{color:#bbb}}}}"""


def tete(titre, desc, chemin, jsonld):
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">{CSP}
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="{ROBOTS}">
<title>{e(titre)}</title><meta name="description" content="{e(desc)}">
<link rel="canonical" href="{URL}{chemin}">
<meta property="og:type" content="website"><meta property="og:locale" content="fr_FR"><meta property="og:site_name" content="{e(TITRE_SITE)}">
<meta property="og:title" content="{e(titre)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{URL}{chemin}">
{f'<meta property="og:image" content="{URL}{IMG}">' if IMG else ''}<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json_sur(jsonld)}</script>
<style>{CSS}</style></head><body>
<header><a href="{'../' * chemin.count('/')}">← {e(TITRE_SITE)}</a></header>"""


def pied():
    return f"""<footer><p>Site du territoire proposé par {e(PORTEUR)}. Données publiques ouvertes (Base adresse nationale, IGN, Insee,
Éducation nationale, Annuaire santé, DGFiP DVF, carte des loyers, Arcep, Géorisques, service-public.fr, OpenStreetMap ODbL),
mises à jour le {date_fr(MAJ)}. Détail des sources dans les mentions légales du site.</p></footer></body></html>"""


def page_commune(c):
    i, n = c["i"], c["n"]
    eco = [x for x in D["ecoles"] if x[4] == i]
    col = ecoles_par_uai.get(sect.get(i, ""))
    soins = {}
    for cat, un, plus in SOIN:   # une personne peut avoir plusieurs lieux d'exercice : comptée une fois
        n_ = len({(x[1], x[2]) for x in D["L"].get("ps", []) if x[6] == i and x[0] == cat})
        if n_:
            soins[un if n_ == 1 else plus] = n_
    ph = sum(1 for x in D["L"].get("finess", []) if x[5] == i and "harmacie" in x[0])
    if ph:
        soins["pharmacie" if ph == 1 else "pharmacies"] = ph
    sp = [x[1] for x in D["L"].get("sp", []) if x[-1] == i]
    arrets = [x for x in D.get("arrets", []) if len(x) > 3 and x[3] == i]
    epci = EPCI.get(c.get("e"), {}).get("nom", "")
    intro = TXT.get(n, "")
    lignes = []
    if c.get("p"):
        lignes.append(("Population", f"{fr(c['p'])} habitants (populations légales Insee)"))
    if epci:
        lignes.append(("Intercommunalité", epci))
    if c.get("cp"):
        lignes.append(("Code postal", c["cp"]))
    if c.get("fib") is not None:
        lignes.append(("Fibre optique", f"{c['fib']} % des logements et locaux raccordables (Arcep)"))
    dvf = c.get("dvf") or []
    if len(dvf) > 4 and dvf[0] and (dvf[4] or 0) >= 5:
        lignes.append(("Prix d'une maison", f"{fr(round(dvf[0] / 1000))} k€ (médiane des ventes, DVF, {dvf[4]} ventes)"))
    if c.get("ly") and c["ly"][1]:
        lignes.append(("Loyer indicatif", f"≈ {str(c['ly'][1]).replace('.', ',')} €/m² charges comprises (carte des loyers de l'État)"))
    if c.get("rq"):
        lignes.append(("Risques recensés", ", ".join(c["rq"]) + " (Géorisques)"))
    desc = (intro + " " if intro else "") + f"Écoles, collège de secteur, santé, transports, logement et services à {n}."
    j = {"@context": "https://schema.org", "@type": "WebPage", "name": f"Vivre à {n}", "inLanguage": "fr",
         "url": f"{URL}communes/{slug(n)}/", "dateModified": MAJ, "description": desc,
         "isPartOf": {"@type": "WebSite", "name": TITRE_SITE, "url": URL},
         "publisher": {"@type": "Organization", "name": PORTEUR},
         "about": {"@type": "City", "name": n, "identifier": i,
                   "address": {"@type": "PostalAddress", "addressLocality": n, "postalCode": c.get("cp", ""), "addressCountry": "FR"},
                   "geo": {"@type": "GeoCoordinates", "latitude": c["lat"], "longitude": c["lon"]},
                   **({"containedInPlace": {"@type": "AdministrativeArea", "name": epci}} if epci else {}),
                   **({"population": c["p"]} if c.get("p") else {})}}
    h = [tete(f"Vivre à {n} ({c.get('cp', '')}) : écoles, santé, transports, logement", desc, f"communes/{slug(n)}/", j),
         f"<main><h1>Vivre à {e(n)}</h1>"]
    if intro:
        h.append(f"<p>{e(intro)}</p>")
    h.append(f'<p><a class="btn" href="../../#ma-carte">Tester une adresse à {e(n)} sur la carte</a></p>')
    h.append("<h2>En bref</h2><dl>" + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in lignes) + "</dl>")
    h.append("<h2>Écoles</h2>")
    if eco:
        def nom_ecole(x):
            t = TYPES_ECOLE.get(x[0], "")
            return e(x[1]) if x[1].lower().startswith(t.split()[0].lower()) else f"{e(x[1])} ({e(t.lower())})"
        h.append("<ul>" + "".join(f"<li>{nom_ecole(x)}{', ' + e(x[3]) if x[3] else ''}</li>" for x in eco) + "</ul>")
    else:
        h.append(f"<p>Pas d'école sur la commune : les enfants sont scolarisés dans une commune voisine (voir la carte).</p>")
    if col:
        ville = col[9] if len(col) > 9 and col[9] else next((x["n"] for x in D["communes"] if x["i"] == col[4]), "")
        h.append(f"<p>Collège public de secteur : <strong>{e(col[1])}</strong>{' (' + e(ville) + ')' if ville else ''}. "
                 "Le secteur exact dépend de l'adresse : le vérifier sur la carte.</p>")
    h.append("<h2>Santé</h2>")
    s = [f"{v} {lib}" for lib, v in soins.items() if v]
    h.append(f"<p>Sur la commune : {', '.join(s)}.</p>" if s else "<p>Pas de professionnel de santé recensé sur la commune : voir les communes voisines sur la carte.</p>")
    if sp:
        h.append("<h2>Services publics</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in sp[:12]) + "</ul>")
    if arrets:
        h.append(f"<h2>Transports</h2><p>{len(arrets)} arrêt(s) de car sur la commune. Lignes, horaires et temps de trajet : sur la carte.</p>")
    h.append(f"<p><small>Chiffres mis à jour le {date_fr(MAJ)}. Une erreur ? Le bouton « Signaler une erreur » du site prévient le référent.</small></p></main>")
    h.append(pied())
    return "\n".join(h)


SW = """// Consultation hors ligne de « {nom} » : généré par pages_indexables.py — version {v}
const V = "vivre-{v}";
const SOCLE = {socle};
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(SOCLE)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x))))
  .then(() => self.clients.claim())));
self.addEventListener("fetch", e => {{
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;          // IGN, etc. : réseau seulement
  const frais = e.request.mode === "navigate" || u.pathname.endsWith(".json") || u.pathname.endsWith(".html");
  if (frais) {{                                                                   // réseau d'abord : données du jour
    e.respondWith(fetch(e.request).then(r => {{ if (r.ok) {{ const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); }} return r; }})
      .catch(() => caches.match(e.request, {{ignoreSearch: true}}).then(r => r || caches.match("index.html"))));
  }} else {{                                                                      // fichiers fixes : cache d'abord
    e.respondWith(caches.match(e.request).then(r => r || fetch(e.request).then(n => {{
      if (n.ok && !u.pathname.includes("-360.")) {{ const c = n.clone(); caches.open(V).then(x => x.put(e.request, c)); }} return n; }})));
  }}
}});
"""


def hors_ligne(p):
    """Manifeste, icônes et service worker. Les icônes sont dessinées depuis l'emblème de l'en-tête."""
    m = re.search(r'<a class="logo"[^>]*>\s*(<svg.*?</svg>|<img[^>]*>)', p, flags=re.S)
    icones = []
    try:
        from playwright.sync_api import sync_playwright
        if m and m.group(1).startswith("<svg"):
            svg = re.sub(r'width="\d+" height="\d+"', 'width="100%" height="100%"', m.group(1), count=1)
            with sync_playwright() as pw:
                b = pw.chromium.launch()
                for t in (192, 512):
                    pg = b.new_page(viewport={"width": t, "height": t})
                    fond = re.search(r"--email:(#[0-9a-fA-F]{6})", p)
                    pg.set_content(f'<body style="margin:0;background:{fond.group(1) if fond else "#fff"}"><div style="width:{t}px;height:{t}px;'
                                   f'padding:{t // 10}px;box-sizing:border-box">{svg}</div></body>')
                    pg.screenshot(path=os.path.join(SITE, f"icone-{t}.png"))
                    icones.append({"src": f"icone-{t}.png", "sizes": f"{t}x{t}", "type": "image/png", "purpose": "any maskable"})
                b.close()
    except Exception as err:
        print("· icônes non redessinées (Playwright absent) : icônes existantes conservées.", str(err).split("\n")[0][:80])
    if not icones:
        icones = [{"src": f"icone-{t}.png", "sizes": f"{t}x{t}", "type": "image/png", "purpose": "any maskable"}
                  for t in (192, 512) if os.path.exists(os.path.join(SITE, f"icone-{t}.png"))]
    coul = re.search(r"--faience:(#[0-9a-fA-F]{6})", p)
    fond = re.search(r"--email:(#[0-9a-fA-F]{6})", p)
    man = {"name": TITRE_SITE, "short_name": TITRE_SITE.replace("Vivre dans ", "")[:24], "lang": "fr", "start_url": "./",
           "scope": "./", "display": "standalone", "theme_color": coul.group(1) if coul else "#0b5a40",
           "background_color": fond.group(1) if fond else "#ffffff", "icons": icones,
           "description": f"Portail d'accueil des nouveaux habitants et salariés, proposé par {PORTEUR}."}
    json.dump(man, open(os.path.join(SITE, "manifest.webmanifest"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    socle = ["./", "index.html", "data.json", "adresses.json"] + [f"lib/{f}" for f in sorted(os.listdir(os.path.join(SITE, "lib")))] \
        + [f"fonts/{f}" for f in sorted(os.listdir(os.path.join(SITE, "fonts")))]
    socle = [x for x in socle if x in ("./",) or os.path.exists(os.path.join(SITE, x))]
    open(os.path.join(SITE, "sw.js"), "w", encoding="utf-8").write(
        SW.format(nom=" ".join(TITRE_SITE.split()), v=MAJ[:10] + "-" + str(int(os.path.getmtime(os.path.join(SITE, "data.json")))), socle=json.dumps(socle)))
    p = re.sub(r"\n?<!-- pwa -->.*?<!-- /pwa -->", "", p, flags=re.S)
    tete_ = (f'\n<!-- pwa --><link rel="manifest" href="manifest.webmanifest"><meta name="theme-color" content="{man["theme_color"]}">'
             + ('<link rel="apple-touch-icon" href="icone-192.png">' if icones else "")
             + "<script>if('serviceWorker' in navigator)addEventListener('load',()=>navigator.serviceWorker.register('sw.js').catch(()=>{}))</script><!-- /pwa -->")
    return p.replace("</title>", "</title>" + tete_, 1)


def main():
    racine = os.path.join(SITE, "communes")
    os.makedirs(racine, exist_ok=True)
    urls = [URL]
    liste = sorted(D["communes"], key=lambda c: slug(c["n"]))
    for c in liste:
        d = os.path.join(racine, slug(c["n"]))
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(page_commune(c))
        urls.append(f"{URL}communes/{slug(c['n'])}/")
    j = {"@context": "https://schema.org", "@type": "CollectionPage", "name": f"Les communes — {TITRE_SITE}", "url": f"{URL}communes/", "inLanguage": "fr"}
    open(os.path.join(racine, "index.html"), "w", encoding="utf-8").write(
        tete(f"Les {len(liste)} communes — {TITRE_SITE}", f"Écoles, santé, transports et logement dans chacune des {len(liste)} communes.", "communes/", j)
        + f"<main><h1>Les {len(liste)} communes</h1><ul>" + "".join(f'<li><a href="{slug(c["n"])}/">{e(c["n"])}</a></li>' for c in liste)
        + "</ul></main>" + pied())
    urls.append(f"{URL}communes/")
    open(os.path.join(SITE, "sitemap.xml"), "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc><lastmod>{MAJ[:10]}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    open(os.path.join(SITE, "robots.txt"), "w", encoding="utf-8").write(
        ("# Site public d'information : moteurs de recherche et assistants d'IA bienvenus.\n"
         "# Le porteur peut refuser l'entraînement des IA sans refuser la recherche (voir references/indexation.md).\n"
         f"User-agent: *\nAllow: /\n\nSitemap: {URL}sitemap.xml\n") if OUVERT else
        "# Prototype non validé : pas d'indexation. Relancer pages_indexables.py avec --ouvert à la mise en service.\nUser-agent: *\nDisallow: /\n")
    # Page principale : partage, données structurées, liens lisibles sans JavaScript, canonique
    p = PAGE
    p = re.sub(r'<meta name="robots" content="[^"]*">', f'<meta name="robots" content="{ROBOTS}">', p)
    p = re.sub(r"\n?<!-- indexation -->.*?<!-- /indexation -->", "", p, flags=re.S)
    desc = re.search(r'<meta name="description" content="([^"]*)"', p)
    desc = desc.group(1) if desc else f"Portail d'accueil des nouveaux habitants et salariés : {TITRE_SITE}."
    site = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "name": TITRE_SITE, "url": URL, "inLanguage": ["fr", "en"], "publisher": {"@type": "Organization", "name": PORTEUR}},
        {"@type": "AdministrativeArea", "name": TITRE_SITE.replace("Vivre dans ", ""),
         "containsPlace": [{"@type": "City", "name": c["n"], "url": f"{URL}communes/{slug(c['n'])}/"} for c in liste]}]}
    bloc = (f'\n<!-- indexation --><link rel="canonical" href="{URL}">'
            + ("" if 'name="description"' in p else f'<meta name="description" content="{e(desc)}">')
            + f'<meta property="og:type" content="website"><meta property="og:locale" content="fr_FR"><meta property="og:title" content="{e(TITRE_SITE)}">'
            f'<meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{URL}">'
            + (f'<meta property="og:image" content="{URL}{IMG}">' if IMG else "")
            + f'<meta name="twitter:card" content="summary_large_image"><link rel="sitemap" href="sitemap.xml">'
            f'<script type="application/ld+json">{json_sur(site)}</script><!-- /indexation -->')
    p = p.replace("</title>", "</title>" + bloc, 1)
    p = re.sub(r"\n?<!-- liens-communes -->.*?<!-- /liens-communes -->", "", p, flags=re.S)
    liens = ('\n<!-- liens-communes --><nav class="liens-communes" aria-label="Les communes"><p>Chaque commune en détail : '
             + " · ".join(f'<a href="communes/{slug(c["n"])}/">{e(c["n"])}</a>' for c in liste)
             + "</p></nav><!-- /liens-communes -->")
    p = p.replace("</footer>", liens + "</footer>", 1) if "</footer>" in p else p
    if ".liens-communes" not in p:
        p = p.replace("</style>", ".liens-communes{font-size:.8rem;opacity:.85;max-width:1180px;margin:8px auto 0;padding:0 22px}.liens-communes a{color:inherit}</style>", 1)
    if "--sans-hors-ligne" not in sys.argv:
        p = hors_ligne(p)
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(p)
    print(f"{len(liste)} pages communes, sitemap ({len(urls)} adresses), robots.txt "
          f"({'ouvert' if OUVERT else 'fermé : prototype'}), balises de partage et données structurées ajoutées.")


main()
