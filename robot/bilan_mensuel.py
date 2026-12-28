#!/usr/bin/env python3
"""Bilan du mois pour les gestionnaires et les élus : une page, sans jargon.

    python3 bilan_mensuel.py site "Nom du site" URL    → écrit /tmp/mois.md et le récapitulatif de la tâche

La tâche en fait une fiche GitHub (onglet Issues), aussitôt fermée : les gestionnaires qui suivent le dépôt
la reçoivent par courriel, et tous les bilans restent consultables au même endroit.
"""
import json, os, sys, time

MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
dfr = lambda d: "/".join(reversed(d.split("-"))) if d else "jamais"


def texte(E, nom, url, corrections):
    H, S = E.get("hist", [])[-31:], E.get("sources", {})
    n = len(H)
    parfaits = sum(1 for h in H if not h["ko"])
    chg = sum(h.get("chg", 0) for h in H)
    L = [f"Site : [{nom}]({url})", "", "## L'essentiel", ""]
    if n:
        L += [f"- **{parfaits} jour{'s' if parfaits > 1 else ''} sur {n}** sans aucune source en échec.",
              f"- **{chg} changement{'s' if chg > 1 else ''}** repris dans les données, sans aucune saisie."]
        trous = 0
        for a, b in zip(H, H[1:]):
            trous += max(0, round((time.mktime(time.strptime(b["j"], "%Y-%m-%d")) - time.mktime(time.strptime(a["j"], "%Y-%m-%d"))) / 86400) - 1)
        L.append(f"- **{trous} jour{'s' if trous > 1 else ''} sans passage** du robot (GitHub ne garantit pas les horaires)." if trous else "- Le robot est passé **tous les jours**.")
    else:
        L.append("- Le suivi jour par jour commence ce mois-ci.")
    afaire = []
    for k, s in S.items():
        if s.get("vu") and not s.get("ok"):
            afaire.append(f"**{s.get('lib', k)}** : {s.get('raison', '')} {s.get('consigne', '')}".strip())
        for a in s.get("avert") or []:
            afaire.append(f"**{s.get('lib', k)}** : {a}")
    for n_, f in sorted(E.get("formes", {}).items()):
        if f.get("jamais"):
            afaire.append(f"**{n_}** : colonnes attendues et jamais vues dans la source ({', '.join(f['jamais'])}), à vérifier par la personne qui suit la partie technique.")
    for e in E.get("editions", []):
        if e.get("nouvelle"):
            afaire.append(f"**{e['lib']}** : nouvelle édition ({e['nouvelle']}), à reprendre par la personne qui suit la partie technique.")
    for c in E.get("corrections", []):
        if c.get("retirer"):
            afaire.append(f"**{c['nom']}** : la source officielle est à jour, retirer la ligne de `site/corrections.json`.")
    L += ["", "## À faire", ""] + ([f"- [ ] {x}" for x in afaire] or ["Rien. Tout fonctionne."])
    inf = [i for i in E.get("infos", []) if i.get("j", "") >= time.strftime("%Y-%m-%d", time.localtime(time.time() - 31 * 86400))]
    if inf:
        L += ["", "## Nouveautés reprises toutes seules", ""] + [f"- {dfr(i['j'])} : {i['t']}" for i in inf]
    L += ["", "## Source par source", "", "| Données | Jours en échec | Version affichée |", "|---|---|---|"]
    for k, s in sorted(S.items(), key=lambda kv: -sum(kv[0] in h["ko"] for h in H)):
        if k != "controle" and (s.get("maj") or s.get("vu")):
            L.append(f"| {s.get('lib', k)} | {sum(k in h['ko'] for h in H) or 'aucun'} | {dfr(s.get('maj'))} |")
    L += ["", "| Données annuelles | Édition affichée | Nouvelle édition |", "|---|---|---|"]
    L += [f"| {e['lib']} | {dfr(e['utilise']) if '-' in e['utilise'] else e['utilise']} | {e.get('nouvelle') or 'non'} |" for e in E.get("editions", [])]
    L += ["", "_Bilan écrit par le robot. Aucune donnée sur les visiteurs : le site n'en collecte pas._", ""]
    return "\n".join(L)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    E = json.load(open(os.path.join(sys.argv[1], "etat.json"), encoding="utf-8"))
    t = texte(E, sys.argv[2], sys.argv[3], [])
    open("/tmp/mois.md", "w", encoding="utf-8").write(t)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(t)
    if os.environ.get("GITHUB_OUTPUT"):
        g = time.gmtime()
        open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8").write(f"mois={MOIS[g.tm_mon - 1]} {g.tm_year}\n")
    print(t)
