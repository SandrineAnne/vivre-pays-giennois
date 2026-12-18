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
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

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


urllib.request.install_opener(urllib.request.build_opener(_RedirectionSure))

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
    "controle": "Contrôle avant publication",
}


def expliquer(texte):
    """Traduit un message technique en raison compréhensible + consigne pour le gestionnaire."""
    t = (texte or "").lower()
    if "grist" in t and ("401" in t or "403" in t or "404" in t):
        return ("Le document Grist des contenus n'est plus lisible par le robot (partage public retiré, document déplacé ou supprimé).",
                "Dans Grist : Partager → « Accès public » en lecture ; ou corriger l'identifiant du document dans contenus-grist.json.")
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
        s["vu"] = False  # sera remis à vrai par chaque source traitée cette nuit
    ecrire(dossier, E)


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
        s["detail"] = assainir(raison)[:240]
    ecrire(dossier, E)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[2] == "debut":
        debut(sys.argv[1])
    elif len(sys.argv) >= 5 and sys.argv[2] == "noter":
        noter(sys.argv[1], sys.argv[3], sys.argv[4] == "ok", sys.argv[5] if len(sys.argv) > 5 else None)
    else:
        sys.exit(__doc__)
