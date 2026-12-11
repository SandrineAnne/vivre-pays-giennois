#!/usr/bin/env python3
"""Résumé de la nuit pour les gestionnaires.

Usage : python3 bilan.py site/ "Nom du site" URL_DU_SITE

- écrit le résumé lisible dans le récapitulatif de la tâche GitHub ($GITHUB_STEP_SUMMARY) ;
- écrit /tmp/fiche.md : le texte de la fiche « Données non mises à jour » ;
- renvoie à GitHub (sorties de l'étape) :
    persistant=oui  si une source échoue depuis au moins 2 nuits (ou si le contrôle a échoué)
    tout_ok=oui     si tout a été mis à jour cette nuit
    signature=...   la liste des sources en échec (pour ne relancer un courriel que si elle change)
"""
import json, os, sys

dossier, nom, url = sys.argv[1], sys.argv[2], sys.argv[3]
E = json.load(open(os.path.join(dossier, "etat.json"), encoding="utf-8"))
S = {k: v for k, v in E.get("sources", {}).items() if v.get("vu")}
dfr = lambda d: "/".join(reversed(d.split("-"))) if d else "jamais"
echecs = {k: v for k, v in S.items() if not v.get("ok")}
persistants = {k: v for k, v in echecs.items() if v.get("suite", 0) >= 2 or k == "controle"}

lignes = [f"## {nom} — bilan de la nuit du {dfr(E.get('nuit', '')[:10])}", ""]
if not echecs:
    lignes.append("✔ Toutes les données ont été mises à jour.")
else:
    lignes += ["| Données | Cette nuit | Données affichées datées du | Échoue depuis | Pourquoi | Que faire |",
               "|---|---|---|---|---|---|"]
    for k, v in sorted(S.items(), key=lambda kv: kv[1].get("ok", False)):
        if v.get("ok"):
            lignes.append(f"| {v['lib']} | ✔ à jour | {dfr(v.get('maj'))} | | | |")
        else:
            n = v.get("suite", 1)
            lignes.append(f"| {v['lib']} | ⚠ non mise à jour | {dfr(v.get('maj'))} | {n} nuit{'s' if n > 1 else ''} "
                          f"| {v.get('raison', '')} | {v.get('consigne', '')} |")
a_retirer = [c for c in E.get("corrections", []) if c.get("retirer")]
if a_retirer:
    lignes += ["", "**Corrections locales à retirer** (la source officielle est maintenant à jour) : "
               + ", ".join(c["nom"] for c in a_retirer) + ". Supprimer ces lignes de `site/corrections.json`."]
texte = "\n".join(lignes) + "\n"

if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(texte)
print(texte)

signature = ",".join(sorted(persistants))
fiche = (f"Le robot de nuit du site **{nom}** n'arrive plus à mettre à jour certaines données. "
         f"Le site continue d'afficher la dernière version valide, avec sa date (onglet « Coulisses » : {url}#coulisses).\n\n"
         + texte.split("\n", 2)[2] +
         "\nCette fiche est tenue à jour chaque nuit par le robot et se ferme toute seule quand tout est revenu.\n"
         "Pour recevoir ces alertes par courriel : bouton **Watch** en haut de la page du dépôt → « All Activity » "
         "ou « Custom » → « Issues ».\n\n"
         f"<!-- signature:{signature} -->\n")
open("/tmp/fiche.md", "w", encoding="utf-8").write(fiche)

if os.environ.get("GITHUB_OUTPUT"):
    with open(os.environ["GITHUB_OUTPUT"], "a") as o:
        o.write(f"persistant={'oui' if persistants else 'non'}\n")
        o.write(f"tout_ok={'oui' if not echecs else 'non'}\n")
        o.write(f"signature={signature}\n")
