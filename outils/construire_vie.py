#!/usr/bin/env python3
"""Données de la comparaison « avant / après » et de « votre future nuit » (une fois par an).

    python3 construire_vie.py DOSSIER_DU_SITE vie.config.json [--cache DOSSIER] [--auto]

--auto (robot, une fois par mois) : cherche la dernière édition de chaque source, refuse un résultat anormal,
n'écrit que si quelque chose a changé, et note les éditions à reprendre à la main dans site/etat.json.

Lit   : site/data.json (communes du territoire), site/loyers_fr.json (loyers de toute la France)
Écrit : site/loyers_fr.json   chaque ligne devient [code, nom, dép., loyer, nuit, garde]
        site/vie.json         arrivées, métiers recherchés, voisins de nuit, repères nationaux

Sources, toutes ouvertes et sans clé :
  Insee, base flux de mobilité résidentielle (recensement)       qui s'est installé ici, et d'où
  Cerema, cartographie des pratiques d'éclairage nocturne        lumière vue du satellite, par commune
  Caf (CNAF), taux de couverture de l'accueil du jeune enfant    places pour 100 enfants de moins de 3 ans
  France Travail, enquête Besoins en main-d'œuvre                projets d'embauche par métier et bassin
  GBIF, observations naturalistes                                animaux de nuit (espèces seulement, jamais les lieux)

Aucune donnée personnelle : effectifs regroupés par région, arrondis à la dizaine, masqués sous 50.
"""
import collections, csv, io, json, os, re, sqlite3, sys, time, urllib.parse, urllib.request, zipfile

SRC = {
    "migrations": ("https://www.insee.fr/fr/statistiques/fichier/8998241/base-flux-mobilite-residentielle-2023_csv.zip", 2023),
    "nuit": ("https://static.data.gouv.fr/resources/cartographie-nationale-des-pratiques-declairage-nocturne/20260615-080637/carte-extinction-maille-communale-2026.gpkg", 2025),
    "bmo": ("https://www.francetravail.org/files/live/sites/peorg/files/documents/Statistiques-et-analyses/Open-data/BMO/Base-open-data-BMO-2026.xlsx", 2026),
    "communes": ("https://geo.api.gouv.fr/communes?fields=code,codeEpci&format=json", None),
    "garde_epci": ("https://data.caf.fr/api/explore/v2.1/catalog/datasets/txcouv_pe_epci/exports/json?where=annee%3D2024", 2024),
    "garde_com": ("https://data.caf.fr/api/explore/v2.1/catalog/datasets/txcouv_pe_com/exports/json?where=annee%3D2024", 2024),
    "garde_nat": ("https://data.caf.fr/api/explore/v2.1/catalog/datasets/txcouv_pe_nat/records?limit=20", 2024),
}
JEU = {"nuit": "683ef7d1be0f78757411a7fd", "bmo": "561fa564c751df4f2acdbb48"}   # jeux data.gouv suivis d'une édition à l'autre
SEUIL = 50        # en dessous, l'effectif d'une région n'est pas publié (estimation trop fragile)
GRAND_PARIS = "200054781"   # métropole trop vaste pour être parlante : on prend la commune
REGIONS = {
    "Île-de-France": "75 77 78 91 92 93 94 95", "Centre-Val de Loire": "18 28 36 37 41 45",
    "Bourgogne-Franche-Comté": "21 25 39 58 70 71 89 90", "Normandie": "14 27 50 61 76",
    "Hauts-de-France": "02 59 60 62 80", "Grand Est": "08 10 51 52 54 55 57 67 68 88",
    "Pays de la Loire": "44 49 53 72 85", "Bretagne": "22 29 35 56",
    "Nouvelle-Aquitaine": "16 17 19 23 24 33 40 47 64 79 86 87",
    "Occitanie": "09 11 12 30 31 32 34 46 48 65 66 81 82",
    "Auvergne-Rhône-Alpes": "01 03 07 15 26 38 42 43 63 69 73 74",
    "Provence-Alpes-Côte d'Azur": "04 05 06 13 83 84", "Corse": "2A 2B",
    "Outre-mer": "97", "Étranger": "99",
}
REG = {d: r for r, ds in REGIONS.items() for d in ds.split()}
NUIT_ESPECES = [   # nom scientifique, nom courant, verbe d'accroche ; l'ordre est celui de l'affichage
    ("Strix aluco", "la chouette hulotte"), ("Tyto alba", "l'effraie des clochers"), ("Athene noctua", "la chevêche d'Athéna"),
    ("Luscinia megarhynchos", "le rossignol philomèle"), ("Castor fiber", "le castor"), ("Erinaceus europaeus", "le hérisson"),
    ("Caprimulgus europaeus", "l'engoulevent"), ("Cervus elaphus", "le cerf"), ("Lampyris noctiluca", "le ver luisant"),
]


def telecharger(cle, cache):
    url = SRC[cle][0]
    p = os.path.join(cache, cle + os.path.splitext(urllib.parse.urlparse(url).path)[1])
    if not os.path.exists(p) or os.path.getsize(p) < 100:
        print("· téléchargement :", cle)
        for essai in range(4):
            try:
                r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "vivre-dans-un-territoire"}), timeout=300)
                with open(p, "wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                break
            except OSError as e:
                if essai == 3:
                    sys.exit(f"· ⚠ {cle} : téléchargement impossible ({e})")
                time.sleep(2 ** (essai + 1))
    return p


def js(u):
    for essai in range(4):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "vivre-dans-un-territoire"}), timeout=60).read())
        except (OSError, ValueError):
            time.sleep(2 ** (essai + 1))
    return {}


def dernieres_editions():
    """Remplace dans SRC l'adresse et l'année par celles de la dernière édition publiée. En cas de doute, garde l'existant."""
    for cle, motif, ext in (("nuit", r"(20\d\d)", ".gpkg"), ("bmo", r"BMO\D*(20\d\d)", ".xlsx")):
        L = []
        for r in (js(f"https://www.data.gouv.fr/api/1/datasets/{JEU[cle]}/").get("resources") or []):
            m = re.search(motif, r.get("title") or "")
            if m and (r.get("url") or "").lower().endswith(ext) and r["url"].startswith("https://"):
                L.append((int(m.group(1)), r["url"]))
        if L:
            an, url = max(L)
            SRC[cle] = (url, an if cle == "bmo" else SRC["nuit"][1])   # l'année de la nuit est relue dans le fichier
    r = js("https://data.caf.fr/api/explore/v2.1/catalog/datasets/txcouv_pe_epci/records?select=max(annee)%20as%20a&limit=1").get("results") or [{}]
    an = r[0].get("a")
    if an and int(an) >= SRC["garde_epci"][1]:
        for cle in ("garde_epci", "garde_com"):
            SRC[cle] = (re.sub(r"annee%3D\d{4}", f"annee%3D{int(an)}", SRC[cle][0]), int(an))
        SRC["garde_nat"] = (SRC["garde_nat"][0], int(an))


def editions(site):
    """Sources annuelles dont l'adresse change à chaque édition : on signale, une personne reprend."""
    out, an = [], time.gmtime().tm_year
    fige = (json.load(open(os.path.join(site, "data.json"), encoding="utf-8")).get("fige") or "")
    r = js("https://www.data.gouv.fr/api/1/datasets/685d96280b33ade4e263425f/").get("resources") or []
    vus = [int(m.group(1)) for x in r for m in [re.search(r"_(20\d\d)_CSV", x.get("url") or "")] if m]
    out.append({"lib": "Nouveaux habitants (Insee)", "utilise": str(SRC["migrations"][1]),
                "nouvelle": str(max(vus)) if vus and max(vus) > SRC["migrations"][1] else ""})
    loyers = 2025
    d = js("https://www.data.gouv.fr/api/1/datasets/?q=" + urllib.parse.quote("carte des loyers indicateurs de loyers d'annonce par commune") + "&page_size=20").get("data") or []
    vus = [int(m.group(1)) for x in d if "loyer" in (x.get("title") or "").lower() for m in [re.search(r"en (20\d\d)", x["title"])] if m]
    out.append({"lib": "Carte des loyers", "utilise": str(loyers), "nouvelle": str(max(vus)) if vus and max(vus) > loyers else ""})
    try:
        age = (time.time() - time.mktime(time.strptime(fige, "%Y-%m-%d"))) / 86400
    except ValueError:
        age = 0
    out.append({"lib": "Photographie des données de référence (écoles, commerces, horaires des mairies, transports…)", "utilise": fige,
                "nouvelle": f"plus de {int(age // 30)} mois : à refaire" if age > 183 else ""})
    return out


def lire_xlsx(p):
    """Lecture d'un tableur avec la bibliothèque standard seulement (rien à installer sur le robot)."""
    import xml.etree.ElementTree as X
    N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    z = zipfile.ZipFile(p)
    com = ["".join(t.text or "" for t in si.iter(N + "t")) for si in X.parse(z.open("xl/sharedStrings.xml")).getroot()] if "xl/sharedStrings.xml" in z.namelist() else []
    feuille = max((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: z.getinfo(n).file_size)
    for _, e in X.iterparse(z.open(feuille)):
        if e.tag != N + "row":
            continue
        L = []
        for c in e:
            col = 0
            for ch in re.match(r"[A-Z]+", c.get("r") or "A").group(0):
                col = col * 26 + ord(ch) - 64
            while len(L) < col - 1:
                L.append(None)
            v, t = c.find(N + "v"), c.get("t")
            L.append(com[int(v.text)] if t == "s" and v is not None else "".join(x.text or "" for x in c.iter(N + "t")) if t == "inlineStr" else v.text if v is not None else None)
        yield L
        e.clear()


def lumiere(p):
    """Moyenne annuelle de la lumière mesurée par satellite au-dessus de chaque commune (nW/cm²/sr)."""
    c = sqlite3.connect(p)
    mois = [x[1] for x in c.execute("pragma table_info(vecteur_extinction_communes)") if re.fullmatch(r"20\d\d-\d\d", x[1])]
    an = max(int(a) for a in {m[:4] for m in mois} if sum(m[:4] == a for m in mois) == 12)
    SRC["nuit"] = (SRC["nuit"][0], an)
    cols = ",".join(f'"{an}-{m:02d}"' for m in range(1, 13))
    out = {}
    for r in c.execute(f"select code_insee,{cols} from vecteur_extinction_communes"):
        v = [x for x in r[1:] if x is not None and x >= 0]
        if len(v) >= 6:
            out[r[0]] = round(sum(v) / len(v), 2)
    for arr, com in [(f"751{i:02d}", "75056") for i in range(1, 21)] + [(f"6938{i}", "69123") for i in range(1, 10)] + [(f"132{i:02d}", "13055") for i in range(1, 17)]:
        if com in out:
            out[arr] = out[com]
    return out


def garde(cache):
    epci = {x["numepci"]: x["txcouv_epci"] for x in json.load(open(telecharger("garde_epci", cache), encoding="utf-8"))}
    com = {x["numcom"]: x["txcouv_com"] for x in json.load(open(telecharger("garde_com", cache), encoding="utf-8"))}
    appart = {x["code"]: x.get("codeEpci") for x in json.load(open(telecharger("communes", cache), encoding="utf-8"))}
    if sum(1 for e in appart.values() if e) < 30000:        # sans intercommunalité, le taux de la seule commune serait pris partout
        sys.exit("Format changé : colonne introuvable dans la source « communes et intercommunalités » : codeEpci")
    nat = [x for x in js(SRC["garde_nat"][0])["results"] if str(x["annee"]) == str(SRC["garde_nat"][1])][0]["txcouv_nat"]

    def lire(code):
        e = appart.get(code)
        if e and e != GRAND_PARIS and epci.get(e) is not None:
            return round(epci[e])
        return round(com[code]) if com.get(code) is not None else None
    return lire, round(nat)


def arrivees(p, ici):
    with zipfile.ZipFile(p) as z:
        nom = max(z.namelist(), key=lambda n: z.getinfo(n).file_size)
        R = csv.reader(io.TextIOWrapper(z.open(nom), "utf-8-sig"), delimiter=";")
        h = next(R)
        iv = next(k for k, x in enumerate(h) if x.startswith("NBFLUX"))
        ia, io_ = h.index("CODGEO"), h.index("DCRAN")
        tot, reg, communes, dep = 0, collections.Counter(), set(), collections.Counter()
        for r in R:
            if r[ia] in ici and r[io_] not in ici:
                v = float(r[iv].replace(",", "."))
                tot += v
                d = r[io_][:2]
                reg[REG.get(d, "Autre")] += v
                dep[d] += v
                if d != "99":
                    communes.add(r[io_])
    d10 = lambda v: int(round(v / 10) * 10)
    return {"an": SRC["migrations"][1], "tot": d10(tot), "com": len(communes),
            "reg": {k: d10(v) for k, v in reg.most_common() if v >= SEUIL},
            "dep": {k: d10(v) for k, v in dep.most_common() if v >= SEUIL and k != "99"}}


def metiers(p, bassins):
    it = lire_xlsx(p)
    h = next(x for x in it if "Nom métier BMO" in x)
    ix = {k: h.index(k) for k in ("Nom métier BMO", "met", "xmet", "smet", "Famille_met")}
    ib = next(k for k, x in enumerate(h) if re.fullmatch(r"BE\d\d", str(x)))
    n = lambda x: int(float(x)) if re.fullmatch(r"\d+(\.\d+)?", str(x)) else 0
    L = collections.defaultdict(list)
    for r in it:
        r += [None] * (len(h) - len(r))
        if str(r[ib]) in bassins:
            L[str(r[ib])].append([r[ix["Nom métier BMO"]], n(r[ix["met"]]), n(r[ix["xmet"]]), n(r[ix["smet"]]), str(r[ix["Famille_met"]])])
    out = []
    for code, nom in bassins.items():
        m = sorted((x for x in L[code] if x[1] >= 5), key=lambda x: -x[1])
        if not m:
            sys.exit(f"· ⚠ bassin {code} introuvable dans l'enquête")
        out.append({"n": nom, "tot": int(round(sum(x[1] for x in m) / 10) * 10), "m": m})
    return {"an": SRC["bmo"][1], "bassins": out}


def voisins(communes):
    pts = [q for c in communes for q in ((c["lat"], c["lon"]),)]
    b = (min(p[0] for p in pts) - .04, max(p[0] for p in pts) + .04, min(p[1] for p in pts) - .06, max(p[1] for p in pts) + .06)
    out = []
    for sc, fr in NUIT_ESPECES:
        k = js("https://api.gbif.org/v1/species/match?name=" + urllib.parse.quote(sc)).get("usageKey")
        if not k:
            continue
        n = js(f"https://api.gbif.org/v1/occurrence/search?country=FR&year=2016,2026&limit=0&taxonKey={k}"
               f"&decimalLatitude={b[0]:.3f},{b[1]:.3f}&decimalLongitude={b[2]:.3f},{b[3]:.3f}").get("count") or 0
        print("   ", fr, n)
        if n >= 5:
            out.append(fr)
    return out


def anormal(avant, V):
    """Un résultat très différent du précédent n'est pas publié : quelqu'un doit regarder."""
    pb = []
    a, b = avant.get("nuit", {}).get("c") or {}, V["nuit"]["c"]
    if len(b) < len(a) * .9:
        pb.append("communes sans mesure de nuit")
    if a and sum(b.values()) > 3 * sum(a.values()) + 1:
        pb.append("lumière trois fois plus forte")
    x, y = sum(z["tot"] for z in avant.get("bmo", {}).get("bassins", [])), sum(z["tot"] for z in V["bmo"]["bassins"])
    if x and not .4 < y / x < 2.5:
        pb.append(f"projets d'embauche passés de {x} à {y}")
    x, y = avant.get("garde_n") or 0, V.get("garde_n") or 0
    if x and y < x * .9:
        pb.append(f"garde d'enfants : {y} communes renseignées au lieu de {x}")
    if not 20 <= V["garde"]["fr"] <= 100:
        pb.append("moyenne française de garde invraisemblable")
    return pb


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    if "--auto" not in sys.argv:
        return fabriquer()
    ici = os.path.dirname(os.path.abspath(__file__))
    for d in (os.path.join(ici, "..", "robot"), os.path.join(ici, "robot")):
        if os.path.exists(os.path.join(d, "journal.py")):
            sys.path.insert(0, d)
    import journal
    site = sys.argv[1]
    try:
        dernieres_editions()
        chg = fabriquer()
        journal.noter(site, "vie", True, chg={"ajouts": 0, "retraits": 0, "modifs": chg})
    except (SystemExit, Exception) as e:
        print("· ⚠", e)
        journal.noter(site, "vie", False, str(e))
    E = journal.lire(site)
    ed = editions(site)
    E["editions"] = ed
    E["mensuel"] = time.strftime("%Y-%m", time.gmtime())
    journal.ecrire(site, E)
    print("· éditions :", ed)


def fabriquer():
    site, cfg = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
    cache = sys.argv[sys.argv.index("--cache") + 1] if "--cache" in sys.argv else os.path.join(os.path.expanduser("~"), ".cache", "vivre-dans")
    os.makedirs(cache, exist_ok=True)
    D = json.load(open(os.path.join(site, "data.json"), encoding="utf-8"))
    ici = {c["i"] for c in D["communes"]}

    lum = lumiere(telecharger("nuit", cache))
    lire_garde, nat = garde(cache)
    pl = os.path.join(site, "loyers_fr.json")
    LF = json.load(open(pl, encoding="utf-8"))
    LF = [x[:4] + [lum.get(x[0]), lire_garde(x[0])] for x in LF]
    sans = sum(1 for x in LF if x[4] is None)
    print(f"· loyers_fr.json : {len(LF)} communes, lumière absente pour {sans}, garde absente pour {sum(1 for x in LF if x[5] is None)}")
    if sans > len(LF) * .05:
        sys.exit("· ⚠ trop de communes sans mesure de lumière : fichier non écrit")
    manque = [c["n"] for c in D["communes"] if c["i"] not in lum]
    if manque:
        print("· sans mesure de nuit :", ", ".join(manque))

    V = {"maj": time.strftime("%Y-%m-%d"), "nom": cfg["dans"], "garde": {"an": SRC["garde_epci"][1], "fr": nat},
         "nuit": {"an": SRC["nuit"][1], "c": {i: lum[i] for i in sorted(ici) if i in lum}},
         "arr": arrivees(telecharger("migrations", cache), ici),
         "bmo": metiers(telecharger("bmo", cache), cfg["bassins"]),
         "faune": voisins(D["communes"]), "garde_n": sum(1 for x in LF if x[5] is not None)}
    if not 20 <= V["arr"]["tot"] or not V["nuit"]["c"]:
        sys.exit("· ⚠ résultats anormaux : fichiers non écrits")
    pv = os.path.join(site, "vie.json")
    avant = json.load(open(pv, encoding="utf-8")) if os.path.exists(pv) else {}
    if avant:
        pb = anormal(avant, V)
        if pb and "--auto" in sys.argv:
            sys.exit("Baisse anormale ou résultat inattendu : " + ", ".join(pb))
        for k in ("bmo", "faune"):           # une source muette ne vide pas l'affichage
            V[k] = V[k] or avant.get(k)
    sans_date = lambda v: {k: x for k, x in v.items() if k != "maj"}
    n = sum(1 for k in V if k != "maj" and V[k] != avant.get(k)) + (LF != json.load(open(pl, encoding="utf-8")))
    if avant and sans_date(avant) == sans_date(V) and n == 0:
        print("· rien de nouveau")
        return 0
    for p, x in ((pl, LF), (pv, V)):
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(x, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(p + ".tmp", p)
    print("· vie.json :", V["arr"], [(b["n"], b["tot"], len(b["m"])) for b in V["bmo"]["bassins"]], V["faune"])
    return n


if __name__ == "__main__":
    main()
