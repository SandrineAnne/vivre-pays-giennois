#!/usr/bin/env python3
"""Mise à jour nocturne de deux données « vie pratique », sans clé d'accès :

- prix des carburants station par station (ministère de l'Économie, prix-carburants.gouv.fr,
  jeu « Prix des carburants en France – Flux instantané – v2 » sur data.gouv.fr) ;
- défibrillateurs accessibles au public (Géo'DAE, base nationale des défibrillateurs).

Usage : python3 maj_pratique.py site/data.json

Les deux jeux sont lus par l'API tabulaire de data.gouv.fr (tabular-api.data.gouv.fr),
qui permet de ne demander que les lignes du territoire. Principe prudent, comme pour la
santé : si une source répond mal ou renvoie nettement moins de lignes que la veille, la
version de la veille est gardée pour cette source et le bilan de la nuit le signale.

Aucune donnée personnelle : les stations n'ont pas de nom dans la source (adresse seule) ;
pour les défibrillateurs, seuls le nom du lieu, l'accès et la commune sont gardés, et
seulement ceux déclarés en accès libre.
"""
import json, math, os, re, sys, time, urllib.parse, urllib.request
import forme, journal

API = "https://tabular-api.data.gouv.fr/api/resources/"
CARBU = "edd67f5b-46d0-4663-9de9-e5db1c880160"   # Prix des carburants – flux instantané v2 (CSV)
GEODAE = "edb6a9e1-2f16-4bbf-99e7-c3eb6b90794c"  # Géo'DAE (CSV)
RAYON_KM = 15          # stations gardées autour des communes du territoire
FRAIS_JOURS = 10       # un prix plus ancien que cela n'est pas repris
CARBURANTS = ["Gazole", "E10", "SP95", "SP98", "E85", "GPLc"]


def get(url, essais=4):
    for i in range(essais):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "robot-vivre-dans"}), timeout=90) as r:
                return json.load(r)
        except Exception:
            if i == essais - 1:
                raise
            time.sleep(8 * (i + 1))


def lignes(ressource, filtres, max_pages=60):
    """Toutes les lignes d'une ressource qui répondent aux filtres (API tabulaire, page par page)."""
    url = API + ressource + "/data/?" + urllib.parse.urlencode({**filtres, "page_size": 50})
    out = []
    for _ in range(max_pages):
        rep = get(url)
        out += rep.get("data") or []
        url = (rep.get("links") or {}).get("next")
        if not url:
            break
        time.sleep(0.3)
    return out


def km(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return 111.2 * math.hypot(a[0] - b[0], (a[1] - b[1]) * k)


def nombre(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def coord(v, echelle):
    """Les positions des stations sont données en degrés × 100 000 (parfois déjà en degrés)."""
    x = nombre(v)
    if x is None:
        return None
    return x / echelle if abs(x) > 1000 else x


def ville(v):
    """CHÂTEAUNEUF-SUR-LOIRE → Châteauneuf-sur-Loire ; SAINT-DENIS-DE-L'HOTEL → Saint-Denis-de-l'Hotel."""
    petits = {"sur", "sous", "en", "le", "la", "les", "de", "du", "des", "aux", "lès", "lez", "et", "l", "d"}
    morceaux = re.split(r"([ '’-])", str(v or "").strip().lower())
    return "".join(m if (i and m in petits) else m[:1].upper() + m[1:] for i, m in enumerate(morceaux))


def jour(v):
    return str(v or "")[:10]


def stations(communes, aujourdhui, dossier=None):
    """Stations à moins de RAYON_KM d'une commune, avec leurs prix récents."""
    pts = [(c["lat"], c["lon"]) for c in communes if c.get("lat") is not None]
    if not pts:
        raise RuntimeError("communes sans position dans data.json")
    marge_lat = RAYON_KM / 111.2
    marge_lon = RAYON_KM / (111.2 * math.cos(math.radians(sum(p[0] for p in pts) / len(pts))))
    la0, la1 = min(p[0] for p in pts) - marge_lat, max(p[0] for p in pts) + marge_lat
    lo0, lo1 = min(p[1] for p in pts) - marge_lon, max(p[1] for p in pts) + marge_lon
    brut = lignes(CARBU, {"latitude__greater": int(la0 * 1e5), "latitude__less": int(la1 * 1e5),
                          "longitude__greater": int(lo0 * 1e5), "longitude__less": int(lo1 * 1e5)})
    if not brut:  # repli : par département (si le filtre sur la position n'était pas pris en compte)
        for dep in sorted({c["i"][:2] for c in communes}):
            brut += lignes(CARBU, {"code_departement__exact": dep})
    forme.colonnes(dossier, "carburants", brut, ("id", "latitude", "longitude", "Adresse", "Ville", "Automate 24-24 (oui/non)")
                   + tuple(x for c in CARBURANTS for x in ("Prix " + c, f"Prix {c} mis à jour le")))
    limite = time.strftime("%Y-%m-%d", time.localtime(time.mktime(time.strptime(aujourdhui, "%Y-%m-%d")) - FRAIS_JOURS * 86400))
    out, vus = [], set()
    for x in brut:
        la, lo = coord(x.get("latitude"), 1e5), coord(x.get("longitude"), 1e5)
        if la is None or lo is None or x.get("id") in vus:
            continue
        if min(km((la, lo), p) for p in pts) > RAYON_KM:
            continue
        prix = {}
        for c in CARBURANTS:
            p, d = nombre(x.get("Prix " + c)), jour(x.get(f"Prix {c} mis à jour le"))
            if p and 0.3 < p < 5 and d >= limite:
                prix[c] = [round(p, 3), d]
        if not prix:
            continue
        vus.add(x.get("id"))
        auto = str(x.get("Automate 24-24 (oui/non)") or "").lower() in ("true", "oui", "1")
        out.append([(x.get("Adresse") or "").strip(), ville(x.get("Ville")), round(la, 5), round(lo, 5), prix, auto])
    return out


def defibrillateurs(communes, dossier=None):
    """Défibrillateurs déclarés en fonctionnement et en accès libre, commune par commune."""
    out, vus = [], set()
    brut = [(c, x) for c in communes for x in lignes(GEODAE, {"c_com_insee__exact": c["i"]}, max_pages=10)]
    # c_etat_fonct et c_doublon : sans ces colonnes, un appareil hors service ou compté deux fois serait affiché
    forme.colonnes(dossier, "défibrillateurs", [x for _, x in brut], ("c_lat_coor1", "c_long_coor1", "c_nom", "c_acc", "c_acc_lib", "c_acc_complt", "c_dispo_horaires", "c_etat_fonct", "c_doublon"))
    for c in communes:
        for x in (x for k, x in brut if k is c):
            la, lo = nombre(x.get("c_lat_coor1")), nombre(x.get("c_long_coor1"))
            if la is None or lo is None or str(x.get("c_doublon")).lower() in ("t", "true"):
                continue
            if str(x.get("c_acc_lib")).lower() not in ("t", "true"):
                continue  # pas en accès libre : inutile au public
            if (x.get("c_etat_fonct") or "En fonctionnement") != "En fonctionnement":
                continue
            cle = (round(la, 4), round(lo, 4))
            if cle in vus:
                continue
            vus.add(cle)
            acces = (x.get("c_acc") or "").strip()
            dispo = x.get("c_dispo_horaires") or ""
            extra = " · ".join(v for v in (
                ("accès libre, à l'extérieur" if acces == "Extérieur" else "accès libre, à l'intérieur" if acces == "Intérieur" else "accès libre"),
                ("24 h/24" if "24/7" in dispo else ""),
                ((x.get("c_acc_complt") or "").strip()[:80])) if v)
            nom = (x.get("c_nom") or "").strip()
            out.append(["Défibrillateur", nom[:1].upper() + nom[1:] if nom else "", extra, round(la, 5), round(lo, 5), c["i"]])
    return out


CHG = {}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    dossier = os.path.dirname(os.path.abspath(path))
    D = json.load(open(path, encoding="utf-8"))
    L = D.setdefault("L", {})
    communes = [c for c in D.get("communes", []) if c.get("i")]
    auj = time.strftime("%Y-%m-%d")
    erreurs = {}

    try:
        st = journal.assainir(stations(communes, auj, dossier))
        avant = L.get("carbu") or []
        if len(avant) >= 5 and len(st) < 0.6 * len(avant):
            raise RuntimeError(f"Baisse anormale des stations ({len(avant)} → {len(st)}) : version de la veille gardée.")
        if not st:
            raise RuntimeError("aucune station trouvée autour du territoire")
        forme.vides(avant, st, {"adresse": 0, "ville": 1, "automate ouvert jour et nuit": 5, **{"prix du " + c: (lambda r, c=c: r[4].get(c)) for c in CARBURANTS}})
        CHG["carbu"] = journal.compter(avant, st, cle=lambda r: (r[0], r[1]))
        L["carbu"] = st
        D.setdefault("majs", {})["carbu"] = auj
        print(f"Carburants : {len(st)} stations.")
    except Exception as e:
        erreurs["carbu"] = str(e)

    try:
        dae = journal.assainir(defibrillateurs(communes, dossier))
        avant = L.get("dae") or []
        if len(avant) >= 10 and len(dae) < 0.6 * len(avant):
            raise RuntimeError(f"Baisse anormale des défibrillateurs ({len(avant)} → {len(dae)}) : version de la veille gardée.")
        if not dae:
            raise RuntimeError("aucun défibrillateur trouvé")
        forme.vides(avant, dae, {"nom du lieu": 1, "ouvert 24 h/24": lambda r: "24 h/24" in r[2], "emplacement précis": lambda r: r[2].split(" · ")[1:],
                                 "intérieur ou extérieur": lambda r: "térieur" in r[2]})
        CHG["dae"] = journal.compter(avant, dae, cle=lambda r: (r[3], r[4]))
        L["dae"] = dae
        D.setdefault("majs", {})["dae"] = auj
        print(f"Défibrillateurs : {len(dae)} appareils en accès libre.")
    except Exception as e:
        erreurs["dae"] = str(e)

    if len(erreurs) < 2:
        tmp = path + ".tmp"
        json.dump(D, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    for cle in ("carbu", "dae"):
        if cle in erreurs:
            journal.noter(dossier, cle, False, erreurs[cle])
        else:
            journal.noter(dossier, cle, True, chg=CHG.get(cle))
    if erreurs:
        sys.exit("; ".join(f"{k} : {v}" for k, v in erreurs.items()))


if __name__ == "__main__":
    import journal  # bilan de la nuit (site/etat.json)
    main()
