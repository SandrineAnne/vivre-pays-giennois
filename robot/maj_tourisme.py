#!/usr/bin/env python3
"""Mise à jour nocturne des données touristiques (DATAtourisme) pour un site « Vivre dans… ».

Usage :
    DATATOURISME_KEY=xxxx python3 maj_tourisme.py data.json tourisme.json

Produit un seul fichier tourisme.json avec :
  - ev  : les sorties et événements des 60 prochains jours ;
  - bal : les balades et itinéraires (à pied, à vélo, à cheval, en voiture ou moto) ;
  - poi : les lieux (hébergements, restaurants, sites culturels, loisirs, producteurs, aires de pique-nique…).
Seuls les éléments situés dans les communes du territoire (data.json) sont gardés.

- La clé reste dans une variable d'environnement du serveur, jamais dans le site.
- En cas d'échec, l'ancien fichier est conservé : le site affiche la version de la veille.
- L'API limite à 1 000 requêtes par heure ; ce script en fait une trentaine.
- Bibliothèque standard Python uniquement.
"""
import json, os, sys, time, datetime, urllib.request, urllib.parse, urllib.error
import forme, journal

API = "https://api.datatourisme.fr/v1/"
PAGE, PAUSE, JOURS = 100, 0.4, 60

# catégorie affichée -> types DATAtourisme (le premier qui correspond l'emporte)
CATS = [
    ("restaurant", {"Restaurant", "FoodEstablishment", "BarOrPub", "CafeOrTeahouse", "Brasserie"}),
    ("hebergement", {"Accommodation", "Hotel", "Camping", "Guesthouse", "SelfCateringAccommodation", "HolidayResort"}),
    ("culture", {"CulturalSite", "Museum", "Castle", "ReligiousSite", "TechnicalHeritage", "RemarkableBuilding",
                 "InterpretationCentre", "Theater", "ArtGalleryOrExhibitionGallery"}),
    ("nature", {"NaturalHeritage", "ParkAndGarden", "PicnicArea", "Beach", "RiverPort", "Viewpoint"}),
    ("loisirs", {"SportsAndLeisurePlace", "LeisureSportActivityProvider", "ActivityProvider",
                 "CulturalActivityProvider", "EquipmentRentalShop", "FitnessCenter", "Golf", "Bowling"}),
    ("terroir", {"LocalProductsShop", "Store", "Winery", "FarmhouseInn", "Producer", "Shop", "Market", "LocalBusiness"}),
    ("pratique", {"TouristInformationCenter", "ConvenientService", "ServiceProvider"}),
]
BALADE = [("pied", "WalkingTour"), ("velo", "CyclingTour"), ("cheval", "HorseTour"),
          ("route", "RoadTour"), ("eau", "FluvialTour")]


def appel(path, params, key):
    url = API + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-API-Key": key, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def tout(path, params, key):
    out, page = [], 1
    while True:
        r = appel(path, dict(params, page=page, page_size=PAGE, lang="fr"), key)
        out += r.get("objects") or []
        meta = r.get("meta") or {}
        if page >= (meta.get("total_pages") or 1) or page >= 40:
            return out
        page += 1
        time.sleep(PAUSE)


def texte(v):
    if isinstance(v, list):
        return texte(v[0]) if v else ""
    if isinstance(v, dict):
        for k in ("@fr", "fr", "value"):
            if k in v:
                return texte(v[k])
        return ""
    return (v or "").strip() if isinstance(v, str) else ""


def lieu(o, communes):
    loc = o.get("isLocatedAt")
    loc = loc[0] if isinstance(loc, list) and loc else (loc or {})
    geo = loc.get("geo") or {}
    adr = loc.get("address")
    adr = adr[0] if isinstance(adr, list) and adr else (adr or {})
    insee = (adr.get("hasAddressCity") or {}).get("insee") or ""
    lat, lon = geo.get("latitude"), geo.get("longitude")
    if insee not in communes or lat is None or lon is None:
        return None
    return round(float(lat), 5), round(float(lon), 5), insee


def site(o):
    for c in o.get("hasContact") or []:
        u = journal.lien(texte(c.get("homepage")))
        if u:
            return u[:200]
    return ""


CHG = None  # changements de la nuit (ajouts, retraits, modifications)


def main():
    global CHG
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    key = journal.secret("DATATOURISME_KEY")
    if not key:
        sys.exit("Variable DATATOURISME_KEY absente : rien n'est modifié.")
    D = json.load(open(sys.argv[1], encoding="utf-8"))
    communes = {c["i"] for c in D["communes"]}
    lats = [c["lat"] for c in D["communes"]]
    lons = [c["lon"] for c in D["communes"]]
    bbox = f"{max(lats)+0.06:.3f},{min(lons)-0.08:.3f},{min(lats)-0.06:.3f},{max(lons)+0.08:.3f}"
    champs = "uuid,label,type,isLocatedAt.geo,isLocatedAt.address,hasContact"
    auj = datetime.date.today()
    debut, fin = auj.isoformat(), (auj + datetime.timedelta(days=JOURS)).isoformat()
    try:
        evs = tout("entertainmentAndEvent", {"geo_bounding": bbox, "start": debut, "end": fin,
                                             "fields": champs + ",takesPlaceAt"}, key)
        bals = tout("tour", {"geo_bounding": bbox, "fields": champs}, key)
        pois = tout("placeOfInterest", {"geo_bounding": bbox, "fields": champs}, key)
    except (urllib.error.URLError, ValueError, KeyError, TimeoutError) as err:
        sys.exit(f"Échec de l'appel DATAtourisme ({journal.propre(err)}) : les données de la veille sont conservées.")

    dossier = os.path.dirname(os.path.abspath(sys.argv[1]))
    base = ("uuid", "label", "type", "isLocatedAt", "hasContact")
    for nom, src, lues in (("sorties", evs, base + ("takesPlaceAt",)), ("balades", bals, base), ("lieux touristiques", pois, base)):
        forme.colonnes(dossier, nom, src, lues, mini=20)     # la source n'envoie pas les colonnes vides
    ev = {}
    for o in evs:
        l, t = lieu(o, communes), texte(o.get("label"))
        if not l or not t:
            continue
        for p in o.get("takesPlaceAt") or []:
            s = (p.get("startDate") or "")[:10]
            e = (p.get("endDate") or s)[:10]
            if s and e >= debut and s <= fin:
                ev[o["uuid"]] = [o["uuid"], t[:120], max(s, debut), e, l[0], l[1], l[2], site(o)]
                break
    bal = {}
    for o in bals:
        l, t, ty = lieu(o, communes), texte(o.get("label")), set(o.get("type") or [])
        if not l or not t:
            continue
        mode = next((m for m, k in BALADE if k in ty), "pied")
        bal[o["uuid"]] = [o["uuid"], t[:120], mode, l[0], l[1], l[2], site(o)]
    poi = {}
    for o in pois:
        ty = set(o.get("type") or [])
        if "Tour" in ty or "EntertainmentAndEvent" in ty:
            continue
        l, t = lieu(o, communes), texte(o.get("label"))
        cat = next((c for c, k in CATS if ty & k), None)
        if not l or not t or not cat:
            continue
        poi[o["uuid"]] = [o["uuid"], t[:100], cat, l[0], l[1], l[2], site(o)]

    if not (ev or bal or poi):
        sys.exit("Aucune donnée reçue : les données de la veille sont conservées (à vérifier).")
    # Garde-fou : une baisse brutale signale une source en panne partielle, pas une vraie disparition.
    try:
        avant = json.load(open(sys.argv[2], encoding="utf-8"))
    except (OSError, ValueError):
        avant = {}
    for cle, nouveau, seuil in (("bal", bal, 0.6), ("poi", poi, 0.6), ("ev", ev, 0.3)):
        ancien = len(avant.get(cle) or [])
        if ancien >= 10 and len(nouveau) < seuil * ancien:
            sys.exit(f"Baisse anormale pour « {cle} » ({ancien} → {len(nouveau)}) : les données de la veille sont conservées.")
    forme.vides(avant.get("bal"), list(bal.values()), {"site internet des balades": 6})
    forme.vides(avant.get("poi"), list(poi.values()), {"site internet des lieux": 6})
    forme.groupes(avant.get("bal"), list(bal.values()), 2)
    forme.groupes(avant.get("poi"), list(poi.values()), 2)
    out = journal.assainir({"maj": debut, "src": "DATAtourisme (offices de tourisme et partenaires)",
           "ev": sorted(ev.values(), key=lambda x: (x[2], x[1])),
           "bal": sorted(bal.values(), key=lambda x: x[1]),
           "poi": sorted(poi.values(), key=lambda x: (x[2], x[1]))})
    CHG = journal.additionner(*(journal.compter(avant.get(k), out[k], cle=lambda r: r[0]) for k in ("ev", "bal", "poi")))
    tmp = sys.argv[2] + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, sys.argv[2])
    print(f"{len(out['ev'])} sorties, {len(out['bal'])} balades, {len(out['poi'])} lieux écrits dans {sys.argv[2]}.")


if __name__ == "__main__":
    import journal  # bilan de la nuit (site/etat.json)
    dossier = os.path.dirname(os.path.abspath(sys.argv[1])) if len(sys.argv) > 1 else "site"
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            journal.noter(dossier, "tourisme", False, str(e.code))
        raise
    except Exception as e:
        journal.noter(dossier, "tourisme", False, type(e).__name__ + " : " + str(e))
        raise
    journal.noter(dossier, "tourisme", True, chg=CHG)
