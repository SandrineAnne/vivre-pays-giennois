#!/usr/bin/env python3
"""Mise à jour nocturne des lieux de santé : professionnels (annuaire santé de l'Assurance
maladie) et établissements (FINESS : pharmacies, maisons de santé, laboratoires, EHPAD…).

Usage : python3 maj_sante.py site/data.json [robot/sante.json]

Principe prudent : on part de la liste déjà publiée et on la met à jour ligne par ligne
(nom + commune) : adresse, position et téléphone corrigés, nouveaux lieux ajoutés, lieux
disparus de la source retirés. Si la source renvoie nettement moins de lieux que la veille,
rien n'est modifié (panne probable de la source).

Vérifie aussi les corrections locales (site/corrections.json) : quand la source officielle
donne enfin la même adresse, la correction est signalée comme « peut être retirée ».
"""
import json, os, re, sys, time, unicodedata, urllib.parse, urllib.request
import forme, journal

ODS = "https://public.opendatasoft.com/api/explore/v2.1/catalog/datasets/"

# Catégories FINESS retenues (libellé FINESS → libellé affiché), complétées par celles
# déjà présentes dans les données publiées (apprises au premier passage).
CAT = {
    "Pharmacie d'Officine": "Pharmacie", "Maison de santé (L.6223-3)": "Maison de santé",
    "Centre de Santé": "Centre de santé", "Laboratoire de Biologie Médicale": "Laboratoire d'analyses",
    "Etablissement Consultation Protection Infantile": "PMI (protection maternelle et infantile)",
    "Centre Médico-Psychologique (C.M.P.)": "Centre médico-psychologique",
    "Centre d'Accueil Thérapeutique à temps partiel (C.A.T.T.P.)": "Centre médico-psychologique",
    "Centre Médico-Psycho-Pédagogique (C.M.P.P.)": "Centre médico-psycho-pédagogique",
    "Centre Action Médico-Sociale Précoce (C.A.M.S.P.)": "CAMSP",
    "Etablissement d'hébergement pour personnes âgées dépendantes": "EHPAD",
    "Résidences autonomie": "Résidence autonomie", "Etablissement de Soins Longue Durée": "Soins de longue durée",
    "Centre Hospitalier (C.H.)": "Hôpital", "Centre Hospitalier Régional (C.H.R.)": "Hôpital",
    "Etablissement de Soins Chirurgicaux": "Clinique", "Etablissement de Soins Pluridisciplinaire": "Clinique",
    "Etablissement de Soins Médicaux": "Soins de suite et réadaptation",
    "Centres Locaux Information Coordination P.A .(C.L.I.C.)": "Point d'information seniors (CLIC)",
}
EXCLURE = re.compile(r"(?i)institut|formation|lactarium|ifsi|école|ecole|hospitalisation à domicile")


def norm(t):
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def get(url, essais=4):
    for i in range(essais):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "robot-vivre-dans"}), timeout=120) as r:
                return json.load(r)
        except Exception:
            if i == essais - 1:
                raise
            time.sleep(10 * (i + 1))


def ods(ds, where):
    return get(ODS + ds + "/exports/json?" + urllib.parse.urlencode({"where": where}))


def inl(cs):
    return ",".join(f'"{c}"' for c in sorted(cs))


def titre(t):
    return re.sub(r"\b(D'|De |Du |La |Le |Les |Des |Et )", lambda m: m.group(1).lower(), (t or "").title())


CHG = None  # changements de la nuit (ajouts, retraits, modifications)


def main():
    global CHG
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    dossier = os.path.dirname(os.path.abspath(path))
    D = json.load(open(path, encoding="utf-8"))
    L = D["L"]
    communes = {c["i"] for c in D["communes"]}
    anneau = {f[5] for f in L.get("finess", []) if f[5] not in communes}   # hôpitaux et cliniques voisins
    avec_ville = any("," in (f[2] or "") for f in L.get("finess", []))      # format d'adresse du site

    # ---------- Professionnels de santé ----------
    ps_src = ods("annuaire-des-professionnels-de-sante", f"code_commune in ({inl(communes)})")
    forme.colonnes(dossier, "professionnels de santé", ps_src, ("nom", "code_commune", "libelle_profession", "coordonnees", "adresse3", "code_postal", "convention", "telephone")
                   + (("adresse",) if avec_ville else ()))
    anciens = {(norm(p[1]), p[6]): p for p in L.get("ps", [])}
    profs_affichees = {p[0] for p in L.get("ps", [])}
    # libellé de la source → libellé affiché sur le site, appris sur les lignes déjà publiées
    corresp = {}
    for x in ps_src:
        a = anciens.get((norm((x.get("nom") or "").title()), x.get("code_commune")))
        if a:
            corresp.setdefault(x.get("libelle_profession"), a[0])
    nouveaux, vus = [], set()
    for x in ps_src:
        g = x.get("coordonnees") or {}
        if not g or x.get("code_commune") not in communes:
            continue
        brut = x.get("libelle_profession") or ""
        nom = (x.get("nom") or "").title()
        cle = (norm(nom), x["code_commune"], brut)
        if cle in vus:
            continue
        vus.add(cle)
        ancien = anciens.get(cle[:2])
        prof = ancien[0] if ancien else corresp.get(brut, brut.replace("Masseur-kinésithérapeute", "Kinésithérapeute"))
        if not ancien and profs_affichees and prof not in profs_affichees:
            continue  # profession que le site n'affiche pas
        ville = (x.get("adresse") or "").rsplit(x.get("code_postal") or "@@", 1)[-1].strip() if avec_ville else ""
        adr = " ".join(v for v in (x.get("adresse3"), x.get("code_postal"), ville) if v)
        if ancien and norm(adr) in norm(ancien[2]):
            adr = ancien[2]  # même adresse, écrite plus complètement sur le site : on la garde
        conv = x.get("convention") or (ancien[3] if ancien else "")
        nouveaux.append([prof, ancien[1] if ancien else nom, adr, conv, round(g["lat"], 5), round(g["lon"], 5), x["code_commune"], x.get("telephone") or ""])
    if len(L.get("ps", [])) >= 20 and len(nouveaux) < 0.7 * len(L["ps"]):
        sys.exit(f"Baisse anormale des professionnels de santé ({len(L['ps'])} → {len(nouveaux)}) : version de la veille gardée.")
    forme.vides(L.get("ps"), nouveaux, {"adresse": 2, "secteur conventionné": 3, "téléphone": 7})
    forme.groupes(L.get("ps"), nouveaux, 0)

    # ---------- Établissements (FINESS) ----------
    fin_src = ods("healthref-france-finess", f"com_code in ({inl(communes | anneau)})")
    forme.colonnes(dossier, "établissements de santé", fin_src, ("com_code", "rslongue", "rs", "libcategetab", "coord", "numvoie", "typvoie", "voie", "telephone", "ligneacheminement" if avec_ville else "address"))
    anciens_f = {(norm(f[1]), f[5]): f for f in L.get("finess", [])}
    labels_affiches = {f[0] for f in L.get("finess", [])}
    nouveaux_f = []
    for x in fin_src:
        c = x.get("com_code")
        nom = titre(x.get("rslongue") or x.get("rs")).replace("Chru d'Orleans", "CHU d'Orléans").replace("Chr d'Orleans", "CHU d'Orléans")
        ancien = anciens_f.get((norm(nom), c))
        lab = ancien[0] if ancien else CAT.get(x.get("libcategetab"))
        if ancien:
            nom = ancien[1]
        elif labels_affiches and lab not in labels_affiches:
            continue  # catégorie que le site n'affiche pas
        if not lab or not x.get("coord") or EXCLURE.search(x.get("rs") or ""):
            continue
        if c not in communes and lab not in ("Hôpital", "Clinique"):
            continue
        rue = " ".join(str(v) for v in (x.get("numvoie"), x.get("typvoie"), x.get("voie")) if v)
        adr = (rue + (", " + x["ligneacheminement"] if x.get("ligneacheminement") else "")) if avec_ville else (x.get("address") or rue)
        if ancien and norm(rue) and norm(rue) in norm(ancien[2]):
            adr = ancien[2]
        nouveaux_f.append([lab, nom, adr, round(x["coord"]["lat"], 5), round(x["coord"]["lon"], 5), c, x.get("telephone") or ""])
    if len(L.get("finess", [])) >= 10 and len(nouveaux_f) < 0.7 * len(L["finess"]):
        sys.exit(f"Baisse anormale des établissements de santé ({len(L['finess'])} → {len(nouveaux_f)}) : version de la veille gardée.")
    forme.vides(L.get("finess"), nouveaux_f, {"adresse": 2, "téléphone": 6})
    forme.groupes(L.get("finess"), nouveaux_f, 0)

    chg = sum(1 for p in nouveaux if anciens.get((norm(p[1]), p[6])) != p) + \
          sum(1 for f in nouveaux_f if anciens_f.get((norm(f[1]), f[5])) != f)
    CHG = journal.additionner(journal.compter(L.get("ps"), nouveaux, cle=lambda r: (norm(r[1]), r[6], r[0])),
                              journal.compter(L.get("finess"), nouveaux_f, cle=lambda r: (norm(r[1]), r[5])))
    L["ps"], L["finess"] = nouveaux, nouveaux_f = journal.assainir(nouveaux), journal.assainir(nouveaux_f)
    D.setdefault("majs", {})["sante"] = time.strftime("%Y-%m-%d")
    tmp = path + ".tmp"
    json.dump(D, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    print(f"Santé : {len(nouveaux)} professionnels, {len(nouveaux_f)} établissements ({chg} lignes nouvelles ou modifiées).")

    # ---------- Corrections locales devenues inutiles ? ----------
    cpath = os.path.join(dossier, "corrections.json")
    if os.path.exists(cpath):
        C = json.load(open(cpath, encoding="utf-8"))
        bilan = []
        for k in C.get("corrections", []):
            lignes = [r for r in nouveaux_f + nouveaux if norm(k.get("nom")) in norm(r[1]) and k.get("commune") in r]
            if not lignes:
                etat = "fermé à la source" if k.get("action") == "fermer" else "introuvable dans la source"
            elif k.get("action") == "fermer":
                etat = "toujours présent dans la source"
            else:
                etat = "rattrapé par la source" if norm(k.get("adresse")) and all(norm(k["adresse"]) in norm(r[2]) for r in lignes) else "pas encore à jour : correction nécessaire"
            bilan.append({"nom": k.get("nom"), "commune": k.get("commune"), "etat": etat,
                          "retirer": etat in ("rattrapé par la source", "fermé à la source")})
        E = journal.lire(dossier)
        E["corrections"] = bilan
        journal.ecrire(dossier, E)


if __name__ == "__main__":
    import journal  # bilan de la nuit (site/etat.json)
    dossier = os.path.dirname(os.path.abspath(sys.argv[1])) if len(sys.argv) > 1 else "site"
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            journal.noter(dossier, "sante", False, str(e.code))
        raise
    except Exception as e:
        journal.noter(dossier, "sante", False, type(e).__name__ + " : " + str(e))
        raise
    journal.noter(dossier, "sante", True, chg=CHG)
