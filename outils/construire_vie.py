#!/usr/bin/env python3
"""Données de la comparaison « avant / après » et de « votre future nuit » (une fois par an).

    python3 construire_vie.py DOSSIER_DU_SITE vie.config.json [--cache DOSSIER]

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


def lumiere(p):
    """Moyenne 2025 de la lumière mesurée par satellite au-dessus de chaque commune (nW/cm²/sr)."""
    an = SRC["nuit"][1]
    c = sqlite3.connect(p)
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
    import openpyxl
    s = openpyxl.load_workbook(p, read_only=True)[f"BMO_{SRC['bmo'][1]}_open_data"]
    it = s.iter_rows(values_only=True)
    h = list(next(it))
    ix = {k: h.index(k) for k in ("Nom métier BMO", "met", "xmet", "smet", "Famille_met")}
    ib = next(k for k, x in enumerate(h) if re.fullmatch(r"BE\d\d", str(x)))
    n = lambda x: int(float(x)) if re.fullmatch(r"\d+(\.\d+)?", str(x)) else 0
    L = collections.defaultdict(list)
    for r in it:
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


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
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
         "faune": voisins(D["communes"])}
    if not 20 <= V["arr"]["tot"] or not V["nuit"]["c"]:
        sys.exit("· ⚠ résultats anormaux : fichiers non écrits")
    for p, x in ((pl, LF), (os.path.join(site, "vie.json"), V)):
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(x, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(p + ".tmp", p)
    print("· vie.json :", V["arr"], [(b["n"], b["tot"], len(b["m"])) for b in V["bmo"]["bassins"]], V["faune"])


if __name__ == "__main__":
    main()
