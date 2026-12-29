#!/usr/bin/env python3
"""Mise à jour des entreprises du territoire, sans clé d'accès.

Source : répertoire officiel des entreprises (SIRENE, Insee), lu par l'API « Recherche
d'entreprises » de l'État (recherche-entreprises.api.gouv.fr), commune par commune.

Usage : python3 maj_entreprises.py site/data.json site/entreprises.json

Ce qui est gardé : les établissements actifs, situés dans une commune du territoire, des
sociétés (formes juridiques 5xxx et 6xxx), avec ou sans salarié.

Ce qui est écarté, pour ne publier aucune donnée personnelle :
- les entrepreneurs individuels et micro-entrepreneurs (leur entreprise porte leur nom) ;
- les sociétés civiles immobilières (patrimoine familial, souvent au nom de la famille) ;
- toute unité ou tout établissement en « diffusion partielle » (opposition auprès de l'Insee).
Les dirigeants renvoyés par l'API ne sont jamais lus ni enregistrés.

Prudence : si l'API répond mal ou renvoie nettement moins d'établissements que la veille,
le fichier de la veille est gardé et le bilan de la nuit le signale.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
import forme, journal

API = "https://recherche-entreprises.api.gouv.fr/search?"
SCI = {"6540", "6541", "6542", "6543", "6544"}

DIV = {
    "01": "Agriculture, élevage, chasse", "02": "Sylviculture et exploitation forestière", "03": "Pêche et aquaculture",
    "05": "Extraction de houille", "06": "Extraction d'hydrocarbures", "07": "Extraction de minerais métalliques",
    "08": "Autres industries extractives", "09": "Services de soutien aux industries extractives",
    "10": "Industries alimentaires", "11": "Fabrication de boissons", "12": "Fabrication de produits à base de tabac",
    "13": "Fabrication de textiles", "14": "Industrie de l'habillement", "15": "Industrie du cuir et de la chaussure",
    "16": "Travail du bois", "17": "Industrie du papier et du carton", "18": "Imprimerie",
    "19": "Cokéfaction et raffinage", "20": "Industrie chimique", "21": "Industrie pharmaceutique",
    "22": "Produits en caoutchouc et en plastique", "23": "Autres produits minéraux non métalliques", "24": "Métallurgie",
    "25": "Fabrication de produits métalliques", "26": "Produits informatiques, électroniques et optiques",
    "27": "Fabrication d'équipements électriques", "28": "Fabrication de machines et équipements",
    "29": "Industrie automobile", "30": "Autres matériels de transport", "31": "Fabrication de meubles",
    "32": "Autres industries manufacturières", "33": "Réparation et installation de machines",
    "35": "Électricité, gaz, vapeur", "36": "Captage, traitement et distribution d'eau",
    "37": "Collecte et traitement des eaux usées", "38": "Collecte, traitement et recyclage des déchets", "39": "Dépollution",
    "41": "Construction de bâtiments", "42": "Génie civil", "43": "Travaux de construction spécialisés",
    "45": "Commerce et réparation automobile", "46": "Commerce de gros", "47": "Commerce de détail",
    "49": "Transports terrestres", "50": "Transports par eau", "51": "Transports aériens",
    "52": "Entreposage et logistique", "53": "Poste et courrier", "55": "Hébergement", "56": "Restauration",
    "58": "Édition", "59": "Cinéma, vidéo, musique", "60": "Radio et télévision", "61": "Télécommunications",
    "62": "Programmation et conseil informatique", "63": "Services d'information", "64": "Services financiers",
    "65": "Assurance", "66": "Auxiliaires de services financiers", "68": "Activités immobilières",
    "69": "Activités juridiques et comptables", "70": "Sièges sociaux, conseil de gestion",
    "71": "Architecture et ingénierie", "72": "Recherche-développement", "73": "Publicité et études de marché",
    "74": "Autres activités spécialisées", "75": "Activités vétérinaires", "77": "Location et location-bail",
    "78": "Emploi (intérim, placement)", "79": "Agences de voyage", "80": "Sécurité et enquêtes",
    "81": "Services aux bâtiments, paysage", "82": "Services administratifs de soutien", "84": "Administration publique",
    "85": "Enseignement", "86": "Santé humaine", "87": "Hébergement médico-social", "88": "Action sociale sans hébergement",
    "90": "Arts du spectacle", "91": "Bibliothèques, musées, patrimoine", "92": "Jeux de hasard et d'argent",
    "93": "Sport et loisirs", "94": "Organisations associatives", "95": "Réparation d'ordinateurs et de biens personnels",
    "96": "Autres services personnels", "97": "Ménages employeurs", "98": "Production pour usage propre",
    "99": "Activités extraterritoriales",
}
SECTIONS = [("A", 1, 3), ("B", 5, 9), ("C", 10, 33), ("D", 35, 35), ("E", 36, 39), ("F", 41, 43), ("G", 45, 47),
            ("H", 49, 53), ("I", 55, 56), ("J", 58, 63), ("K", 64, 66), ("L", 68, 68), ("M", 69, 75), ("N", 77, 82),
            ("O", 84, 84), ("P", 85, 85), ("Q", 86, 88), ("R", 90, 93), ("S", 94, 96), ("T", 97, 98), ("U", 99, 99)]


def section(div):
    try:
        d = int(div)
    except (TypeError, ValueError):
        return ""
    return next((s for s, a, b in SECTIONS if a <= d <= b), "")


# L'Insee change de nomenclature les 5 et 6 janvier 2027 (NAF rév. 2 → NAF 2025), dans la même colonne. Le chapitre 45
# (automobile) disparaît : garages en 95, ventes de véhicules et de pièces en 46 et 47. La dernière lettre dit la nomenclature.
NAF_2025 = set("GHJKLY")
AUTO_2025 = ("46.71", "46.72", "46.73", "47.81", "47.82", "47.83", "47.92G", "95.31", "95.32")


def activite(naf):
    """Secteur et libellé affichés, que le code soit ancien ou nouveau : un garage reste un garage."""
    naf = naf or ""
    div = "45" if naf[-1:] in NAF_2025 and naf.startswith(AUTO_2025) else naf[:2]
    return section(div), DIV.get(div, "")


def get(url, essais=5):
    for i in range(essais):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "robot-vivre-dans"}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(3 * (i + 1))
                continue
            raise
        except Exception:
            if i == essais - 1:
                raise
            time.sleep(3 * (i + 1))
    raise RuntimeError("l'API ne répond pas")


def nombre(v):
    try:
        return round(float(v), 5)
    except (TypeError, ValueError):
        return None


def commune(insee, cles=None):
    """Établissements des sociétés actives d'une commune. cles : colonnes rencontrées, entreprises puis établissements."""
    out, page, pages = [], 1, 1
    while page <= pages and page <= 400:
        q = urllib.parse.urlencode({"code_commune": insee, "etat_administratif": "A", "est_entrepreneur_individuel": "false",
                                    "per_page": 25, "page": page})
        rep = get(API + q)
        pages = rep.get("total_pages") or 1
        for u in rep.get("results") or []:
            if cles is not None:
                cles[0].update(u)
                for e in u.get("matching_etablissements") or []:
                    cles[1].update(e)
            nj = str(u.get("nature_juridique") or "")
            if nj[:1] not in ("5", "6") or nj in SCI or u.get("statut_diffusion") == "P":
                continue
            nom = (u.get("nom_complet") or "").strip()
            if not nom or "[ND]" in nom.upper():
                continue
            for e in u.get("matching_etablissements") or []:
                if str(e.get("commune")) != insee or e.get("etat_administratif") != "A" or e.get("statut_diffusion_etablissement") == "P":
                    continue
                naf = e.get("activite_principale") or u.get("activite_principale") or ""
                ens = [x for x in (e.get("liste_enseignes") or []) if x and x.strip().lower() != nom.lower()]
                out.append([nom[:90], (ens[0].strip().title() if ens else "")[:60], *activite(naf),
                            e.get("tranche_effectif_salarie") or "", nombre(e.get("latitude")), nombre(e.get("longitude")), insee,
                            e.get("siret") or ""])
        page += 1
        time.sleep(0.2)  # l'API accepte 7 appels par seconde
    return out


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    path_data, path_ent = sys.argv[1], sys.argv[2]
    dossier = os.path.dirname(os.path.abspath(path_data))
    D = json.load(open(path_data, encoding="utf-8"))
    communes = [c["i"] for c in D.get("communes", []) if c.get("i")]
    avant = []
    if os.path.exists(path_ent):
        try:
            avant = json.load(open(path_ent, encoding="utf-8")).get("e") or []
        except Exception:
            avant = []
    try:
        rows, vus, cles = [], set(), (set(), set())
        for c in communes:
            for r in commune(c, cles):
                if r[8] and r[8] in vus:
                    continue
                vus.add(r[8])
                rows.append(r)
        if cles[0] and "statut_diffusion" not in cles[0]:     # sans elle, une entreprise qui refuse la diffusion serait affichée
            raise forme.FormeChangee("colonne introuvable dans la source « entreprises » : statut_diffusion")
        forme.colonnes(dossier, "entreprises", [cles[0]], ("nom_complet", "nature_juridique", "statut_diffusion", "activite_principale", "matching_etablissements"))
        if cles[1]:
            forme.colonnes(dossier, "établissements", [cles[1]], ("siret", "commune", "etat_administratif", "statut_diffusion_etablissement", "activite_principale",
                                                                 "liste_enseignes", "tranche_effectif_salarie", "latitude", "longitude"))
        rows = journal.assainir(rows)
        if not rows:
            raise RuntimeError("aucune entreprise trouvée")
        if len(avant) >= 50 and len(rows) < 0.7 * len(avant):
            raise RuntimeError(f"Baisse anormale des entreprises ({len(avant)} → {len(rows)}) : version de la veille gardée.")
        forme.vides(avant, rows, {"enseigne": 1, "activité": 3, "effectif": 4, "position": 5})
        forme.groupes(avant, rows, 2, mini=30)
        rows.sort(key=lambda r: (r[7], r[0].lower()))
        auj = time.strftime("%Y-%m-%d")
        rows = [r[:8] for r in rows]
        chg = journal.compter(avant, rows, cle=lambda r: (r[0], r[7], r[5], r[6]))
        tmp = path_ent + ".tmp"
        json.dump({"maj": auj, "e": rows}, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path_ent)
        D.setdefault("majs", {})["entr"] = auj
        tmp = path_data + ".tmp"
        json.dump(D, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path_data)
        journal.noter(dossier, "entr", True, chg=chg)
        print(f"Entreprises : {len(rows)} établissements de sociétés actives.")
    except Exception as e:
        journal.noter(dossier, "entr", False, str(e))
        sys.exit(f"Entreprises : {e}")


if __name__ == "__main__":
    import journal  # bilan de la nuit (site/etat.json)
    main()
