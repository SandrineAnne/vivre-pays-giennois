#!/usr/bin/env python3
"""
Construit les données de référence d'un territoire « Vivre dans… » à partir des sources publiques.

    python3 construire.py territoire.json [étape …]

territoire.json décrit le territoire (EPCI, département, pôles…). Chaque étape met en cache
ses téléchargements dans src/ ; « assembler » produit site/data.json et site/adresses.json.
Version de travail : les chemins des fichiers départementaux (DVF, BAN, FINESS, carte scolaire, GTFS…)
sont à indiquer dans territoire.json avant de l'utiliser ailleurs que sur le poste qui l'a produite.
Sans argument, toutes les étapes sont jouées dans l'ordre. Bibliothèque standard + pyarrow (assos).
"""
import csv, gzip, io, json, math, os, re, statistics as st, subprocess, sys, time, urllib.parse, zipfile
from collections import Counter, defaultdict

CFG = json.load(open(sys.argv[1], encoding="utf-8"))
BASE = os.path.dirname(os.path.abspath(sys.argv[1]))
SRC = os.path.join(BASE, "src"); OUT = os.path.join(BASE, "site")
COMMUN = CFG.get("commun", "/home/claude/geo/src")       # fichiers départementaux déjà téléchargés
os.makedirs(SRC, exist_ok=True); os.makedirs(OUT, exist_ok=True)
DEP = CFG["dep"]

def log(*a): print("·", *a, flush=True)
def get(url, tries=6, raw=False, timeout=120):
    for i in range(tries):
        r = subprocess.run(["curl", "-s", "-L", "-m", str(timeout), "-A", "CD45-prototype/1.0", url], capture_output=True)
        if r.stdout:
            if raw: return r.stdout
            try: return json.loads(r.stdout)
            except Exception: pass
        time.sleep(3 + 3 * i)
    raise SystemExit("échec : " + url[:160])
def cache(nom, fn):
    p = os.path.join(SRC, nom)
    if os.path.exists(p): return json.load(open(p, encoding="utf-8"))
    d = fn(); json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False); return d
def wfs(typ, cql, props=None):
    q = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": typ, "OUTPUTFORMAT": "application/json",
         "SRSNAME": "EPSG:4326", "CQL_FILTER": cql, "COUNT": 5000}
    if props: q["PROPERTYNAME"] = props
    return get("https://data.geopf.fr/wfs/ows?" + urllib.parse.urlencode(q))
def ods(base, ds, where, select=None):
    q = {"where": where, "limit": -1}
    if select: q["select"] = select
    return get(f"{base}/api/explore/v2.1/catalog/datasets/{ds}/exports/json?" + urllib.parse.urlencode(q))
ODS = "https://public.opendatasoft.com"; EDU = "https://data.education.gouv.fr"

# ---------------------------------------------------------------- géométrie
def rdp(pts, eps):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; dx, dy = b[0] - a[0], b[1] - a[1]; n = math.hypot(dx, dy) or 1e-12
    dmax, idx = 0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + b[0] * a[1] - b[1] * a[0]) / n
        if d > dmax: dmax, idx = d, i
    if dmax > eps: return rdp(pts[:idx + 1], eps)[:-1] + rdp(pts[idx:], eps)
    return [a, b]
def rdp_anneau(r, eps):
    k = max(range(len(r)), key=lambda i: (r[i][0] - r[0][0]) ** 2 + (r[i][1] - r[0][1]) ** 2)
    return rdp(r[:k + 1], eps)[:-1] + rdp(r[k:], eps)
def anneau_principal(g):
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    def aire(r): return abs(sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1))) / 2
    return max((p[0] for p in polys), key=aire)
def dans(pt, ring):
    x, y = pt; c = False
    for i in range(len(ring) - 1):
        (x1, y1), (x2, y2) = ring[i], ring[i + 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c
def km(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2)); return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * k)

# ---------------------------------------------------------------- étapes
def communes():
    def f():
        cql = " OR ".join(f"codes_siren_des_epci LIKE '%{s}%'" for s in CFG["epci"])
        return wfs("BDTOPO_V3:commune", cql)
    fc = cache("communes.json", f)
    return sorted(fc["features"], key=lambda x: x["properties"]["nom_officiel"])
FEATS = None
def codes():
    global FEATS
    if FEATS is None: FEATS = communes()
    return [x["properties"]["code_insee"] for x in FEATS]
def bbox(marge=0.0):
    xs = [p[0] for f in FEATS for p in anneau_principal(f["geometry"])]; ys = [p[1] for f in FEATS for p in anneau_principal(f["geometry"])]
    return min(xs) - marge, min(ys) - marge, max(xs) + marge, max(ys) + marge
def inl(cs): return ",".join(f'"{c}"' for c in cs)

def telecharger():
    cs = codes(); I = inl(cs); x0, y0, x1, y1 = bbox(0.02); ring = CFG.get("anneau", [])
    cache("zai.json", lambda: wfs("BDTOPO_V3:zone_d_activite_ou_d_interet", f"insee_commune IN ({','.join(repr(c) for c in cs)})"))
    cache("transp.json", lambda: wfs("BDTOPO_V3:equipement_de_transport", f"BBOX(geometrie,{y0-.1},{x0-.1},{y1+.1},{x1+.1}) AND nature LIKE 'Gare%'"))
    cache("loire.json", lambda: wfs("BDTOPO_V3:troncon_hydrographique", f"BBOX(geometrie,{y0-.05},{x0-.15},{y1+.05},{x1+.15}) AND cpx_toponyme_de_cours_d_eau='la Loire'"))
    for k, ds in {"sante_ps": "annuaire-des-professionnels-de-sante"}.items():
        cache(k + ".json", lambda ds=ds: ods(ODS, ds, f"code_commune in ({I})"))
    for k, ds in {"osm_health": "osm-france-healthcare", "osm_shop": "osm-france-shop-craft-office", "osm_food": "osm-france-food-service",
                  "osm_sport": "osm-france-sport-facility", "osm_lib": "osm-france-library", "osm_cine": "osm-france-cinema",
                  "osm_play": "osm-france-playground", "osm_hist": "osm-france-historic", "osm_acc": "osm-france-tourism-accommodation",
                  "osm_irve": "osm-france-charging-station", "osm_bank": "osm-france-bank", "osm_pub": "osm-france-public-service",
                  "osm_dae": "osm-france-defibrillator", "osm_velo": "osm-france-bicycle-parking", "osm_eau": "osm-france-drinking-water"}.items():
        cache(k + ".json", lambda ds=ds: ods(ODS, ds, f"meta_code_com in ({I})"))
    # établissements scolaires : territoire + lycées et cinémas de l'anneau (métropole voisine)
    cache("educ.json", lambda: ods(EDU, "fr-en-annuaire-education", f"code_commune in ({inl(cs + ring)}) and etat=\"OUVERT\""))
    cache("annuaire.json", lambda: get("https://api-lannuaire.service-public.fr/api/explore/v2.1/catalog/datasets/api-lannuaire-administration/exports/json?" + urllib.parse.urlencode({"where": f"code_insee_commune in ({I})", "limit": -1})))
    def risques():
        return {c: get(f"https://georisques.gouv.fr/api/v1/gaspar/risques?code_insee={c}") for c in cs}
    cache("risques.json", risques)
    def eau():
        o = {}
        for c in cs:
            d = get(f"https://hubeau.eaufrance.fr/api/v1/qualite_eau_potable/resultats_dis?code_commune={c}&size=20&sort=desc&fields=date_prelevement,conclusion_conformite_prelevement,conformite_limites_bact_prelevement,conformite_limites_pc_prelevement,nom_distributeur,nom_uge")
            o[c] = d.get("data")
        return o
    cache("eau.json", eau)
    def dpe():
        o = {}
        for c in cs:
            u = "https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant/values_agg?" + urllib.parse.urlencode({"field": "etiquette_dpe", "qs": f"code_insee_ban:{c}", "agg_size": 10, "size": 0})
            d = get(u); a = {x["value"]: x["total"] for x in d.get("aggs", [])}
            o[c] = [sum(a.values()), a.get("F", 0) + a.get("G", 0), a.get("A", 0) + a.get("B", 0) + a.get("C", 0)]
        return o
    cache("dpe.json", dpe)
    uais = [e["identifiant_de_l_etablissement"] for e in json.load(open(os.path.join(SRC, "educ.json")))]
    U = inl(uais)
    cache("ivac.json", lambda: ods(EDU, "fr-en-indicateurs-valeur-ajoutee-colleges", f"uai in ({U}) and session=date'2025'"))
    cache("lgt.json", lambda: ods(EDU, "fr-en-indicateurs-de-resultat-des-lycees-gt_v2", f"uai in ({U}) and annee=date'2025'"))
    cache("eff.json", lambda: ods(EDU, "fr-en-ecoles-effectifs-nb_classes", f"code_commune_insee in ({I}) and rentree_scolaire=date'2025'"))
    log("téléchargements faits")

def tuiles():
    """Tuiles Plan IGN des niveaux 9 à 12 sur l'emprise (copiées sur le site)."""
    x0, y0, x1, y1 = bbox(0.06); n = 0
    def tx(lon, z): return int((lon + 180) / 360 * 2 ** z)
    def ty(lat, z): r = math.radians(lat); return int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z)
    from PIL import Image
    for z in range(9, 13):
        for x in range(tx(x0, z), tx(x1, z) + 1):
            for y in range(ty(y1, z), ty(y0, z) + 1):
                p = os.path.join(OUT, "tiles", str(z), str(x)); os.makedirs(p, exist_ok=True); f = os.path.join(p, f"{y}.webp")
                if os.path.exists(f): continue
                b = get(f"https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&TILEMATRIXSET=PM&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=image/png", raw=True)
                Image.open(io.BytesIO(b)).save(f, "WEBP", quality=72); n += 1
    log("tuiles", n)

# ---------------------------------------------------------------- assemblage
def assembler():
    cs = codes(); S = set(cs); ring = set(CFG.get("anneau", []))
    J = lambda n: json.load(open(os.path.join(SRC, n), encoding="utf-8"))
    zai = J("zai.json")["features"]
    mairies = {f["properties"]["insee_commune"]: f for f in zai if f["properties"]["nature"] == "Mairie"}
    def centre(f):
        g = f["geometry"]; c = g["coordinates"]
        while isinstance(c[0], list): c = c[0]
        return round(c[1], 5), round(c[0], 5)
    # --- loyers
    lf = {r[0]: r[3] for r in json.load(open(CFG["loyers_fr"], encoding="utf-8"))}
    lapp = CFG.get("loyers_app", {})
    # --- DVF (2023-2025)
    mut = defaultdict(list)
    for y in (2023, 2024, 2025):
        for r in csv.DictReader(gzip.open(os.path.join(COMMUN, f"dvf{y}.csv.gz"), "rt")):
            if r["code_commune"] in S and r["nature_mutation"] == "Vente": mut[r["id_mutation"]].append(r)
    mai, app = defaultdict(list), defaultdict(list)
    for v in mut.values():
        types = [x["type_local"] for x in v if x["type_local"] in ("Maison", "Appartement")]
        if len(types) != 1 or not v[0]["valeur_fonciere"]: continue
        x = next(x for x in v if x["type_local"] == types[0]); s = float(x["surface_reelle_bati"] or 0); p = float(v[0]["valeur_fonciere"])
        if s < 15 or p < 15000: continue
        (mai if types[0] == "Maison" else app)[x["code_commune"]].append((p, s))
    # --- fibre
    fib = {}
    for r in csv.DictReader(open(os.path.join(COMMUN, "arcep_techno.csv"), encoding="utf-8"), delimiter=";"):
        if r["code_insee"] in S and r["type"] == "all" and int(r["nbr"] or 0): fib[r["code_insee"]] = round(int(r["elig_ftth"]) / int(r["nbr"]) * 100)
    rq, eau, dpe = J("risques.json"), J("eau.json"), J("dpe.json")
    def risques(c):
        d = rq.get(c) or {}; out = []
        for x in (d.get("data") or [{}])[0].get("risques_detail", []):
            if len(x["num_risque"]) == 2 and x["libelle_risque_long"] not in out: out.append(x["libelle_risque_long"])
        return out
    def eaux(c):
        l = [x for x in (eau.get(c) or []) if x.get("conclusion_conformite_prelevement")]
        if not l: return None
        x = l[0]; ok = x.get("conformite_limites_bact_prelevement") != "N" and x.get("conformite_limites_pc_prelevement") != "N"
        return [x["date_prelevement"][:10], ok, x.get("nom_distributeur") or ""]
    com = []
    for f in FEATS:
        p = f["properties"]; c = p["code_insee"]; ring_ = anneau_principal(f["geometry"])
        g = {"type": "Polygon", "coordinates": [[[round(a, 5), round(b, 5)] for a, b in rdp_anneau(ring_, CFG.get("simplif", 0.0012))]]}
        lat, lon = centre(mairies[c]) if c in mairies else (round(sum(y for _, y in ring_) / len(ring_), 5), round(sum(x for x, _ in ring_) / len(ring_), 5))
        e = next(v[0] for k, v in CFG["epci"].items() if k in (p["codes_siren_des_epci"] or ""))
        d = {"i": c, "n": p["nom_officiel"], "e": e, "p": p["population"], "cp": p["code_postal"], "lat": lat, "lon": lon, "g": g}
        if c in lf: d["ly"] = [lapp.get(c), lf[c]]
        m, a = mai.get(c, []), app.get(c, [])
        if m: d["dvf"] = [int(round(st.median(x[0] for x in m), -3)), int(st.median(x[0] / x[1] for x in m)), int(st.median(x[1] for x in m)),
                          int(st.median(x[0] / x[1] for x in a)) if len(a) >= 5 else None, len(m)]
        if c in fib: d["fib"] = fib[c]
        r_ = risques(c)
        if r_: d["rq"] = r_
        w = eaux(c)
        if w: d["eau"] = w
        if dpe.get(c) and dpe[c][0]: d["dpe"] = dpe[c]
        com.append(d)
    rings = {c["i"]: c["g"]["coordinates"][0] for c in com}
    def ou(lat, lon):
        for c, r in rings.items():
            if dans((lon, lat), r): return c
        return None
    # --- écoles
    ecoles = []
    for e in J("educ.json"):
        if e.get("latitude") is None: continue
        t = e["type_etablissement"]; n = e["nom_etablissement"]; c = e["code_commune"]
        if t == "Ecole": k = "M" if (e.get("ecole_maternelle") and not e.get("ecole_elementaire")) else "E"
        elif t == "Collège": k = "C"
        elif t == "Lycée": k = "L"
        else: continue
        if c not in S and not (c in ring and k == "L"): continue
        n = n.replace("Ecole", "École").replace("ecole", "école")
        if n.lower() in ("école primaire", "école élémentaire", "école maternelle") or n == "École primaire publique": n = n.split(" publique")[0]
        ecoles.append([k, n, 1 if e["statut_public_prive"] == "Privé" else 0, e.get("adresse_1") or "", e["code_commune"],
                       round(e["latitude"], 5), round(e["longitude"], 5), 1, e["identifiant_de_l_etablissement"]] + ([e["nom_commune"]] if c not in S else []))
    # --- équipements (BD TOPO)
    CAT = CFG["equip_cat"]
    equip = []
    for f in zai:
        p = f["properties"]
        if p["etat_de_l_objet"] != "En service" or p["insee_commune"] not in S: continue
        k = CAT.get(p["nature"])
        if not k: continue
        nom = p["toponyme"] or p["nature"]
        if p["nature"] == "Mairie" and not p["toponyme"]: nom = "Mairie de " + next(c["n"] for c in com if c["i"] == p["insee_commune"])
        la, lo = centre(f); equip.append([k, p["nature"], nom, la, lo])
    for f in J("transp.json")["features"]:
        p = f["properties"]
        if p["etat_de_l_objet"] != "En service" or "voyageurs" not in p["nature"]: continue
        if CFG.get("gares_filtre") and not re.search(CFG["gares_filtre"], p["toponyme"] or ""): continue
        la, lo = centre(f); equip.append(["gare", p["nature"], p["toponyme"] or "Gare", la, lo])
    # --- Loire : on chaîne les tronçons
    seg = [[(round(y, 5), round(x, 5)) for x, y, *_ in f["geometry"]["coordinates"]] for f in J("loire.json")["features"]]
    ligne = seg.pop(0) if seg else []
    while seg:
        best = min(range(len(seg)), key=lambda i: min(km(ligne[-1], seg[i][0]), km(ligne[-1], seg[i][-1]), km(ligne[0], seg[i][-1]), km(ligne[0], seg[i][0])))
        s = seg.pop(best); opts = [(km(ligne[-1], s[0]), 0), (km(ligne[-1], s[-1]), 1), (km(ligne[0], s[-1]), 2), (km(ligne[0], s[0]), 3)]
        d, o = min(opts)
        if d > 3: continue
        ligne = ligne + s if o == 0 else ligne + s[::-1] if o == 1 else s + ligne if o == 2 else s[::-1] + ligne
    loire = [[list(p) for p in rdp(ligne, 0.0008)]] if ligne else []
    # --- couches L
    L = defaultdict(list)
    def osm(n): return J(n)
    def pos(x):
        g = x.get("meta_geo_point") or x.get("geo_point_2d") or {}
        return (round(g["lat"], 5), round(g["lon"], 5)) if g else (None, None)
    vus = set()
    for x in J("sante_ps.json"):
        g = x.get("coordonnees") or {}
        if not g or x.get("code_commune") not in S: continue
        cle = (x.get("libelle_profession"), x.get("nom"), x.get("adresse3"), x.get("code_commune"))
        if cle in vus: continue
        vus.add(cle)
        nom = (x.get("nom") or "").title()
        L["ps"].append([x.get("libelle_profession") and x["libelle_profession"].replace("Masseur-kinésithérapeute", "Kinésithérapeute"), nom,
                        " ".join(v for v in (x.get("adresse3"), x.get("code_postal"), x.get("nom_com") or "") if v), x.get("conventionnement") or "",
                        round(g["lat"], 5), round(g["lon"], 5), x["code_commune"], x.get("telephone") or ""])
    FIN = CFG["finess_cat"]
    for x in json.load(open(os.path.join(COMMUN, "finess.json"), encoding="utf-8")):
        c = x.get("com_code"); lab = FIN.get(x.get("libcategetab"))
        if not lab or not x.get("coord") or re.search(r"(?i)institut|formation|lactarium|ifsi|école|ecole|hospitalisation à domicile", x.get("rs") or ""): continue
        if c not in S and not (c in ring and lab in CFG.get("finess_anneau", [])): continue
        L["finess"].append([lab, re.sub(r"\b(D'|De |Du |La |Le |Les |Des |Et )", lambda m: m.group(1).lower(), (x.get("rslongue") or x.get("rs") or "").title()).replace("Chru d'Orleans", "CHU d'Orléans").replace("Chr d'Orleans", "CHU d'Orléans"), x.get("address") or "", round(x["coord"]["lat"], 5), round(x["coord"]["lon"], 5), c, x.get("telephone") or ""])
    MAP = CFG["osm_map"]
    for fichier, regles in MAP.items():
        for x in osm(fichier):
            la, lo = pos(x)
            if la is None or x.get("meta_code_com") not in S: continue
            t = x.get("type") or "null"
            if t not in regles: continue
            couche, lib = regles[t]; extra = x.get("opening_hours") or ""
            if couche == "dae": extra = " · ".join(v for v in (x.get("defibrillator_location"), x.get("opening_hours")) if v)
            if couche == "velo": extra = f"{x['capacity']} places" if x.get("capacity") else ""
            if couche == "eau": extra = "payant" if x.get("fee") == "yes" else ""
            L[couche].append([lib, x.get("name") or "", extra, la, lo, x["meta_code_com"]])
    JOURS = {"Lundi": "lun", "Mardi": "mar", "Mercredi": "mer", "Jeudi": "jeu", "Vendredi": "ven", "Samedi": "sam", "Dimanche": "dim"}
    def horaires(pl):
        try: l = json.loads(pl or "[]")
        except Exception: return ""
        out = []
        for h in l:
            j = JOURS.get(h.get("nom_jour_debut"), ""); j2 = JOURS.get(h.get("nom_jour_fin"), "")
            p = [f"{h[a][:5].replace(':', 'h')}-{h[b][:5].replace(':', 'h')}" for a, b in (("valeur_heure_debut_1", "valeur_heure_fin_1"), ("valeur_heure_debut_2", "valeur_heure_fin_2")) if h.get(a)]
            if j and p: out.append((j if j == j2 or not j2 else f"{j}-{j2}") + " " + ", ".join(p))
        return " ; ".join(out)
    for x in J("annuaire.json"):
        try: a = json.loads(x["adresse"])[0]
        except Exception: continue
        if not a.get("latitude") or x.get("code_insee_commune") not in S: continue
        tel = ""
        try: tel = json.loads(x.get("telephone") or "[]")[0].get("valeur", "")
        except Exception: pass
        try: t = json.loads(x["pivot"])[0]["type_service_local"]
        except Exception: t = ""
        L["sp"].append([CFG["sp_types"].get(t, "Service public"), x["nom"], f"{a.get('numero_voie','')}, {a.get('code_postal','')} {a.get('nom_commune','')}".strip(", "),
                        round(float(a["latitude"]), 5), round(float(a["longitude"]), 5), tel, horaires(x.get("plage_ouverture")), x.get("url_service_public") or "", x["code_insee_commune"]])
    for x in json.load(open(CFG["bnlc"], encoding="utf-8")):
        if x.get("insee") in S and x.get("ouvert", True):
            L["covoit"].append([x.get("type") or "Aire de covoiturage", x.get("nom_lieu"), x.get("nbre_pl") or 0, round(float(x["Ylat"]), 5), round(float(x["Xlong"]), 5), x["insee"]])
    # --- Rémi
    arrets, lignes, trajets = remi(rings, ou)
    # --- carte scolaire
    sect = carte_scolaire(cs, ou)
    # --- résultats et effectifs
    res = {}
    for x in J("ivac.json"):
        res[x["uai"]] = {"an": str(x["session"]), "tx": x.get("taux_de_reussite_g"), "va": x.get("va_du_taux_de_reussite_g"), "acc": x.get("taux_d_acces_6eme_3eme") or x.get("taux_d_acces_6e_3e"), "k": "brevet"}
    for x in J("lgt.json"):
        res[x["uai"]] = {"an": str(x["annee"]), "tx": x.get("taux_reu_brut_gnle"), "va": x.get("va_reu_gnle"), "acc": x.get("taux_acces_2nde"), "men": x.get("taux_men_brut_gnle"), "k": "bac"}
    eff = {}
    for x in J("eff.json"):
        eff[x["numero_ecole"]] = [str(x["rentree_scolaire"])[:4], x.get("nombre_total_eleves"), x.get("nombre_total_classes")]
    # --- associations
    assos = associations(S)
    D = {"communes": com, "ecoles": ecoles, "equip": equip, "arrets": arrets, "lignes": lignes, "maj": CFG["date"], "loire": loire,
         "L": {k: v for k, v in L.items()}, "trains": trains(), "trajets": trajets, "sect": sect, "res": res, "eff": eff,
         "ft": {"maj": None, "ag": [], "off": None, "ev": [], "lbb": [], "majp": {}}, "assos": assos, "fige": CFG["date"], "cfg": CFG.get("robot", {})}
    ancien = os.path.join(OUT, "data.json")
    if os.path.exists(ancien):
        try: D["ft"] = json.load(open(ancien, encoding="utf-8")).get("ft") or D["ft"]
        except Exception: pass
    json.dump(D, open(ancien, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    adresses(cs)
    log("data.json", {k: (len(v) if hasattr(v, "__len__") else v) for k, v in D.items()})

def remi(rings, ou):
    z = zipfile.ZipFile(CFG["gtfs"]) if CFG["gtfs"].endswith(".zip") else None
    def lire(n):
        if z: return csv.DictReader(io.TextIOWrapper(z.open(n), encoding="utf-8-sig"))
        return csv.DictReader(open(os.path.join(CFG["gtfs"], n), encoding="utf-8-sig"))
    stops = {}
    for r in lire("stops.txt"):
        if r.get("location_type", "0") not in ("", "0"): continue
        la, lo = float(r["stop_lat"]), float(r["stop_lon"]); c = ou(la, lo)
        stops[r["stop_id"]] = (r["stop_name"], la, lo, c)
    pref = CFG.get("gtfs_prefixe", "")
    routes = {r["route_id"]: (r["route_short_name"] or r["route_long_name"], r["route_long_name"]) for r in lire("routes.txt") if r["route_id"].startswith(pref)}
    jour = CFG["jour_type"]; wd = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][time.strptime(jour, "%Y%m%d").tm_wday]
    actifs = set()
    for r in lire("calendar.txt"):
        if r["start_date"] <= jour <= r["end_date"] and r[wd] == "1": actifs.add(r["service_id"])
    for r in lire("calendar_dates.txt"):
        if r["date"] == jour: (actifs.add if r["exception_type"] == "1" else actifs.discard)(r["service_id"])
    trips = {r["trip_id"]: r["route_id"] for r in lire("trips.txt") if r["service_id"] in actifs and r["route_id"] in routes}
    par_stop = defaultdict(set); dep = Counter(); seq = defaultdict(list)
    for r in lire("stop_times.txt"):
        t = r["trip_id"]
        if t not in trips: continue
        seq[t].append((int(r["stop_sequence"]), r["stop_id"], r["departure_time"]))
    dest = CFG.get("pole_bus")  # [nom, lat, lon, rayon km] : temps de bus vers la ville centre
    traj = defaultdict(list)
    for t, l in seq.items():
        l.sort(); rid = trips[t]
        for i, (_, s, h) in enumerate(l):
            if s in stops and stops[s][3]:
                par_stop[s].add(rid); dep[s] += 1
        if dest:
            for i, (_, s, h) in enumerate(l):
                if s in stops and stops[s][3]:
                    for _, s2, h2 in l[i + 1:]:
                        if s2 in stops and km((stops[s2][1], stops[s2][2]), (dest[1], dest[2])) < dest[3]:
                            def mn(x): a, b, *_ = x.split(":"); return int(a) * 60 + int(b)
                            traj[stops[s][3]].append((h[:5], mn(h2) - mn(h), routes[rid][0])); break
                    break
    # regroupe les arrêts homonymes d'une même commune
    grp = {}
    for s, (n, la, lo, c) in stops.items():
        if not c or s not in par_stop: continue
        k = (n.strip().lower(), c); g = grp.setdefault(k, [n, la, lo, c, set(), 0, 0]); g[4] |= {routes[r][0] for r in par_stop[s]}; g[5] += dep[s]; g[6] += 1
    arrets = [[n, round(la, 5), round(lo, 5), c, sorted(ls), d] for n, la, lo, c, ls, d, _ in grp.values()]
    lignes = {}
    for k, (court, long_) in routes.items():
        if any(court in a[4] for a in arrets): lignes[court] = long_
    trajets = {}
    for c, l in traj.items():
        l = sorted(set(l))
        if l: trajets[c] = {"n": len(l), "min": min(x[1] for x in l), "med": int(st.median(x[1] for x in l)), "premier": l[0][0], "lignes": sorted({x[2] for x in l})}
    log("Rémi", len(arrets), "arrêts,", len(lignes), "lignes,", len(trajets), "communes reliées au pôle")
    return arrets, lignes, trajets

def trains():
    T = CFG.get("trains")
    if not T: return {}
    z = zipfile.ZipFile(T["gtfs"]); jour = CFG["jour_type"]
    def lire(n): return csv.DictReader(io.TextIOWrapper(z.open(n), encoding="utf-8-sig"))
    names = {r["stop_id"]: r["stop_name"] for r in lire("stops.txt")}
    actifs = {r["service_id"] for r in lire("calendar_dates.txt") if r["date"] == jour and r["exception_type"] == "1"}
    try:
        wd = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][time.strptime(jour, "%Y%m%d").tm_wday]
        for r in lire("calendar.txt"):
            if r["start_date"] <= jour <= r["end_date"] and r[wd] == "1": actifs.add(r["service_id"])
    except KeyError: pass
    trips = {r["trip_id"] for r in lire("trips.txt") if r["service_id"] in actifs}
    seq = defaultdict(list)
    for r in lire("stop_times.txt"):
        if r["trip_id"] in trips: seq[r["trip_id"]].append((int(r["stop_sequence"]), names.get(r["stop_id"], ""), r["departure_time"], r["arrival_time"]))
    def mn(x): a, b, *_ = x.split(":"); return int(a) * 60 + int(b)
    out = {"jour": jour}
    for cle, (a, b) in T["liaisons"].items():
        l = []
        for s in seq.values():
            s.sort(); ia = next((i for i, x in enumerate(s) if re.search(a, x[1])), None); ib = next((i for i, x in enumerate(s) if re.search(b, x[1])), None)
            if ia is not None and ib is not None and ia < ib: l.append([s[ia][2][:5], s[ib][3][:5], mn(s[ib][3]) - mn(s[ia][2])])
        out[cle] = sorted(l)
    return out

def carte_scolaire(cs, ou):
    rows = [r for r in json.load(open(os.path.join(COMMUN, "carte_scolaire.json"), encoding="utf-8")) if r["code_insee"] in cs]
    educ = {e["identifiant_de_l_etablissement"]: e for e in json.load(open(os.path.join(SRC, "educ.json"), encoding="utf-8"))}
    par = defaultdict(set)
    for r in rows: par[r["code_insee"]].add(r["code_rne"])
    manq = [u for s in par.values() for u in s if u not in educ]
    if manq:
        for e in ods(EDU, "fr-en-annuaire-education", f"identifiant_de_l_etablissement in ({inl(manq)})"): educ[e["identifiant_de_l_etablissement"]] = e
    uni = {c: next(iter(s)) for c, s in par.items() if len(s) == 1}
    coll = {}
    for s in par.values():
        for u in s:
            e = educ.get(u)
            if e: coll[u] = [e["nom_etablissement"].replace("College", "Collège"), e["nom_commune"], round(e["latitude"], 5), round(e["longitude"], 5)]
    multi = [c for c, s in par.items() if len(s) > 1]
    if multi: log("ATTENTION : communes à plusieurs collèges, sectorisation à la rue non traitée :", multi)
    return {"uni": uni, "coll": coll, "rl": sorted(coll), "pts": [], "src": "Éducation nationale, carte scolaire des collèges publics"}

def associations(S):
    import pyarrow.parquet as pq
    nom = {d["Identifiant objet social"]: (d["Identifiant objet social parent"], d["Libellé objet social"]) for d in json.load(open(CFG["rna_nomenclature"], encoding="utf-8"))["data"]}
    CAT = {int(k): v for k, v in CFG["assos_cat"].items()}
    t = pq.read_table(CFG["rna"], columns=["titre", "objet_social1", "adrs_codeinsee", "date_creat", "date_disso", "siteweb", "position"],
                      filters=[("adrs_codeinsee", "in", list(S))]).to_pylist()
    out = []
    for r in t:
        if str(r["date_disso"] or "0001")[:4] not in ("0001", "", "None") or r["position"] not in ("A", None): continue
        try: o = int(r["objet_social1"] or 0)
        except ValueError: o = 0
        par, lib = nom.get(o, (o // 1000 * 1000, ""))
        cat = CAT.get(par) or CAT.get(o // 1000 * 1000)
        if not cat: continue
        ti = re.sub(r"\s+", " ", (r["titre"] or "").strip()).title() if (r["titre"] or "").isupper() else (r["titre"] or "").strip()
        out.append([ti, cat, (lib or "").split(",")[0][:40].strip().capitalize(), r["adrs_codeinsee"], int(str(r["date_creat"])[:4]) if r["date_creat"] else None, r["siteweb"] or ""])
    log("associations", len(out)); return out

def adresses(cs):
    voies = defaultdict(list)
    for r in csv.DictReader(gzip.open(CFG["ban"], "rt", encoding="utf-8"), delimiter=";"):
        if r["code_insee"] in cs: voies[(r["code_insee"], r["nom_voie"])].append((r["numero"] + r["rep"], float(r["lon"]), float(r["lat"])))
    idx = {c: i for i, c in enumerate(cs)}; s = []
    def cle(n):
        m = re.match(r"(\d+)", n[0]); return (int(m.group(1)) if m else 0, n[0])
    for (c, v), l in sorted(voies.items()):
        l.sort(key=cle); x0, y0 = round(l[0][1] * 1e5), round(l[0][2] * 1e5); f = []
        for n, lo, la in l: f += [n if not n.isdigit() else n, round(lo * 1e5) - x0, round(la * 1e5) - y0]
        s.append([idx[c], v, x0, y0, f])
    json.dump({"c": cs, "s": s}, open(os.path.join(OUT, "adresses.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    log("adresses", len(s), "voies")

ETAPES = {"telecharger": telecharger, "tuiles": tuiles, "assembler": assembler}
if __name__ == "__main__":
    codes()
    for e in (sys.argv[2:] or list(ETAPES)): ETAPES[e]()
