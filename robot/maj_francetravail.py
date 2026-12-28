#!/usr/bin/env python3
"""Mise à jour nocturne des données France Travail en libre-service pour un site « Vivre dans… ».

Usage :
    FT_CLIENT_ID=xxx FT_CLIENT_SECRET=yyy python3 maj_francetravail.py data.json

Met à jour la partie « ft » de data.json avec :
  - les agences France Travail du département (API Référentiel des agences) ;
  - les établissements du bassin qui recrutent le plus souvent, 10 salariés et plus (API La Bonne Boite v2) ;
  - les événements emploi à venir dans le département (API Mes événements emploi) ;
  - le nombre d'offres sur 12 mois et la part de CDI du bassin d'emploi (API Marché du travail), si cfg.bassin est renseigné.
Les offres d'emploi détaillées sont traitées à part (maj_emploi.py), une fois l'accès accordé.

- Identifiants : application déclarée sur francetravail.io, abonnée aux 4 API ci-dessus.
  Ils restent dans les variables d'environnement du serveur, jamais dans le site.
- Chaque partie est indépendante : si une API ne répond pas, la partie de la veille est gardée.
- Aucune donnée personnelle : seulement des établissements, des agences, des événements publics et des chiffres.
- Bibliothèque standard Python uniquement.
"""
import json, os, re, sys, time, urllib.request, urllib.parse, urllib.error
import forme, journal  # forme des sources, bilan de la nuit (site/etat.json)

PETITS = {"de", "du", "des", "la", "le", "les", "et", "d", "l", "en", "sur", "sous", "aux", "au"}
SIGLES = {"cc", "sa", "sas", "sarl", "scea", "earl", "sci", "gaec", "selarl", "edf", "sncf", "ehpad", "ccas", "cfa"}


def nom(n):
    """Met en forme les raisons sociales écrites en majuscules."""
    if not n or not n.isupper():
        return n or ""
    out = []
    for i, w in enumerate(re.split(r"(\s+|-|')", n.lower())):
        out.append(w.upper() if w in SIGLES else w if (w in PETITS and i) else w[:1].upper() + w[1:])
    return "".join(out)

TOKEN = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
API = "https://api.francetravail.io/partenaire/"
BASSIN = ("BASBMO", "2420")          # bassin d'emploi de Gien (référentiel France Travail)
CENTRES = [("45155", 25), ("45315", 20), ("45187", 15), ("45087", 15)]  # Gien, Sully, Lorris, Châtillon
GRANDS_DOMAINES = "ABCDEFGHIJKLMN"
DEP = "45"   # remplacé au lancement par data.json → cfg.dep


def jeton(cid, secret, scope):
    d = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": cid,
                                "client_secret": secret, "scope": scope}).encode()
    req = urllib.request.Request(TOKEN, data=d, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["access_token"]


def appel(tok, path, body=None):
    h = {"Authorization": "Bearer " + tok, "Accept": "application/json"}
    data = None
    if body is not None:
        data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
    req = urllib.request.Request(API + path, data=data, headers=h, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=90) as r:
        t = r.read().decode()
        return json.loads(t) if t else None


def agences(cid, sec):
    tok = jeton(cid, sec, "api_referentielagencesv1 organisationpe")
    out = []
    for a in appel(tok, "referentielagences/v1/agences"):
        ad = a.get("adressePrincipale") or {}
        if str(ad.get("communeImplantation", "")).startswith(DEP) and ad.get("gpsLat"):
            out.append([a.get("libelleEtendu"), ad["gpsLat"], ad["gpsLon"],
                        (ad.get("ligne4") or "").title() + ", " + (ad.get("ligne6") or "").title(),
                        ad["communeImplantation"]])
    return out


def entreprises(cid, sec, communes, centres=None):
    tok = jeton(cid, sec, "api_labonneboitev2 search office")
    vus = {}
    for gd in GRANDS_DOMAINES:
        for cc, dist in (centres or CENTRES):
            page = 1
            while True:
                r = appel(tok, f"labonneboite/v2/recherche?citycode={cc}&distance={dist}"
                               f"&granddomain={gd}&page_size=100&page={page}")
                for it in r.get("items") or []:
                    if it.get("citycode") in communes and (it.get("headcount_min") or 0) >= 10:
                        o = vus.get(it["siret"])
                        if not o or it["hiring_potential"] > o["hiring_potential"]:
                            vus[it["siret"]] = it
                if page * 100 >= (r.get("hits") or 0) or not r.get("items"):
                    break
                page += 1
                time.sleep(0.3)
            time.sleep(0.3)
    return [[nom(o["company_name"]), nom(o.get("office_name") or ""), o.get("naf_label") or "", o["headcount_min"],
             o["headcount_max"], o["location"]["lat"], o["location"]["lon"], o["citycode"],
             round(o["hiring_potential"], 1), 1 if o.get("is_high_potential") else 0]
            for o in sorted(vus.values(), key=lambda o: -o["hiring_potential"])]


def evenements(cid, sec):
    tok = jeton(cid, sec, "api_evenementsv1 evenements")
    r = appel(tok, "evenements/v1/mee/evenements?size=200", {"departements": [DEP]})
    return [[e["dateEvenement"][:10], e["titre"][:110], e.get("ville") or "", e.get("codeInsee") or "",
             round(e["latitude"], 5), round(e["longitude"], 5), journal.lien(e.get("urlDetailEvenement")),
             e.get("type") or "", "à distance" in (e.get("modalites") or [])]
            for e in r.get("content") or [] if e.get("latitude")]


def chiffres(cid, sec, bassin=BASSIN, libelle="bassin d'emploi de Gien"):
    tok = jeton(cid, sec, "api_stats-offres-demandes-emploiv1 offresetdemandesemploi")
    r = appel(tok, "stats-offres-demandes-emploi/v1/indicateur/stat-offres",
              {"codeTypeTerritoire": bassin[0], "codeTerritoire": bassin[1], "codeTypeActivite": "CUMUL",
               "codeActivite": "CUMUL", "codeTypePeriode": "TRIMESTRE", "codeTypeNomenclature": "ORIGINEOFF"})
    v = r["listeValeursParPeriode"]
    der = max(x["codePeriode"] for x in v)
    g = lambda n: next(x for x in v if x["codePeriode"] == der and x["codeNomenclature"] == n)
    cdi = lambda x: next((c["pourcentage"] for c in x.get("listeValeurParCaract", []) if c["codeCaract"] == "CDI"), None)
    pe, t12, pe12 = g("PE"), g("TOFF-CUMUL12MOIS"), g("PE-CUMUL12MOIS")
    return {"p": pe["libPeriode"], "pe": pe["valeurPrincipaleNombre"], "cdi": cdi(pe),
            "t12": t12["valeurPrincipaleNombre"], "cdi12": cdi(t12), "pe12": pe12["valeurPrincipaleNombre"],
            "terr": libelle}


# rang de chaque renseignement dans la ligne gardée, pour repérer une colonne renommée (forme.py)
FORMES = {"ag": {"nom": 0, "adresse": lambda r: (r[3] or "").strip(" ,")},
          "lbb": {"enseigne": 1, "activité": 2},
          "ev": {"ville": 2, "commune": 3, "lien": 6, "type": 7}}
CHIFFRES = {"pe": "offres du trimestre", "cdi": "part de CDI du trimestre", "t12": "offres sur douze mois", "cdi12": "part de CDI sur douze mois", "pe12": "offres de France Travail sur douze mois"}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    cid, sec = journal.secret("FT_CLIENT_ID"), journal.secret("FT_CLIENT_SECRET")
    path = sys.argv[1]
    dossier = os.path.dirname(os.path.abspath(path))
    if not cid or not sec:
        msg = "Identifiants FT_CLIENT_ID / FT_CLIENT_SECRET absents : rien n'est modifié."
        for c in ("ag", "lbb", "ev"):
            journal.noter(dossier, "ft_" + c, False, msg)
        sys.exit(msg)
    D = json.load(open(path, encoding="utf-8"))
    communes = {c["i"] for c in D["communes"]}
    ft = D.get("ft") or {}
    erreurs = []
    # Réglages propres au territoire (data.json → "cfg"), sinon ceux du Pays Giennois
    cfg = D.get("cfg") or {}
    global DEP
    DEP = str(cfg.get("dep") or DEP)
    centres = [tuple(x) for x in cfg["centres"]] if cfg.get("centres") else None
    taches = [("ag", lambda: agences(cid, sec)), ("lbb", lambda: entreprises(cid, sec, communes, centres)),
              ("ev", lambda: evenements(cid, sec))]
    if not cfg:
        taches.append(("off", lambda: chiffres(cid, sec)))
    elif cfg.get("bassin"):
        taches.append(("off", lambda: chiffres(cid, sec, tuple(cfg["bassin"]), cfg.get("bassin_nom", "bassin d'emploi"))))
    for cle, fn in taches:
        n0 = len(erreurs)
        chg = None
        try:
            res = journal.assainir(fn())
            ancien = len(ft.get(cle) or []) if isinstance(ft.get(cle), list) else 0
            if not res:
                erreurs.append(f"{cle} : réponse vide, version de la veille gardée")
            elif isinstance(res, list) and cle != "ev" and ancien >= 10 and len(res) < 0.5 * ancien:
                erreurs.append(f"{cle} : baisse anormale ({ancien} → {len(res)}), version de la veille gardée")
            else:
                if isinstance(res, list):
                    forme.vides(ft.get(cle), res, FORMES.get(cle, {}), mini=5 if cle == "ag" else 10)
                else:
                    perdus = [CHIFFRES.get(k, k) for k, x in (ft.get(cle) or {}).items() if x is not None and res.get(k) is None]
                    if perdus:
                        raise forme.FormeChangee("chiffre disparu, " + ", ".join(perdus))
                chg = journal.compter(ft.get(cle) if isinstance(ft.get(cle), list) else [], res if isinstance(res, list) else [])
                ft[cle] = res
                ft.setdefault("majp", {})[cle] = time.strftime("%Y-%m-%d")
        except (urllib.error.URLError, ValueError, KeyError, StopIteration, TimeoutError) as err:
            if isinstance(err, (KeyError, StopIteration)):
                err = forme.FormeChangee(f"colonne introuvable dans la source : {err or 'liste des valeurs'}")
            erreurs.append(f"{cle} : {journal.propre(err)}" + ("" if isinstance(err, forme.FormeChangee) else " ; version de la veille gardée"))
        journal.noter(dossier, "ft_" + cle, len(erreurs) == n0, erreurs[-1] if len(erreurs) > n0 else None, chg=chg)
    ft["maj"] = time.strftime("%Y-%m-%d")
    D["ft"] = ft
    tmp = path + ".tmp"
    json.dump(D, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    print(f"France Travail : {len(ft.get('ag', []))} agences, {len(ft.get('lbb', []))} établissements, "
          f"{len(ft.get('ev', []))} événements.")
    if erreurs:
        sys.exit("À vérifier : " + " | ".join(erreurs))


if __name__ == "__main__":
    main()
