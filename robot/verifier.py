#!/usr/bin/env python3
"""Contrôle avant publication des sites « Vivre dans… » (Pays Giennois, Loges…).

Usage : python3 verifier.py site/

Vérifie que les fichiers de données sont lisibles et complets. Si un fichier est abîmé
ou anormalement vide, le script sort en erreur : la tâche de nuit remet alors la version
précédente (déjà publiée) et prévient le propriétaire du dépôt. Le site ne publie donc
jamais de données cassées.
"""
import json, os, sys

dossier = sys.argv[1] if len(sys.argv) > 1 else "site"
problemes = []


def lire(nom):
    try:
        return json.load(open(os.path.join(dossier, nom), encoding="utf-8"))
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
    if len(L.get("ps") or []) < 20 or len(L.get("finess") or []) < 5:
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
