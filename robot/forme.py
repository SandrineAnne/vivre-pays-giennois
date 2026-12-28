#!/usr/bin/env python3
"""La forme des sources : une colonne renommée ou vidée ne doit jamais effacer un renseignement en silence.

Compter les fiches ne suffit pas : 184 médecins hier, 184 aujourd'hui, mais plus un seul téléphone.
Trois questions, posées à chaque source avant de remplacer la version en ligne :

    colonnes()  les colonnes que le robot lit sont-elles toujours là ?   (retenues d'un passage à l'autre dans etat.json)
    vides()     un renseignement rempli la veille est-il encore rempli ?
    groupes()   une catégorie entière a-t-elle disparu ?

Si la réponse est non : FormeChangee. La version de la veille reste en ligne et les gestionnaires sont prévenus dès
le premier passage, sans attendre une deuxième nuit : une source ne reprend pas toute seule son ancienne forme.
"""

VIDE = (None, "", [], {}, False)
PART = 0.5          # refus si la part de fiches remplies tombe sous la moitié de celle de la veille


class FormeChangee(ValueError):
    def __init__(self, quoi):
        super().__init__("Format changé : " + quoi)


def colonnes(dossier, source, lignes, lues, mini=1):
    """lues : les colonnes que le robot lit. Une colonne déjà vue et absente aujourd'hui : refus.
    Une colonne attendue mais jamais vue est seulement signalée dans le bilan (« jamais »).
    mini : nombre de lignes nécessaire pour juger, quand la source omet les colonnes vides.
    dossier None : construction du site, rien n'est retenu."""
    if len(lignes) < max(mini, 1):
        return
    presentes = {c for l in lignes for c in l}
    vues, jamais = [c for c in lues if c in presentes], [c for c in lues if c not in presentes]
    if dossier is None:
        if jamais:
            print(f"· ⚠ {source} : colonnes attendues et absentes : {', '.join(jamais)}")
        return
    import journal
    E = journal.lire(dossier)
    avant = (E.setdefault("formes", {}).get(source) or {}).get("vues") or []
    perdues = [c for c in jamais if c in avant]
    if perdues:
        raise FormeChangee(f"colonne introuvable dans la source « {source} » : {', '.join(perdues)}")
    neuf = {"vues": vues, **({"jamais": jamais} if jamais else {})}
    if E["formes"].get(source) != neuf:
        E["formes"][source] = neuf
        journal.ecrire(dossier, E)


def _rempli(ligne, champ):
    if callable(champ):
        return champ(ligne) not in VIDE
    return len(ligne) > champ and ligne[champ] not in VIDE


def vides(avant, apres, champs, mini=10):
    """champs : {nom lisible: rang dans la ligne, ou fonction}. Un champ rempli dans moins de `mini` lignes n'est pas jugé."""
    if not avant or not apres:
        return
    pb = []
    for nom, champ in champs.items():
        a, b = sum(_rempli(l, champ) for l in avant), sum(_rempli(l, champ) for l in apres)
        if a >= mini and b / len(apres) < PART * a / len(avant):
            pb.append(f"« {nom} » rempli {a} fois sur {len(avant)} la veille, {b} sur {len(apres)} aujourd'hui")
    if pb:
        raise FormeChangee(" ; ".join(pb))


def groupes(avant, apres, rang, mini=10, part=0.4):
    """Une catégorie bien fournie la veille qui disparaît presque : la source a sans doute renommé un libellé."""
    def compte(L):
        n = {}
        for l in L or []:
            n[l[rang]] = n.get(l[rang], 0) + 1
        return n
    a, b = compte(avant), compte(apres)
    pb = [f"« {g} » : {n} la veille, {b.get(g, 0)} aujourd'hui" for g, n in a.items() if g not in VIDE and n >= mini and b.get(g, 0) < part * n]
    if pb:
        raise FormeChangee("catégorie disparue, " + " ; ".join(pb))
