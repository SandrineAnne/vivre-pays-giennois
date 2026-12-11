#!/usr/bin/env python3
"""Bilan de la nuit : ce qui a été mis à jour, ce qui ne l'a pas été, et pourquoi.

Les scripts du robot appellent noter() pour chaque source. Le bilan est écrit dans
site/etat.json (aucune donnée personnelle), affiché dans l'onglet « Coulisses » du site,
et sert à prévenir les gestionnaires quand une source échoue plusieurs nuits de suite.

En ligne de commande (utilisé par la tâche de nuit) :
    python3 journal.py site/ debut                      # ouvre le bilan de la nuit
    python3 journal.py site/ noter CLE echec "raison"   # note une source
    python3 journal.py site/ noter CLE ok
"""
import json, os, re, sys, time

LIBELLES = {
    "tourisme": "Sorties, balades et lieux (DATAtourisme)",
    "ft_ag": "Agences France Travail",
    "ft_lbb": "Entreprises qui recrutent (France Travail)",
    "ft_ev": "Événements emploi (France Travail)",
    "ft_off": "Chiffres de l'emploi du bassin (France Travail)",
    "offres": "Offres d'emploi détaillées (France Travail)",
    "sante": "Professionnels et lieux de santé (Assurance maladie, FINESS)",
    "controle": "Contrôle avant publication",
}


def expliquer(texte):
    """Traduit un message technique en raison compréhensible + consigne pour le gestionnaire."""
    t = (texte or "").lower()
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


def noter(dossier, cle, ok, raison=None, chg=None):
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
    else:
        # une seule nuit comptée même si la tâche est relancée plusieurs fois le même jour
        if s.get("jour_echec") != jour:
            s["suite"] = s.get("suite", 0) + 1
        s["jour_echec"] = jour
        s["ok"] = False
        s["chg"] = None
        s["raison"], s["consigne"] = expliquer(raison)
        s["detail"] = (raison or "")[:240]
    ecrire(dossier, E)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[2] == "debut":
        debut(sys.argv[1])
    elif len(sys.argv) >= 5 and sys.argv[2] == "noter":
        noter(sys.argv[1], sys.argv[3], sys.argv[4] == "ok", sys.argv[5] if len(sys.argv) > 5 else None)
    else:
        sys.exit(__doc__)
