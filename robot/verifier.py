#!/usr/bin/env python3
"""Contrôle avant publication des sites « Vivre dans… ».

Les seuils viennent de data.json → cfg.controle (calculés par construire.py à 70 % de ce qui a été construit).

Usage : python3 verifier.py site/

Vérifie que les fichiers de données sont lisibles et complets. Si un fichier est abîmé
ou anormalement vide, le script sort en erreur : la tâche de nuit remet alors la version
précédente (déjà publiée) et prévient le propriétaire du dépôt. Le site ne publie donc
jamais de données cassées.
"""
import json, os, re, sys

DANGER = re.compile(r"<[a-zA-Z/!?]|^\s*(javascript:|vbscript:|data:[a-z0-9.+-]*[/;,]|file:/)", re.I)   # « << Nom >> » reste permis

dossier = sys.argv[1] if len(sys.argv) > 1 else "site"
problemes = []


def suspect(v):
    """Première chaîne qui ressemble à du code (balise, adresse « javascript: »), sinon None."""
    if isinstance(v, dict):
        v = list(v.keys()) + list(v.values())
    if isinstance(v, list):
        return next((s for s in map(suspect, v) if s), None)
    return v if isinstance(v, str) and DANGER.search(v) else None


def lire(nom):
    try:
        d = json.load(open(os.path.join(dossier, nom), encoding="utf-8"))
        s = suspect(d)
        if s:
            problemes.append(f"{nom} : contenu suspect (balise ou script) : {s[:60]!r}")
        return d
    except (OSError, ValueError) as err:
        problemes.append(f"{nom} illisible ({err})")
        return None


D = lire("data.json")
if D:
    controle = (D.get("cfg") or {}).get("controle") or {}
    minimum = {k: controle.get(k, v) for k, v in {"communes": 50, "ecoles": 50, "arrets": 50, "equip": 200}.items()}
    for cle, n in minimum.items():
        if len(D.get(cle) or []) < n:
            problemes.append(f"data.json : « {cle} » incomplet ({len(D.get(cle) or [])} < {n})")
    L = D.get("L") or {}
    if len(L.get("ps") or []) < controle.get("ps", 20) or len(L.get("finess") or []) < controle.get("finess", 5):
        problemes.append("data.json : professionnels ou lieux de santé anormalement peu nombreux")
    ft = D.get("ft") or {}
    if ft.get("maj") and len(ft.get("ag") or []) < 3:  # pas encore branché : rien à contrôler
        problemes.append("data.json : agences France Travail manquantes")
T = lire("tourisme.json")
if T is not None and T.get("maj"):
    mini = ((D or {}).get("cfg") or {}).get("controle") or {}
    if len(T.get("poi") or []) < mini.get("poi", 100) or len(T.get("bal") or []) < mini.get("bal", 30):
        problemes.append("tourisme.json : lieux ou balades anormalement peu nombreux")
lire("adresses.json")
for facultatif in ("corrections.json", "etat.json", "loyers_fr.json"):
    if os.path.exists(os.path.join(dossier, facultatif)):
        lire(facultatif)
if os.path.exists(os.path.join(dossier, "emploi.json")):
    E = lire("emploi.json")
    if E is not None and not E.get("of"):
        problemes.append("emploi.json : aucune offre")

if problemes:
    print("Contrôle échoué :")
    for p in problemes:
        print(" -", p)
    sys.exit(1)
print("Contrôle réussi : toutes les données sont lisibles et complètes.")
