#!/usr/bin/env python3
"""Mise à jour nocturne des offres d'emploi (France Travail) pour un site « Vivre dans… ».

Usage :
    FT_CLIENT_ID=xxx FT_CLIENT_SECRET=yyy python3 maj_emploi.py data.json emploi.json [adherents.txt]

- Identifiants : application déclarée sur francetravail.io, abonnée à l'API « Offres d'emploi ».
  Ils restent dans les variables d'environnement du serveur, jamais dans le site.
- adherents.txt (facultatif, tenu par le club d'entreprises) : un nom d'entreprise adhérente par ligne.
  Les offres de ces entreprises sont signalées comme adhérentes sur le site.
- En cas d'échec, l'ancien emploi.json est conservé et le script sort en erreur :
  le site affiche la version de la veille.
- On ne garde que des informations publiques d'offre (intitulé, entreprise, contrat, lieu, date) :
  aucun nom ni coordonnée de recruteur.
- Bibliothèque standard Python uniquement.
"""
import json, os, sys, time, unicodedata, urllib.request, urllib.parse, urllib.error
import forme, journal

TOKEN_URL = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
SEARCH_URL = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"
SCOPE = "api_offresdemploiv2 o2dsoffre"
LOT = 5          # communes par appel
PAGE = 150       # taille maximale d'une page
PAUSE = 0.4      # rester sous les limites de débit
DETAIL = "https://candidat.francetravail.fr/offres/recherche/detail/"


def jeton(cid, secret):
    data = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": cid,
                                   "client_secret": secret, "scope": SCOPE}).encode()
    req = urllib.request.Request(TOKEN_URL, data=data,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["access_token"]


def chercher(tok, params):
    req = urllib.request.Request(SEARCH_URL + "?" + urllib.parse.urlencode(params),
                                 headers={"Authorization": "Bearer " + tok, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status == 204:                 # aucune offre
            return []
        return json.load(r).get("resultats") or []


def norm(t):
    t = unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()
    for x in (" sas", " sarl", " sa", " sasu", " eurl", " snc", " groupe", ".", ",", "-"):
        t = t.replace(x, " ")
    return " ".join(t.split())


def offre(o, communes, adh):
    lt = o.get("lieuTravail") or {}
    insee = lt.get("commune") or ""
    if insee not in communes:
        return None
    lat, lon = lt.get("latitude"), lt.get("longitude")
    if lat is None or lon is None:
        c = communes[insee]
        lat, lon = c["lat"], c["lon"]
    ent = ((o.get("entreprise") or {}).get("nom") or "").strip()
    n = norm(ent)
    membre = 1 if n and any(a and (a == n or a in n) for a in adh) else 0
    return [o.get("id"), (o.get("intitule") or "").strip()[:110], ent[:80],
            o.get("typeContrat") or "", (o.get("dateCreation") or "")[:10],
            round(float(lat), 5), round(float(lon), 5), insee,
            (o.get("secteurActiviteLibelle") or "")[:60], membre]


CHG = None  # changements de la nuit (ajouts, retraits, modifications)


def main():
    global CHG
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    cid, secret = journal.secret("FT_CLIENT_ID"), journal.secret("FT_CLIENT_SECRET")
    if not cid or not secret:
        sys.exit("Identifiants FT_CLIENT_ID / FT_CLIENT_SECRET absents : rien n'est modifié.")
    data_path, out_path = sys.argv[1], sys.argv[2]
    adh = set()
    if len(sys.argv) == 4 and os.path.exists(sys.argv[3]):
        adh = {norm(l) for l in open(sys.argv[3], encoding="utf-8") if l.strip()}
    D = json.load(open(data_path, encoding="utf-8"))
    communes = {c["i"]: c for c in D["communes"]}
    codes = sorted(communes)

    offres, appels, brut = {}, 0, []
    try:
        tok = jeton(cid, secret)
        for k in range(0, len(codes), LOT):
            debut = 0
            while debut < 3000:                # plafond de pagination de l'API
                res = chercher(tok, {"commune": ",".join(codes[k:k + LOT]), "distance": 0,
                                     "range": f"{debut}-{debut + PAGE - 1}", "sort": 1})
                appels += 1
                brut += res
                for o in res:
                    e = offre(o, communes, adh)
                    if e and e[0] not in offres:
                        offres[e[0]] = e
                if len(res) < PAGE:
                    break
                debut += PAGE
                time.sleep(PAUSE)
            time.sleep(PAUSE)
    except (urllib.error.URLError, ValueError, KeyError, TimeoutError) as err:
        sys.exit(f"Échec de l'appel France Travail ({journal.propre(err)}) : les offres de la veille sont conservées.")

    # France Travail n'envoie pas les colonnes vides : il faut assez d'offres pour juger
    forme.colonnes(os.path.dirname(os.path.abspath(data_path)), "offres d'emploi", brut, ("id", "intitule", "lieuTravail", "entreprise", "typeContrat", "dateCreation", "secteurActiviteLibelle"), mini=30)
    if not offres:
        sys.exit("Aucune offre reçue : les offres de la veille sont conservées (à vérifier).")
    try:
        avant_of = json.load(open(out_path, encoding="utf-8")).get("of") or []
    except (OSError, ValueError):
        avant_of = []
    ancien = len(avant_of)
    if ancien >= 20 and len(offres) < 0.4 * ancien:
        sys.exit(f"Baisse anormale du nombre d'offres ({ancien} → {len(offres)}) : les offres de la veille sont conservées.")
    forme.vides(avant_of, list(offres.values()), {"intitulé": 1, "entreprise": 2, "contrat": 3, "date": 4, "secteur": 8})
    out = journal.assainir({"maj": time.strftime("%Y-%m-%d"), "src": "France Travail, API Offres d'emploi",
           "url": DETAIL, "of": sorted(offres.values(), key=lambda x: x[4], reverse=True)})
    CHG = journal.compter(avant_of, out["of"], cle=lambda r: r[0])
    tmp = out_path + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, out_path)
    print(f"{len(out['of'])} offres écrites dans {out_path} ({appels} appel(s), "
          f"{sum(x[9] for x in out['of'])} d'adhérents).")


if __name__ == "__main__":
    import journal  # bilan de la nuit (site/etat.json)
    dossier = os.path.dirname(os.path.abspath(sys.argv[1])) if len(sys.argv) > 1 else "site"
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            journal.noter(dossier, "offres", False, str(e.code))
        raise
    except Exception as e:
        journal.noter(dossier, "offres", False, type(e).__name__ + " : " + str(e))
        raise
    journal.noter(dossier, "offres", True, chg=CHG)
