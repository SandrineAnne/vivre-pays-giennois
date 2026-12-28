#!/usr/bin/env python3
"""Résumé de la nuit pour les gestionnaires.

Usage : python3 bilan.py site/ "Nom du site" URL_DU_SITE

- écrit le résumé lisible dans le récapitulatif de la tâche GitHub ($GITHUB_STEP_SUMMARY) ;
- écrit /tmp/fiche.md : le texte de la fiche « Données non mises à jour » ;
- renvoie à GitHub (sorties de l'étape) :
    persistant=oui  si une source échoue depuis au moins 2 nuits (tout de suite si elle a changé de forme, ou si le contrôle a échoué)
    tout_ok=oui     si tout a été mis à jour cette nuit
    signature=...   la liste des sources en échec (pour ne relancer un courriel que si elle change)
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import journal

dossier, nom, url = sys.argv[1], sys.argv[2], sys.argv[3]
journal.manquantes(dossier)
E = journal.historiser(dossier)
S = {k: v for k, v in E.get("sources", {}).items() if v.get("vu")}
def chg_txt(c):
    if not c:
        return ""
    pl = lambda n, m: f"{n} {m}{'s' if n > 1 else ''}" if n else ""
    t = [pl(c.get("ajouts", 0), "ajout"), pl(c.get("retraits", 0), "retrait"), pl(c.get("modifs", 0), "modification")]
    return " · ".join(x for x in t if x) or "aucun"


dfr = lambda d: "/".join(reversed(d.split("-"))) if d else "jamais"
echecs = {k: v for k, v in S.items() if not v.get("ok")}
persistants = {k: v for k, v in echecs.items() if v.get("suite", 0) >= 2 or v.get("forme") or k == "controle"}

total = sum((v.get("chg") or {}).get(k, 0) for v in S.values() for k in ("ajouts", "retraits", "modifs"))
lignes = [f"## {nom} — bilan de la nuit du {dfr(E.get('nuit', '')[:10])}", "",
          ("✔ Toutes les données ont été mises à jour." if not echecs else f"⚠ {len(echecs)} source(s) non mise(s) à jour.")
          + (f" {total} changement{'s' if total > 1 else ''} dans les données." if total else " Aucun changement dans les données."), "",
          "| Données | Cette nuit | Changements | Données affichées datées du | Échoue depuis | Pourquoi | Que faire |",
          "|---|---|---|---|---|---|---|"]
for k, v in sorted(S.items(), key=lambda kv: kv[1].get("ok", False)):
    if v.get("ok"):
        av = v.get("avert") or []
        lignes.append(f"| {v['lib']} | ✔ à jour | {chg_txt(v.get('chg'))} | {dfr(v.get('maj'))} | | {('⚠ ' + ' ; '.join(av)).replace('|', '/') if av else ''} | {'Corriger dans Grist : la correction passera dans la journée.' if av else ''} |")
    else:
        n = v.get("suite", 1)
        lignes.append(f"| {v['lib']} | ⚠ non mise à jour | | {dfr(v.get('maj'))} | {n} nuit{'s' if n > 1 else ''} "
                      f"| {v.get('raison', '')} | {v.get('consigne', '')} |")
a_retirer = [c for c in E.get("corrections", []) if c.get("retirer")]
if a_retirer:
    lignes += ["", "**Corrections locales à retirer** (la source officielle est maintenant à jour) : "
               + ", ".join(c["nom"] for c in a_retirer) + ". Supprimer ces lignes de `site/corrections.json`."]
H = E.get("hist", [])[-30:]
if len(H) > 1:
    parfaits = sum(1 for h in H if not h["ko"])
    lignes += ["", f"**Fiabilité sur {len(H)} jours suivis** : {parfaits} jour{'s' if parfaits > 1 else ''} sans aucune source en échec."]
ED = [e for e in E.get("editions", []) if e.get("nouvelle")]
if ED:
    lignes += ["", "**Nouvelles éditions disponibles**, à reprendre à la main : " + " ; ".join(f"{e['lib']} ({e['nouvelle']})" for e in ED) + "."]
JAM = {n: f["jamais"] for n, f in E.get("formes", {}).items() if f.get("jamais")}
if JAM:
    lignes += ["", "**Colonnes attendues et jamais vues dans la source**, à vérifier par la personne qui suit la partie technique : "
               + " ; ".join(f"{n} ({', '.join(c)})" for n, c in sorted(JAM.items())) + "."]
INF = [i["t"] for i in E.get("infos", []) if i.get("j") == E.get("nuit", "")[:10]]
if INF:
    lignes += ["", "**Nouveautés reprises aujourd'hui** : " + " ; ".join(INF) + "."]
texte = "\n".join(lignes) + "\n"

if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(texte)
print(texte)

signature = ",".join(sorted(persistants))
fiche = (f"Le robot de nuit du site **{nom}** n'arrive plus à mettre à jour certaines données. "
         f"Le site ({url}) continue d'afficher la dernière version valide, avec sa date. "
         f"Mode d'emploi : GUIDE-GESTIONNAIRE.md, à la racine du dépôt.\n\n"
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
