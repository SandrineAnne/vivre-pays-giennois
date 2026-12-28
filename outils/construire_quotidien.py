#!/usr/bin/env python3
"""Données de la vie quotidienne : soleil et pluie, étés à venir, bruit, air, eau, cantines, producteurs, taxe foncière, population.

    python3 construire_quotidien.py DOSSIER_DU_SITE vie.config.json [--cache DOSSIER] [--auto] [--bruit]

--auto  (robot de nuit) : chaque source a sa ligne dans site/etat.json (donc son alerte). Une source muette ou un résultat
        invraisemblable garde la dernière version. Une source annuelle n'est téléchargée que si une nouvelle édition existe.
--bruit refait le calcul du bruit (lourd, la carte ne change que tous les cinq ans environ).

Lit   : site/data.json (communes du territoire)
Écrit : site/quotidien.json      les communes du territoire
        site/quotidien/NN.json   toute la France, un petit fichier par département : le visiteur ne charge que le sien
        site/data.json           la population de chaque commune (dernière publiée par l'Insee)

Sources, toutes ouvertes et sans clé                                                              vérifiées par le robot
  Air       association régionale agréée (Atmo) : jours d'air dégradé                  [config]   chaque nuit
  Cantines  ministère de l'Agriculture, « ma cantine » : écoles, collèges, lycées, crèches        chaque nuit
  Fermes    Agence Bio, annuaire : fermes bio qui vendent aux particuliers                        chaque nuit
  Eau       observatoire national SISPEA (OFB) : prix du m³, eau et assainissement                chaque semaine
  Habitants Insee, populations communales, évolution sur 6 ans (jamais moins : règle de l'Insee)  à chaque édition
  Taxe      DGFiP, fiscalité locale des particuliers                                              à chaque édition
  2050      Météo-France pour Ecolab : jours à 35 °C ou plus                                      à chaque édition
  Météo     Météo-France, relevés des stations : soleil, pluie, chaleur, gel depuis 2015          une fois l'année finie
  Bruit     préfecture (DDT), classement sonore + Base adresse nationale               [config]   sur demande (--bruit)

vie.config.json, partie facultative :
  "bruit": {"an": 2025, "route": "https://…zip", "fer": "https://…zip"}      zones tampons, au format shapefile, Lambert 93
  "air":   {"wfs": "https://…", "couche": "…", "nom": "Lig'Air", "ref": ["45234", "Orléans"]}

Aucune donnée personnelle : les fermes tenues par une personne en nom propre sont comptées, jamais nommées ; les autres
portent la raison sociale officielle, avec la commune et jamais l'adresse. Rien d'autre qu'un total n'est lu dans les adresses.
"""
import collections, concurrent.futures as cf, csv, gzip, io, json, math, os, re, struct, sys, tempfile, time, urllib.error, urllib.parse, urllib.request, zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
from construire_vie import js, lire_xlsx
for _d in (os.path.join(ICI, "..", "robot"), os.path.join(ICI, "robot")):
    if os.path.exists(os.path.join(_d, "forme.py")):
        sys.path.append(_d)
import forme

MEMOIRE = None                     # dossier du site quand le robot travaille : forme.py y retient les colonnes vues

csv.field_size_limit(10 ** 8)
UA = {"User-Agent": "vivre-dans-un-territoire"}
DEPUIS = 2015                      # période récente : dix ans, plus parlant que les normales 1991-2020
JEUX = {"x35": "6afcb1ed4f0a7574ec95ca49", "cantines": "6482def590d4cf8cea3aa33e", "bio": "6482ed2ee3f9ec5215b41828"}


class Inchange(Exception):
    """La source répond, mais n'a pas de nouvelle édition : rien à télécharger."""


def octets(url, cache=None, nom=None, delai=300):
    p = os.path.join(cache, nom) if cache and nom else None
    if p and os.path.exists(p) and os.path.getsize(p) > 100:
        return open(p, "rb").read()
    for essai in range(4):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=delai).read()
            break
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
            err = e
        except OSError as e:
            err = e
        if essai == 3:
            raise err
        time.sleep(2 ** (essai + 1))
    if p:
        open(p, "wb").write(b)
    return b


def tableau(b):
    t = b.decode("utf-8-sig", "replace")
    h = t[:t.index("\n")]
    return csv.DictReader(io.StringIO(t), delimiter=";" if h.count(";") > h.count(",") else ",")


def ressource(jeu, motif):
    """Adresse la plus récente d'un fichier dans un jeu de data.gouv.fr."""
    for r in js(f"https://www.data.gouv.fr/api/1/datasets/{jeu}/").get("resources") or []:
        if re.search(motif, (r.get("title") or "") + " " + (r.get("url") or ""), re.I) and (r.get("format") or "").lower() == "csv":
            return r["url"]
    raise ValueError(f"fichier introuvable dans le jeu {jeu}")


def km(a, b, c, d):
    r = math.radians
    h = math.sin(r(c - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c)) * math.sin(r(d - b) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


# ---------- population ----------
def population(cache, deja=None):
    page = octets("https://www.insee.fr/fr/statistiques/3698339").decode("utf-8", "replace")
    L = [(int(m[1]), m[0]) for m in re.findall(r'(/fr/statistiques/fichier/3698339/[^"\s]*?-(20\d\d)\.xlsx)', page)]
    an, url = max(L)
    if an == deja:
        raise Inchange
    p = os.path.join(cache, f"population-{an}.xlsx")
    octets("https://www.insee.fr" + url, cache, os.path.basename(p))
    h, out = None, {}
    for r in lire_xlsx(p):
        if h is None:
            if r and r[0] == "CODGEO":
                h = r
                a, b = h.index(f"PMUN{an}"), h.index(f"PMUN{an - 6}")
            continue
        try:
            out[r[0]] = (int(float(r[a])), int(float(r[b])))
        except (TypeError, ValueError, IndexError):
            pass
    paris = [v for k, v in out.items() if k.startswith("751")]
    if paris and "75056" not in out:
        out["75056"] = (sum(v[0] for v in paris), sum(v[1] for v in paris))
    if len(out) < 30000:
        raise ValueError("population : fichier incomplet")
    return an, out


# ---------- météo ----------
def une_station(urls, finie):
    S, P = collections.defaultdict(list), {}
    for u in urls:
        with gzip.open(io.BytesIO(octets(u)), "rt", encoding="utf-8", errors="replace") as t:
            for r in csv.DictReader(t, delimiter=";"):
                a = r["AAAAMM"][:4]
                if not DEPUIS <= int(a) <= finie:           # l'année en cours a déjà ses douze lignes, mais pas ses douze mois
                    continue
                n = r["NUM_POSTE"]
                P[n] = (n[:5], float(r["LAT"]), float(r["LON"]))
                for k in ("INST", "NBJRR1", "NBJTX30", "NBJGELEE"):
                    if r[k] != "":
                        S[(n, k, a)].append(float(r[k]))
    out, derniere = [], 0
    for n, (nom, la, lo) in P.items():
        o = {}
        for k in ("INST", "NBJRR1", "NBJTX30", "NBJGELEE"):
            ans = [a for (m, q, a), v in S.items() if m == n and q == k and len(v) == 12]
            if k == "INST" and ans:
                derniere = max(derniere, int(max(ans)))
            if len(ans) >= 8:
                o[k] = sum(sum(S[(n, k, a)]) for a in ans) / len(ans)
        sol = int(round(o["INST"] / 60, -1)) if 60000 < o.get("INST", 0) < 204000 else None      # l'insolation est donnée en minutes
        ciel = [round(o[k]) for k in ("NBJRR1", "NBJTX30", "NBJGELEE")] if {"NBJRR1", "NBJTX30", "NBJGELEE"} <= set(o) else [None] * 3
        if sol or ciel[0] is not None:
            out.append([nom, round(la, 3), round(lo, 3), sol] + ciel)
    return out, derniere


def stations(finie):
    """Stations encore en service depuis 2015 au moins. Toutes mesurent la pluie et la température, une sur cinq le soleil."""
    U = collections.defaultdict(list)
    for r in js("https://www.data.gouv.fr/api/1/datasets/6569b3d7d193b4daf2b43edc/").get("resources") or []:
        m = re.search(r"/MENSQ_(\d\d|2[AB])_(previous|latest)-[\d-]+\.csv\.gz$", r.get("url") or "")
        if m and r["url"].startswith("https://"):
            U[m.group(1)].append(r["url"])
    if len(U) < 90:
        raise ValueError("météo : adresses des fichiers introuvables")
    with cf.ThreadPoolExecutor(6) as ex:
        X = list(ex.map(lambda u: une_station(u, finie), U.values()))
    L = [s for x, _ in X for s in x]
    ans = collections.Counter(a for _, a in X if a)
    an = ans.most_common(1)[0][0]                           # dernière année complète dans la plupart des départements
    if len(L) < 300 or sum(1 for s in L if s[3]) < 60:
        raise ValueError(f"météo : {len(L)} stations seulement")
    noms = {c["code"]: c["nom"] for u in ("", "type=arrondissement-municipal&") for c in js(f"https://geo.api.gouv.fr/communes?{u}fields=code,nom&format=json")}
    for s in L:                                             # le poste commence par le code Insee de sa commune
        s[0] = re.sub(r" \d+(er|e)? Arrondissement$", "", noms.get(s[0], ""))
    return an, sorted(s for s in L if s[0])


def centres():
    out = {}
    for u in ("https://geo.api.gouv.fr/communes?fields=code,centre&format=json",
              "https://geo.api.gouv.fr/communes?type=arrondissement-municipal&fields=code,centre&format=json"):
        for c in js(u):
            if c.get("centre"):
                lo, la = c["centre"]["coordinates"]
                out[c["code"]] = (la, lo)
    if len(out) < 30000:
        raise ValueError("centres des communes : réponse incomplète")
    return out


# ---------- étés à venir, taxe foncière ----------
def etes(cache, deja=None):
    url, out = ressource(JEUX["x35"], r"commune"), {}
    if url == deja:
        raise Inchange
    for r in tableau(octets(url, cache, "x35.csv")):
        if r["date_mesure"][:4] == "2050" and r["valeur"]:
            out[r["geocode_commune"]] = [round(float(r["valeur"])), round(float(r["scenario_bas"] or r["valeur"])), round(float(r["scenario_haut"] or r["valeur"]))]
    if len(out) < 30000:
        raise ValueError("projections de chaleur : fichier incomplet")
    return url, out


def taxe(deja=None):
    B = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/fiscalite-locale-des-particuliers/"
    an = str(max(int(x["exercice"]) for x in js(B + "records?select=exercice&group_by=exercice&limit=50")["results"]))
    if int(an) == deja:
        raise Inchange
    L = json.loads(octets(B + "exports/json?select=insee_com,taux_global_tfb,taux_plein_teom&where=" + urllib.parse.quote(f'exercice="{an}"')))
    out = {x["insee_com"]: [round(x["taux_global_tfb"], 1), round(x["taux_plein_teom"], 1) if x.get("taux_plein_teom") else None]
           for x in L if x.get("taux_global_tfb")}
    if len(out) < 30000:
        raise ValueError("taxe foncière : fichier incomplet")
    return int(an), out


# ---------- prix de l'eau ----------
SISPEA = "https://www.services.eaufrance.fr/documents/"


def lire_ods(b, feuille):
    """Une feuille d'un classeur ODS, ligne par ligne (bibliothèque standard seulement)."""
    import xml.etree.ElementTree as X
    T, O = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}", "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
    dedans_, racine = False, None
    with zipfile.ZipFile(io.BytesIO(b)) as z, z.open("content.xml") as f:
        for ev, e in X.iterparse(f, ("start", "end")):
            if e.tag == T + "table":
                if ev == "start":
                    dedans_, racine = e.get(T + "name") == feuille, e
                elif dedans_:
                    return
                else:
                    e.clear()
            elif ev == "end" and e.tag == T + "table-row":
                if dedans_:
                    L = []
                    for c in e:
                        v = c.get(O + "value")
                        if v is None:
                            v = "".join("".join(x.itertext()) for x in c)
                        L += [v] * min(int(c.get(T + "number-columns-repeated") or 1), 400)
                    yield L
                e.clear()
                if len(racine) > 500:
                    racine.clear()


def eau(cache=None):
    """Prix TTC du m³ au 1er janvier, pour une facture de 120 m³ : [eau potable, assainissement collectif, année du prix].

    Déclaré par les collectivités, publié par l'observatoire national (SISPEA), dernière année connue parmi trois.
    Assainissement : 0 s'il n'y a pas de réseau collectif déclaré, None si le prix n'est pas publié."""
    an = int(time.strftime("%Y"))
    sortie = {}
    for k, (cle, code, sert) in enumerate((("AEP", "D102.0", "Distribution"), ("AC", "D204.0", "Collecte"))):
        prix, annees = {}, 0
        for y in range(an, an - 5, -1):
            if annees == 3:
                break
            try:
                it = lire_ods(octets(f"{SISPEA}openData/SISPEA_FR_{y}_{cle}.ods", cache, f"eau-{y}-{cle}.ods"), "Entités de gestion")
                h = next(it)
            except (urllib.error.HTTPError, StopIteration):
                continue
            ip, ii, n = h.index(code), h.index("Id SISPEA de l'entité de gestion"), 0
            for r in it:
                try:
                    v, i = float(r[ip]), int(float(r[ii]))
                except (ValueError, IndexError):
                    continue
                if .2 < v < 12:                             # au-delà : faute de frappe à la saisie
                    prix.setdefault(i, (round(v, 2), y + 1))
                    n += 1
            annees += n > 2000                              # l'année en cours de saisie est lue sans compter
        comp = collections.defaultdict(set)
        for y in range(an, an - 4, -1):
            try:
                b = octets(f"{SISPEA}serviceMembers/CompositionCommunaleServices_{cle}_{y}.zip", cache, f"eau-{y}-{cle}.zip")
            except urllib.error.HTTPError:
                continue
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                it = lire_xlsx(io.BytesIO(z.read(z.namelist()[0])))
                h = next(it)
                ic, ie, is_ = h.index("Code INSEE de la commune adhérente"), h.index("Identifiant SISPEA de l'entité de gestion à laquelle la commune adhère"), h.index(sert)
                for r in it:
                    if len(r) > max(ic, ie, is_) and r[is_] == "Oui" and r[ic]:
                        c = f"{int(float(r[ic])):05d}" if re.fullmatch(r"[\d.]+", r[ic]) else r[ic]
                        comp[c].add(int(float(r[ie])))
            if len(comp) > 20000:
                break
            comp.clear()
        if len(prix) < 7000 or not comp:
            raise ValueError(f"prix de l'eau : fichier {cle} incomplet")
        for c, E in comp.items():
            V = [prix[e] for e in E if e in prix]
            o = sortie.setdefault(c, [None, 0, None])
            o[k] = round(sum(v[0] for v in V) / len(V), 2) if len(V) == len(E) else None      # plusieurs services : moyenne, si tous sont connus
            if V:
                o[2] = min(v[1] for v in V + ([(0, o[2])] if o[2] else []))
    if sum(1 for v in sortie.values() if v[0]) < 30000:
        raise ValueError("prix de l'eau : trop peu de communes")
    return sortie


# ---------- cantines ----------
def cantines(ici):
    """Écoles, collèges, lycées, crèches : jamais le nom de l'établissement gestionnaire, seulement le type."""
    def genre(s):
        s = s.lower()
        return ("e" if "ecole primaire" in s or "école primaire" in s else "c" if "collège" in s or "college" in s else
                "l" if "lycée" in s or "lycee" in s else "b" if "crèche" in s or "creche" in s else None)
    bio, an = {}, 0
    for r in js(f"https://www.data.gouv.fr/api/1/datasets/{JEUX['bio']}/").get("resources") or []:
        m = re.search(r"campagne_td_(20\d\d)\.csv", r.get("url") or "")
        if m and int(m.group(1)) > an:
            an, u = int(m.group(1)), r["url"]
    out = collections.defaultdict(dict)
    if an:
        T = tableau(octets(u))
        forme.colonnes(MEMOIRE, "bilans des cantines", [T.fieldnames or []], ("canteen_id", "canteen_city_insee_code", "canteen_sector_list", "canteen_management_type", "canteen_production_type",
                                                                             "teledeclaration_ratio_bio", "teledeclaration_ratio_egalim_hors_bio"))
        for r in T:
            g = genre(r.get("canteen_sector_list") or "")
            if r.get("canteen_city_insee_code") in ici and g:
                try:
                    q = [round(float(r["teledeclaration_ratio_bio"]) * 100), round((float(r["teledeclaration_ratio_bio"]) + float(r["teledeclaration_ratio_egalim_hors_bio"] or 0)) * 100)]
                except (TypeError, ValueError):
                    q = None
                bio[r["canteen_id"]] = q
                out[r["canteen_city_insee_code"]][r["canteen_id"]] = [g, None, r["canteen_management_type"], r["canteen_production_type"], q]
    T = tableau(octets(ressource(JEUX["cantines"], r"registre_cantines\.csv")))
    # active_on_ma_cantine : sans cette colonne, une cantine fermée serait affichée
    forme.colonnes(MEMOIRE, "registre des cantines", [T.fieldnames or []], ("id", "city_insee_code", "sector_list", "active_on_ma_cantine", "daily_meal_count", "management_type", "production_type"))
    for r in T:
        g = genre(r.get("sector_list") or "")
        if r["city_insee_code"] in ici and g and (r.get("active_on_ma_cantine") or "True") == "True":
            n = r.get("daily_meal_count") or ""
            out[r["city_insee_code"]][r["id"]] = [g, int(float(n)) if n else None, r["management_type"], r["production_type"], bio.get(r["id"])]
    res = {}
    for c, L in out.items():
        # [type, repas par jour, 1 si gestion directe, 1 si cuisiné sur place, % bio, % bio et labels]
        V = [[g, n, int(m == "direct"), int(p in ("site", "central_serving")), (q or [None, None])[0], (q or [None, None])[1]]
             for g, n, m, p, q in L.values() if p != "central"]
        if V:
            res[c] = sorted(V, key=lambda v: ("eclb".index(v[0]), -(v[1] or 0)))[:12]
    return an, res


# ---------- fermes bio ----------
PRODUITS = [("légumes", r"légume|asperge|courge|poivron|pomme.? de terre|tomate|endive|melon"), ("fruits", r"pommes de table|poire|cerise|fraise|framboise|prune|coing|fruits? (à|crus)|figue|petits fruits"),
            ("vin", r"\bvins?\b"), ("raisin", r"raisin de"), ("œufs", r"œuf|poules? pondeuse"), ("miel", r"\bmiel|ruche|abeille"), ("fromage et lait", r"fromage|\blait\b|yaourt|produits laitiers"),
            ("viande", r"viande|agneau|bovin|porc|volaille|poulet|vaches? allaitante"), ("farine et pain", r"farine|pain frais"), ("jus", r"\bjus\b"), ("huile", r"\bhuile"),
            ("plantes aromatiques", r"aromatique|infusion|safran"), ("plants et fleurs", r"plants et semences potag|fleurs coup")]


ACCENTS = [(r"ieres?\b", lambda m: m.group(0).replace("iere", "ière")), (r"\b(\w*ch)ere(s?)\b", r"\1ère\2"), (r"\blegume", "légume"), (r"\bceleste", "céleste"),
           (r"\bchevre", "chèvre"), (r"\bpature", "pâture"), (r"\bmetairie", "métairie"), (r"\bfreres\b", "frères"), (r"\bbruyere", "bruyère"), (r"\bgatinais", "gâtinais"), (r"\bforet", "forêt")]


def beau_nom(n):
    """« EARL LA FERME DES BRUYERES » devient « EARL La Ferme des Bruyères » (le répertoire officiel n'a ni minuscules ni accents)."""
    n = n.lower()
    for m, r in ACCENTS:
        n = re.sub(m, r, n)
    out = []
    for k, m in enumerate(n.split()):
        if n.count(" ") == 0 and len(m) <= 4 or m in ("earl", "gaec", "scea", "sarl", "sas", "scic", "gfa"):
            out.append(m.upper())
        elif k and out[-1] != out[-1].upper() and m in ("de", "des", "du", "la", "le", "les", "aux", "et", "en", "sur", "à"):
            out.append(m)
        else:
            out.append("-".join(x[:2] + x[2:].capitalize() if x[1:2] in ("'", "’") else x.capitalize() for x in m.split("-")))
    return " ".join(out)


def fermes(ici, deps):
    out, nom_propre, vus, vus_a = {}, set(), [], []
    for dep in sorted(deps):
        debut, total = 0, 1
        while debut < total:
            r = js(f"https://opendata.agencebio.org/api/gouv/operateurs?departements={dep}&nb=1000&debut={debut}")
            if "items" not in r:
                raise ValueError("Agence Bio ne répond pas")
            total = r["nbTotal"]
            debut += 1000
            vus.append(set().union(*r["items"]))
            vus_a.append({c for x in r["items"] for a in x.get("adressesOperateurs") or [] for c in a})
            for x in r["items"]:
                vend = (x.get("venteAnnuaire") or {}).get("venteParticuliers") or any(c["nom"] == "Vente aux consommateurs" for c in x["categories"])
                ou = [a["codeCommune"] for a in sorted(x["adressesOperateurs"], key=lambda a: "Siège social" not in (a.get("typeAdresseOperateurs") or [])) if a.get("codeCommune") in ici and a.get("active")]
                if not (vend and ou and x.get("siret") and any(a["nom"] == "Production" for a in x["activites"]) and any(c["etatCertification"] == "ENGAGEE" for c in x["certificats"])):
                    continue
                p = " ; ".join(y["nom"] for y in x["productions"]).lower()
                prod = [n for n, m in PRODUITS if re.search(m, p)]
                if not prod:
                    continue
                q = (js("https://recherche-entreprises.api.gouv.fr/search?q=" + x["siret"][:9]).get("results") or [{}])[0]
                time.sleep(.2)
                if q.get("siren") != x["siret"][:9] or q.get("etat_administratif") != "A":
                    continue
                if re.search(r"\b(equi|ecurie|haras|poney)", (q.get("nom_raison_sociale") or "").lower()):
                    continue                            # centres équestres : des prairies bio, rien à vendre à table
                if q.get("nature_juridique") == "1000" or q.get("statut_diffusion") != "O" or not q.get("nom_raison_sociale"):
                    nom_propre.add(x["siret"])          # exploitant en nom propre : compté, jamais nommé
                    continue
                n = beau_nom(q["nom_raison_sociale"])
                site = next((w["url"] for w in x.get("siteWebs") or [] if (w.get("url") or "").startswith("https://") and not re.search(r"facebook|instagram", w["url"])), "")
                out[x["siret"][:9]] = [n, ou[0], prod[:5], site]
    if sum(map(len, vus)):
        forme.colonnes(MEMOIRE, "fermes bio", vus, ("siret", "venteAnnuaire", "categories", "activites", "certificats", "productions", "adressesOperateurs", "siteWebs"))
        forme.colonnes(MEMOIRE, "adresses des fermes bio", [x for x in vus_a if x], ("codeCommune", "active", "typeAdresseOperateurs"))
    return sorted(out.values()), len(nom_propre)


# ---------- air ----------
def air(cfg, ici):
    """Part des jours où l'indice officiel est « dégradé » ou pire, sur les douze derniers mois mesurés."""
    F = '<Filter xmlns="http://www.opengis.net/fes/2.0"><PropertyIsEqualTo><ValueReference>code_zone</ValueReference><Literal>%s</Literal></PropertyIsEqualTo></Filter>'
    base = cfg["wfs"] + ("&" if "?" in cfg["wfs"] else "?") + f"service=WFS&version=2.0.0&request=GetFeature&typeNames={cfg['couche']}&outputFormat=application/json&propertyName=date_ech,code_qual&filter="
    auj, il_y_a = time.strftime("%Y-%m-%d"), time.strftime("%Y-%m-%d", time.gmtime(time.time() - 365 * 86400))

    def une(c):
        J = {}
        for f in js(base + urllib.parse.quote(F % c)).get("features") or []:
            p = f["properties"]
            j = p["date_ech"][:10]
            if il_y_a <= j <= auj and str(p["code_qual"]).isdigit() and 1 <= int(p["code_qual"]) <= 6:
                J[j] = int(p["code_qual"])
        return c, [round(sum(v >= 3 for v in J.values()) / len(J) * 100), len(J)] if len(J) >= 240 else None
    with cf.ThreadPoolExecutor(4) as ex:
        R = dict(ex.map(une, sorted(ici) + [cfg["ref"][0]]))
    ref = R.pop(cfg["ref"][0]) if cfg["ref"][0] not in ici else R[cfg["ref"][0]]
    ok = {c: v[0] for c, v in R.items() if v}
    if len(ok) < len(ici) * .7:
        raise ValueError("qualité de l'air : trop peu de communes")
    return {"c": ok, "ref": [cfg["ref"][1], ref[0]] if ref else None, "nom": cfg["nom"], "an": auj[:4]}


# ---------- bruit ----------
def polygones(url, cache, nom):
    """Lecture d'un shapefile de polygones (bibliothèque standard seulement)."""
    z = zipfile.ZipFile(io.BytesIO(octets(url, cache, nom)))
    b = z.read(next(n for n in z.namelist() if n.lower().endswith(".shp")))
    d = z.read(next(n for n in z.namelist() if n.lower().endswith(".dbf")))
    n, h, l = struct.unpack("<IHH", d[4:12])
    champs, o = [], 32
    while d[o] != 13:
        champs.append((d[o:o + 11].split(b"\0")[0].decode("latin1"), d[o + 16]))
        o += 32
    out, i, k = [], 100, 0
    while i < len(b):
        lg = struct.unpack(">i", b[i + 4:i + 8])[0] * 2
        r = b[i + 8:i + 8 + lg]
        i += 8 + lg
        a, p = {}, h + k * l + 1
        for c, w in champs:
            a[c] = d[p:p + w].decode("utf-8", "replace").strip()
            p += w
        k += 1
        if struct.unpack("<i", r[:4])[0] % 10 != 5:
            continue
        x0, y0, x1, y1 = struct.unpack("<4d", r[4:36])
        np, nt = struct.unpack("<2i", r[36:44])
        debuts = list(struct.unpack(f"<{np}i", r[44:44 + 4 * np])) + [nt]
        q = 44 + 4 * np
        pas = {5: 16, 15: 16, 25: 16}[struct.unpack("<i", r[:4])[0]]
        pts = [struct.unpack("<2d", r[q + pas * j:q + pas * j + 16]) for j in range(nt)]
        out.append((a, (x0, y0, x1, y1), [pts[debuts[j]:debuts[j + 1]] for j in range(np)]))
    return out


def dedans(x, y, anneaux):
    r = False
    for A in anneaux:
        for (x1, y1), (x2, y2) in zip(A, A[1:]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                r = not r
    return r


def vers_wgs(x, y):
    """Lambert 93 vers longitude et latitude."""
    n, C, xs, ys, e = 0.7256077650532670, 11754255.426096, 700000.0, 12655612.049876, 0.08181919106
    R, g = math.hypot(x - xs, y - ys), math.atan((x - xs) / (ys - y))
    li = -math.log(abs(R / C)) / n
    ph = 2 * math.atan(math.exp(li)) - math.pi / 2
    for _ in range(8):
        ph = 2 * math.atan(((1 + e * math.sin(ph)) / (1 - e * math.sin(ph))) ** (e / 2) * math.exp(li)) - math.pi / 2
    return round(math.degrees(g / n) + 3, 5), round(math.degrees(ph), 5)


def simplifier(P, tol):
    if len(P) < 5:
        return P
    garde, pile = {0, len(P) - 1}, [(0, len(P) - 1)]
    if P[0] == P[-1]:                                       # anneau fermé : on coupe au point le plus loin
        m = max(range(len(P)), key=lambda i: math.dist(P[i], P[0]))
        garde.add(m)
        pile = [(0, m), (m, len(P) - 1)]
    while pile:
        a, b = pile.pop()
        (x1, y1), (x2, y2) = P[a], P[b]
        l = math.hypot(x2 - x1, y2 - y1) or 1e-9
        d, k = max(((abs((x2 - x1) * (y1 - P[i][1]) - (x1 - P[i][0]) * (y2 - y1)) / l, i) for i in range(a + 1, b)), default=(0, a))
        if d > tol:
            garde.add(k)
            pile += [(a, k), (k, b)]
    return [P[i] for i in sorted(garde)]


def bruit(cfg, ici, deps, cache):
    """Part des adresses de chaque commune situées dans un secteur « affecté par le bruit » (arrêté préfectoral)."""
    Z = [(t, a, bb, an) for t in ("route", "fer") if cfg.get(t) for a, bb, an in polygones(cfg[t], cache, f"bruit-{t}.zip")]
    tot, dans, garde = collections.Counter(), collections.Counter(), {}
    for dep in sorted(deps):
        with gzip.open(io.BytesIO(octets(f"https://adresse.data.gouv.fr/data/ban/adresses/latest/csv/adresses-{dep}.csv.gz", cache, f"ban-{dep}.csv.gz")), "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter=";"):
                c = r["code_insee"]
                if c not in ici or not r["x"]:
                    continue
                x, y = float(r["x"]), float(r["y"])
                tot[c] += 1
                hit = [k for k, (_, _, b, an) in enumerate(Z) if b[0] <= x <= b[2] and b[1] <= y <= b[3] and dedans(x, y, an)]
                if hit:
                    dans[c] += 1
                    for k in hit:
                        garde[k] = 1
    zones = []
    for k in garde:                                         # contours simplifiés, pour répondre à une adresse précise
        t, a, _, an = Z[k]
        larg = a.get("Largeur_se") or a.get("SECT_AFF") or ""
        cat = a.get("Categorie") or a.get("NVX_CLASS") or ""
        nom = a.get("NOM_RUE") if t == "route" else ""
        nom = m.group(0).replace(" ", "") if (m := re.search(r"\b(A|RN|RD|N|D) ?\d+\w?", nom or "")) else ""
        A = [[list(vers_wgs(*p)) for p in simplifier(q, 4)] for q in an]
        A = [q for q in A if len(q) > 3]
        if A:
            zones.append([t[0], nom, int(float(cat)) if re.fullmatch(r"[\d.]+", cat) else None, int(float(larg)) if re.fullmatch(r"[\d.]+", larg) else None, A])
    c = {i: round(dans[i] / tot[i] * 100, 1) for i in ici if tot[i]}
    if len(c) < len(ici) * .9:
        raise ValueError("bruit : adresses manquantes")
    return {"an": cfg.get("an"), "c": c, "z": zones}


# ---------- assemblage ----------
CLES = ("population", "taxe", "etes", "meteo", "eau", "cantines", "fermes", "air", "bruit")


def jours_depuis(j):
    try:
        return (time.time() - time.mktime(time.strptime(j, "%Y-%m-%d"))) / 86400
    except (TypeError, ValueError):
        return 1e6


def invraisemblable(cle, v, D, Q0):
    """Une valeur très différente de la précédente n'est pas publiée : quelqu'un doit regarder."""
    C0 = Q0.get("c") or {}
    # même nombre de lignes, mais un renseignement effacé : la source a changé de forme (forme.py)
    if cle in ("taxe", "eau"):
        k, neuf = ("tf", v[1]) if cle == "taxe" else ("eau", v)
        ici = [i for i in C0 if C0[i].get(k)]
        forme.vides([C0[i][k] for i in ici], [neuf.get(i) or [] for i in ici], {"taxe foncière": 0, "taxe des ordures ménagères": 1} if cle == "taxe" else
                    {"prix de l'eau": 0, "prix de l'assainissement": lambda e: len(e) > 1 and e[1] is not None}, mini=5)
    if cle == "cantines":
        a, b = ([x for L in X for x in L] for X in ([c["ca"] for c in C0.values() if c.get("ca")], v[1].values()))
        forme.vides(a, b, {"repas par jour": 1, "gestion directe": 2, "cuisiné sur place": 3, "part de bio": lambda x: x[4] is not None}, mini=8)
    if cle == "fermes":
        forme.vides((Q0.get("fermes") or {}).get("l"), v[0], {"site internet des fermes": 3}, mini=8)
    if cle == "population":
        for c in D["communes"]:
            p = v[1].get(c["i"])
            if not p:
                return f"population absente pour {c['n']}"
            if c["p"] and not .75 < p[0] / c["p"] < 1.35 and abs(p[0] - c["p"]) > 60:
                return f"population de {c['n']} : de {c['p']} à {p[0]}"
    if cle == "taxe":
        for i, a in C0.items():
            if a.get("tf") and i in v[1] and abs(v[1][i][0] - a["tf"][0]) > 15:
                return f"taxe foncière : de {a['tf'][0]} à {v[1][i][0]} % pour {i}"
    if cle == "eau":
        for i, a in C0.items():
            x, y = (a.get("eau") or [None])[0], (v.get(i) or [None])[0]
            if x and y and not .5 < y / x < 2:
                return f"prix de l'eau : de {x} à {y} € pour {i}"
    if cle in ("fermes", "cantines"):
        x = len((Q0.get("fermes") or {}).get("l") or []) if cle == "fermes" else sum(1 for a in C0.values() if a.get("ca"))
        y = len(v[0]) if cle == "fermes" else len(v[1])
        if x >= 6 and y < x * .5:
            return f"{cle} : de {x} à {y}"
    return None


CHAMPS = "taxe foncière, population sur 6 ans, jours à 35 °C en 2050, eau, assainissement, soleil, station, km, pluie, 30 °C, gel, station, km".split(", ")


def dep_de(code):
    return code[:2]


def lire_france(site):
    d, C = os.path.join(site, "quotidien"), {}
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if re.fullmatch(r"(\d\d|2[AB])\.json", n):
            C.update(json.load(open(os.path.join(d, n), encoding="utf-8")))
    return C


def fabriquer(site, cfg, cache, auto, refaire_bruit, noter, informer=lambda t: None):
    global MEMOIRE
    MEMOIRE = site if auto else None
    lire = lambda n, d: json.load(open(os.path.join(site, n), encoding="utf-8")) if os.path.exists(os.path.join(site, n)) else d
    D, Q0, C0 = lire("data.json", None), lire("quotidien.json", {}), lire_france(site)
    ici = {c["i"] for c in D["communes"]}
    deps = {i[:3] if i.startswith("97") else i[:2] for i in ici}
    an0 = dict(Q0.get("an") or {})
    complet = bool(Q0 and len(C0) > 34000)                      # sans version précédente entière, tout est repris
    deja = lambda k: an0.get(k) if auto and complet else None
    auj = time.strftime("%Y-%m-%d")
    pris, rates, pareil = {}, {}, set()

    def prendre(cle, f):
        try:
            v = f()
            pb = invraisemblable(cle, v, D, Q0)
            if pb:
                raise ValueError("Résultat inattendu : " + pb)
            pris[cle] = v
            print("·", cle, "ok")
        except Inchange:
            pareil.add(cle)
            print("·", cle, "déjà à jour")
        except Exception as e:                              # une source muette : on garde la dernière version, et on le dit
            if isinstance(e, KeyError) or "is not in list" in str(e):      # colonne lue directement et disparue
                e = forme.FormeChangee(f"colonne introuvable dans la source : {str(e.args[0]).replace(' is not in list', '')}")
            print("· ⚠", cle, ":", e)
            if not complet and cle in ("population", "taxe", "etes", "meteo"):
                raise
            rates[cle] = str(e)

    def si(besoin, f):
        if auto and complet and not besoin:
            raise Inchange
        return f()

    prendre("population", lambda: population(cache, deja("pop")))
    prendre("taxe", lambda: taxe(deja("taxe")))
    prendre("etes", lambda: etes(cache, deja("etes")))
    # météo : l'année finie est cherchée à partir du 11 janvier, puis chaque semaine jusqu'à ce qu'elle soit complète
    finie = int(time.strftime("%Y", time.localtime(time.time() - 10 * 86400))) - 1
    prendre("meteo", lambda: si(an0.get("meteo", 0) < finie and jours_depuis(an0.get("meteo_essai")) >= 7, lambda: stations(finie)))
    prendre("eau", lambda: si(jours_depuis(an0.get("eau_vu")) >= 7, lambda: eau(cache)))
    prendre("cantines", lambda: cantines(ici))
    prendre("fermes", lambda: fermes(ici, deps))
    if cfg.get("air"):
        prendre("air", lambda: air(cfg["air"], ici))
    if cfg.get("bruit"):
        prendre("bruit", lambda: si(refaire_bruit or not Q0.get("bruit"), lambda: bruit(cfg["bruit"], ici, deps, cache)) if refaire_bruit or not Q0.get("bruit") or auto
                else Q0["bruit"])

    an = dict(an0)
    if "meteo" in pris:
        an["meteo_essai"] = auj
    # toute la France, une ligne par commune, dans l'ordre de CHAMPS
    C = C0
    if {"population", "taxe", "etes", "meteo", "eau"} & set(pris) or not complet:
        pop, tx = (pris[k][1] if k in pris else {} for k in ("population", "taxe"))
        ch, ea = pris["etes"][1] if "etes" in pris else {}, pris.get("eau") or {}
        ville = lambda i: "75056" if i.startswith("751") else "69123" if re.match("6938", i) else "13055" if re.fullmatch(r"132(0[1-9]|1[0-6])", i) else i
        ctr = {}
        if "meteo" in pris:
            st, ctr = pris["meteo"][1], centres()
            sol, tem = [x for x in st if x[3]], [x for x in st if x[4] is not None]
            pres = lambda L, la, lo: min(L, key=lambda x: (x[1] - la) ** 2 + ((x[2] - lo) * .68) ** 2)
        C = {}
        for i in sorted(ctr or C0):
            if i[:2] in ("97", "98"):
                continue
            v, a = ville(i), ((C0.get(i) or []) + [None] * 13)[:13]
            p, e = pop.get(i) or pop.get(v), ea.get(i) or ea.get(v) or [None, None]
            if pop:
                a[1] = round((p[0] / p[1] - 1) * 100, 1) if p and p[1] else None
            if tx:
                a[0] = tx[v][0] if v in tx else None
            if ch:
                a[2] = ch[v][0] if v in ch else None
            if ea:
                a[3:5] = e[:2]
            if ctr:
                la, lo = ctr[i]
                x, y = pres(sol, la, lo), pres(tem, la, lo)
                a[5:] = [x[3], x[0], round(km(la, lo, x[1], x[2])), y[4], y[5], y[6], y[0], round(km(la, lo, y[1], y[2]))]
            C[i] = a

    prec = lambda i, k: ((Q0.get("c") or {}).get(i) or {}).get(k)
    Q = {"maj": auj, "an": an, "c": {}}
    for i in sorted(ici):
        f = C.get(i) or [None] * 13
        Q["c"][i] = {"p": list(pris["population"][1][i]) if "population" in pris else prec(i, "p"),
                     "tf": pris["taxe"][1].get(i) if "taxe" in pris else prec(i, "tf"),
                     "x35": pris["etes"][1].get(i) if "etes" in pris else prec(i, "x35"),
                     "eau": pris["eau"].get(i) if "eau" in pris else prec(i, "eau"),
                     "met": f[5:] if f[5] is not None else None,
                     "ca": pris["cantines"][1].get(i) if "cantines" in pris else prec(i, "ca")}
    Q["fermes"] = {"l": pris["fermes"][0], "np": pris["fermes"][1]} if "fermes" in pris else Q0.get("fermes")
    Q["air"] = pris["air"] if "air" in pris else Q0.get("air")
    Q["bruit"] = pris["bruit"] if "bruit" in pris else Q0.get("bruit")

    # nouvelles éditions : dites aux gestionnaires dans le bilan
    for cle, k, v, dit in (("population", "pop", 0, "Insee : population {} publiée et reprise dans le site"), ("taxe", "taxe", 0, "DGFiP : taux {} de taxe foncière repris"),
                           ("meteo", "meteo", 0, "Météo-France : moyennes recalculées jusqu'à {}"), ("cantines", "cantines", 0, "« ma cantine » : bilans {} de part de bio repris")):
        if cle in pris:
            if an0.get(k) and pris[cle][v] != an0[k]:
                informer(dit.format(pris[cle][v]))
            an[k] = pris[cle][v]
    if "etes" in pris:
        if an0.get("etes"):
            informer("Météo-France : nouvelles projections de chaleur reprises")
        an["etes"] = pris["etes"][0]
    if "eau" in pris:
        an["eau_vu"] = auj
    if (cfg.get("bruit") or {}).get("an") and int(auj[:4]) - int(cfg["bruit"]["an"]) >= 5:
        informer(f"Bruit : le classement sonore date de {cfg['bruit']['an']}. Vérifier s'il a été révisé, puis relancer avec --bruit")

    if len(C) < 34000:
        raise ValueError("Résultat inattendu : comparaison nationale incomplète")

    chg = {k: 0 for k in CLES}
    for k, champ in (("population", "p"), ("taxe", "tf"), ("etes", "x35"), ("eau", "eau"), ("cantines", "ca"), ("meteo", "met")):
        chg[k] = sum(1 for i in ici if Q["c"][i][champ] != prec(i, champ))
    chg["fermes"] = len({json.dumps(x) for x in (Q["fermes"] or {}).get("l") or []} ^ {json.dumps(x) for x in (Q0.get("fermes") or {}).get("l") or []})
    chg["air"] = int(Q["air"] != Q0.get("air"))
    chg["bruit"] = int(Q["bruit"] != Q0.get("bruit"))
    for c in D["communes"]:                                 # la population affichée partout dans le site
        p = Q["c"][c["i"]]["p"]
        if p:
            c["p"] = p[0]
    try:
        from journal import assainir
    except ImportError:
        assainir = lambda v: v
    def ecrire(nom, v):
        p = os.path.join(site, nom)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(v, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(p + ".tmp", p)
    Q = assainir(Q)                                         # rien de nouveau : le fichier n'est pas touché
    if {k: x for k, x in Q.items() if k != "maj"} != {k: x for k, x in Q0.items() if k != "maj"}:
        ecrire("quotidien.json", Q)
    if C != C0:
        P = collections.defaultdict(dict)
        for i, a in C.items():
            P[dep_de(i)][i] = assainir(a)
        for dep, L in P.items():
            if any(C0.get(i) != a for i, a in L.items()):
                ecrire(f"quotidien/{dep}.json", L)
    if sum(chg.values()) or "population" in pris:
        ecrire("data.json", D)
    for k in CLES:                                          # noté à la fin : ce qui est dit « à jour » est bien écrit
        if k in rates:
            noter(k, False, rates[k], None)
        elif k in pris or k in pareil:
            noter(k, True, None, chg[k])
    print("·", an, "| changements :", {k: n for k, n in chg.items() if n})
    return sum(chg.values())


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    site, cfg, auto = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8")), "--auto" in sys.argv
    cache = sys.argv[sys.argv.index("--cache") + 1] if "--cache" in sys.argv else tempfile.mkdtemp(prefix="quotidien-")
    os.makedirs(cache, exist_ok=True)
    for d in (os.path.join(ICI, "..", "robot"), os.path.join(ICI, "robot")):
        if os.path.exists(os.path.join(d, "journal.py")):
            sys.path.insert(0, d)
    if not auto:
        fabriquer(site, cfg, cache, False, "--bruit" in sys.argv, lambda *a: None)
        return
    import journal
    noter = lambda k, ok, raison, n: journal.noter(site, "q_" + k, ok, raison, chg=None if n is None else {"ajouts": 0, "retraits": 0, "modifs": n})
    try:
        fabriquer(site, cfg, cache, True, "--bruit" in sys.argv, noter, lambda t: journal.informer(site, t))
    except (SystemExit, Exception) as e:                    # panne d'ensemble : une seule alerte, sur la première ligne
        print("· ⚠", e)
        noter("population", False, str(e), None)


if __name__ == "__main__":
    main()
