#!/usr/bin/env python3
"""Bilan de la nuit : ce qui a été mis à jour, ce qui ne l'a pas été, et pourquoi.

Les scripts du robot appellent noter() pour chaque source. Le bilan est écrit dans
site/etat.json (aucune donnée personnelle), qui sert au site pour dater chaque bloc,
et sert à prévenir les gestionnaires quand une source échoue plusieurs nuits de suite.

En ligne de commande (utilisé par la tâche de nuit) :
    python3 journal.py site/ debut                      # ouvre le bilan de la nuit
    python3 journal.py site/ noter CLE echec "raison"   # note une source
    python3 journal.py site/ noter CLE ok
"""
import gzip, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, urllib.response

SECRETS = ("DATATOURISME_KEY", "FT_CLIENT_ID", "FT_CLIENT_SECRET", "GRIST_KEY", "GITHUB_TOKEN", "GH_TOKEN")


def secret(nom):
    """Lit un secret dans l'environnement, sans espace ni retour à la ligne parasite (copier-coller)."""
    return (os.environ.get(nom) or "").strip()


def propre(texte):
    """Retire d'un message tout secret et tout jeton avant de l'écrire : etat.json est public."""
    t = str(texte or "")
    for nom in SECRETS:
        brut = os.environ.get(nom) or ""
        for v in {brut, brut.strip()}:
            if len(v) >= 6:
                t = t.replace(v, "***").replace(urllib.parse.quote(v, safe=""), "***")
    t = re.sub(r"(?i)(bearer\s+|x-api-key\W+|client_secret=|access_token\W+)[A-Za-z0-9._~+/=-]{8,}", r"\1***", t)
    return t


class _RedirectionSure(urllib.request.HTTPRedirectHandler):
    """Une clé ou un jeton n'est jamais renvoyé vers un autre serveur, ni en clair (http)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        avec_cle = any(k.lower() in ("authorization", "x-api-key") for k in list(req.headers) + list(req.unredirected_hdrs))
        hote = lambda u: (urllib.parse.urlsplit(u).hostname or "").lower()
        if not newurl.lower().startswith("https://") or (avec_cle and hote(newurl) != hote(req.full_url)):
            raise urllib.error.HTTPError(req.full_url, code, "redirection refusée par sécurité", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)



class _Deplie(urllib.request.BaseHandler):
    """Certains portails compressent leur réponse sans qu'on le demande : on la déplie.
    Un fichier lui-même compressé (« .gz ») est laissé tel quel."""
    def http_response(self, req, r):
        if (r.headers.get("Content-Encoding") or "").lower() == "gzip" and not urllib.parse.urlsplit(req.full_url).path.endswith((".gz", ".tgz")):
            clair = urllib.response.addinfourl(gzip.GzipFile(fileobj=r), r.headers, req.full_url, r.code)
            clair.msg = r.msg
            return clair
        return r
    https_response = http_response


class _Obstine:
    """Une coupure de quelques secondes ne doit pas coûter une journée : toute demande est refaite
    (3 essais, délai demandé par la source respecté). Au plus 2 minutes d'attente par script."""
    ESSAIS, BUDGET = 3, 120

    def __init__(self, ouvreur):
        self._o, self._reste = ouvreur, self.BUDGET

    def __getattr__(self, nom):
        return getattr(self._o, nom)

    def open(self, req, data=None, timeout=60):
        for essai in range(1, self.ESSAIS + 1):
            attente = 4 * essai
            try:
                return self._o.open(req, data, timeout)
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500:
                    raise                       # clé refusée, page absente : réessayer ne sert à rien
                ra = (e.headers.get("Retry-After") or "") if e.headers else ""
                attente = max(attente, int(ra)) if ra.isdigit() else attente
                err = e
            except OSError as e:                # réseau coupé, délai dépassé
                err = e
            if essai == self.ESSAIS or attente > self._reste:
                raise err
            self._reste -= attente
            time.sleep(attente)


urllib.request.install_opener(_Obstine(urllib.request.build_opener(_RedirectionSure, _Deplie)))

_SCHEMA = re.compile(r"^(javascript:|vbscript:|data:[a-z0-9.+-]*[/;,]|file:/)", re.I)
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029]")


def assainir(v):
    """Rend inoffensive toute donnée reçue d'une source extérieure avant de l'écrire dans le site :
    pas de balise, pas de caractère de contrôle, pas d'adresse « javascript: »."""
    if isinstance(v, dict):
        return {k: assainir(x) for k, x in v.items()}
    if isinstance(v, list):
        return [assainir(x) for x in v]
    if isinstance(v, str):
        v = _CTRL.sub(" ", v).replace("<<", "«").replace(">>", "»").replace("<", "‹").replace(">", "›")
        return "" if _SCHEMA.match(re.sub(r"[\t\n\r]", "", v).strip()) else v
    return v


def lien(u):
    """Garde une adresse web seulement si elle commence par http:// ou https://."""
    u = (u or "").strip() if isinstance(u, str) else ""
    return u[:300] if re.match(r"(?i)^https?://[^\s\"'<>]+$", u) else ""

LIBELLES = {
    "tourisme": "Sorties, balades et lieux (DATAtourisme)",
    "ft_ag": "Agences France Travail",
    "ft_lbb": "Entreprises qui recrutent (France Travail)",
    "ft_ev": "Événements emploi (France Travail)",
    "ft_off": "Chiffres de l'emploi du bassin (France Travail)",
    "offres": "Offres d'emploi détaillées (France Travail)",
    "sante": "Professionnels et lieux de santé (Assurance maladie, FINESS)",
    "carbu": "Prix des carburants (prix-carburants.gouv.fr)",
    "dae": "Défibrillateurs (Géo'DAE)",
    "entr": "Entreprises du territoire (SIRENE, Insee)",
    "contenus": "Textes, rencontres et contacts (Grist)",
    "vie": "Comparaison de l'accueil : nuit, garde d'enfants, métiers (une fois par mois)",
    "q_air": "Qualité de l'air (Atmo)",
    "q_eau": "Prix de l'eau (observatoire SISPEA, chaque semaine)",
    "q_cantines": "Cantines scolaires (« ma cantine »)",
    "q_fermes": "Fermes bio en vente directe (Agence Bio)",
    "q_population": "Population (Insee, à chaque édition)",
    "q_taxe": "Taxe foncière (DGFiP, à chaque édition)",
    "q_meteo": "Soleil, pluie, chaleur et gel (Météo-France, chaque année)",
    "q_etes": "Jours très chauds vers 2050 (Météo-France, à chaque édition)",
    "q_bruit": "Bruit des grands axes (préfecture, tous les cinq ans environ)",
    "controle": "Contrôle avant publication",
}


def expliquer(texte):
    """Traduit un message technique en raison compréhensible + consigne pour le gestionnaire."""
    t = (texte or "").lower()
    if "format changé" in t:                    # voir forme.py ; le nom de la colonne est dit tel quel
        quoi = texte[t.index("format changé") + len("format changé"):].lstrip(" :")
        return (f"La source a changé de forme : {quoi}. La dernière version valide est gardée.",
                "Cela ne se réglera pas tout seul. Prévenir la personne qui suit la partie technique : le nouveau nom est à écrire dans le programme de cette source (dossier robot).")
    if "grist" in t and ("401" in t or "403" in t or "404" in t):
        return ("Le document Grist des contenus n'est plus lisible par le robot (partage public retiré, document déplacé ou supprimé).",
                "Dans Grist : Partager → « Accès public » en lecture ; ou corriger l'identifiant du document dans contenus-grist.json.")
    if "grist" in t and "429" in t:
        return ("Grist a refusé : la limite d'appels de l'offre est atteinte (3 000 par mois et par compte pour l'offre gratuite, tous documents confondus).",
                "Le site n'est pas touché ; les textes attendront le mois suivant. Si cela revient : un compte Grist par site, une autre instance, ou l'offre payante.")
    if "résultat inattendu" in t or "incomplet" in t or "introuvable" in t:
        return ("La source a renvoyé des données très différentes ou incomplètes : la dernière version valide est gardée par précaution.",
                "Comparer avec le site de la source (la valeur en cause est dans le détail). Si le changement est réel, prévenir la personne qui suit la partie technique.")
    if "programme arrêté" in t:
        return ("Le programme de cette source s'est arrêté avant la fin.",
                "Rien à faire si c'est passager : nouvel essai au passage suivant. Au-delà de deux jours, prévenir la personne qui suit la partie technique.")
    if "404" in t or "not found" in t:
        return ("La source ne répond plus à cette adresse : panne de son côté, ou service déplacé.",
                "Rien à faire le premier jour : nouvel essai au passage suivant. Au-delà de deux jours, prévenir la personne qui suit la partie technique : l'adresse a peut-être changé.")
    if "429" in t or "too many" in t:
        return ("La source a refusé : trop de demandes à la fois.",
                "Rien à faire : ça se règle seul la nuit suivante.")
    if "absent" in t or "401" in t or "403" in t or "invalid_client" in t or "unauthorized" in t or "forbidden" in t:
        return ("Clé d'accès absente, refusée ou expirée.",
                "Renouveler la clé chez le fournisseur, puis la remplacer dans GitHub : Settings → Secrets and variables → Actions.")
    if "baisse anormale" in t:
        return ("Baisse anormale du nombre de données : version de la veille gardée par précaution.",
                "Vérifier sur le site de la source. Si la baisse est réelle, la nouvelle version passera dès qu'elle sera stable.")
    if "vide" in t or "aucune donnée" in t or "aucune offre" in t:
        return ("La source n'a rien renvoyé.",
                "Rien à faire si c'est passager ; au-delà de quelques nuits, vérifier que le service existe toujours.")
    if "contrôle" in t:
        return ("Les données du jour étaient incomplètes : toute la mise à jour de la nuit a été écartée.",
                "Ouvrir le détail de la tâche de nuit dans l'onglet Actions de GitHub, ou prévenir la personne qui gère le dépôt.")
    if "timed out" in t or "timeout" in t or "urlopen" in t or "connection" in t or re.search(r"\b5\d\d\b", t):
        return ("La source était injoignable ou en panne.",
                "Rien à faire si c'est passager ; au-delà de quelques nuits, vérifier que le service fonctionne.")
    return ("Erreur technique imprévue.",
            "Prévenir la personne qui gère le dépôt (détail dans l'onglet Actions de GitHub).")


def _chemin(dossier):
    return os.path.join(dossier, "etat.json")


def lire(dossier):
    try:
        return json.load(open(_chemin(dossier), encoding="utf-8"))
    except (OSError, ValueError):
        return {"sources": {}}


def ecrire(dossier, E):
    tmp = _chemin(dossier) + ".tmp"
    json.dump(E, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, _chemin(dossier))


def debut(dossier):
    E = lire(dossier)
    E["nuit"] = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
    for s in E.get("sources", {}).values():
        s["avant"] = bool(s.get("vu"))   # attendue aujourd'hui aussi (voir manquantes)
        s["vu"] = False  # sera remis à vrai par chaque source traitée cette nuit
    if E["nuit"][:10] != E.get("jour_passages"):
        E["jour_passages"], E["passages"] = E["nuit"][:10], 0
    E["passages"] = E.get("passages", 0) + 1
    ecrire(dossier, E)


def manquantes(dossier):
    """Une source traitée hier et dont on ne sait rien aujourd'hui : son programme s'est arrêté en route
    (plantage, délai dépassé). Sans ce contrôle, personne ne serait prévenu."""
    for k, s in lire(dossier).get("sources", {}).items():
        if s.get("avant") and not s.get("vu") and k not in ("controle", "vie"):
            noter(dossier, k, False, "Programme arrêté avant la fin (délai dépassé ou erreur) : aucune réponse pour cette source")


def informer(dossier, texte):
    """Une bonne nouvelle à dire aux gestionnaires (nouvelle édition reprise). Gardée 60 jours, dite une seule fois."""
    E, jour = lire(dossier), time.strftime("%Y-%m-%d")
    limite = time.strftime("%Y-%m-%d", time.localtime(time.time() - 60 * 86400))
    L = [i for i in E.get("infos", []) if i.get("j", "") >= limite]
    if not any(i["t"] == texte for i in L):
        L.append({"j": jour, "t": assainir(propre(texte))[:240]})
    E["infos"] = L[-20:]
    ecrire(dossier, E)


def historiser(dossier):
    """Garde une ligne par jour pendant 90 jours : sources à jour, sources en échec, changements.
    Si le robot passe plusieurs fois dans la journée, c'est le dernier passage qui compte."""
    E = lire(dossier)
    j = (E.get("nuit") or "")[:10]
    S = {k: s for k, s in E.get("sources", {}).items() if s.get("vu")}
    if not j or not S:
        return E
    ligne = {"j": j, "ok": sum(1 for s in S.values() if s.get("ok")), "ko": sorted(k for k, s in S.items() if not s.get("ok")),
             "chg": sum((s.get("chg") or {}).get(x, 0) for s in S.values() for x in ("ajouts", "retraits", "modifs"))}
    H = [h for h in E.get("hist", []) if h.get("j") != j]
    veille = [h for h in E.get("hist", []) if h.get("j") == j]
    if veille:
        ligne["chg"] = max(ligne["chg"], veille[0].get("chg", 0))
    E["hist"] = sorted(H + [ligne], key=lambda h: h["j"])[-90:]
    ecrire(dossier, E)
    return E


def compter(avant, apres, cle=lambda r: json.dumps(r[:2], ensure_ascii=False)):
    """Compare deux listes de lignes : nombre d'ajouts, de retraits et de lignes modifiées
    (une ligne modifiée = même lieu, contenu différent)."""
    from collections import Counter
    ser = lambda r: json.dumps(r, ensure_ascii=False, sort_keys=True)
    A, B = Counter(ser(r) for r in (avant or [])), Counter(ser(r) for r in (apres or []))
    retires = [r for r in (avant or []) if A[ser(r)] > B[ser(r)]]
    ajoutes = [r for r in (apres or []) if B[ser(r)] > A[ser(r)]]
    kr, ka = Counter(str(cle(r)) for r in retires), Counter(str(cle(r)) for r in ajoutes)
    modifs = sum(min(kr[k], ka[k]) for k in kr)
    return {"ajouts": len(ajoutes) - modifs, "retraits": len(retires) - modifs, "modifs": modifs}


def additionner(*cs):
    return {k: sum(c.get(k, 0) for c in cs if c) for k in ("ajouts", "retraits", "modifs")}


def noter(dossier, cle, ok, raison=None, chg=None, avert=None):
    E = lire(dossier)
    jour = time.strftime("%Y-%m-%d")
    s = E.setdefault("sources", {}).setdefault(cle, {})
    s["lib"] = LIBELLES.get(cle, cle)
    s["essai"] = jour
    s["vu"] = True
    if ok:
        s.update(ok=True, maj=jour, suite=0)
        s.pop("forme", None)
        if chg is not None:
            s["chg"] = chg
        for k in ("raison", "consigne", "detail", "jour_echec"):
            s.pop(k, None)
        if avert:
            s["avert"] = [assainir(str(a))[:200] for a in avert][:12]
        else:
            s.pop("avert", None)
    else:
        # une seule nuit comptée même si la tâche est relancée plusieurs fois le même jour
        if s.get("jour_echec") != jour:
            s["suite"] = s.get("suite", 0) + 1
        s["jour_echec"] = jour
        s["ok"] = False
        s["chg"] = None
        raison = propre(raison)
        s["raison"], s["consigne"] = expliquer(raison)
        s["raison"] = assainir(s["raison"])[:400]
        if "format changé" in (raison or "").lower():
            s["forme"] = True                   # alerte dès le premier passage (bilan.py)
        else:
            s.pop("forme", None)
        s["detail"] = assainir(raison)[:240]
    ecrire(dossier, E)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[2] == "debut":
        debut(sys.argv[1])
    elif len(sys.argv) >= 5 and sys.argv[2] == "noter":
        noter(sys.argv[1], sys.argv[3], sys.argv[4] == "ok", sys.argv[5] if len(sys.argv) > 5 else None)
    else:
        sys.exit(__doc__)
