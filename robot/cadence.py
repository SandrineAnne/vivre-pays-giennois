#!/usr/bin/env python3
"""Décide si le robot doit travailler, et surveille le robot lui-même.

GitHub ne garantit ni l'heure ni même le passage d'une tâche planifiée : elle part souvent avec plusieurs
heures de retard, parfois pas du tout. Le robot est donc programmé plusieurs fois par jour, et ce script
évite le travail inutile :

    python3 cadence.py site jour      # faut-il mettre à jour ? non si tout est déjà à jour aujourd'hui
    python3 cadence.py site mois      # même question pour les sources annuelles, une fois par mois
    python3 cadence.py site garde     # le robot est-il passé depuis moins de 36 heures ?
    python3 cadence.py site enligne URL   # la page publiée est-elle bien celle que l'on vient d'enregistrer ?

Résultat dans $GITHUB_OUTPUT : faire=oui|non (jour, mois) ou alerte=oui|non (garde).
"""
import datetime, json, os, sys, time, urllib.request

PASSAGES = 4       # au plus 4 mises à jour par jour, même si une source reste en panne
SILENCE = 36       # heures sans passage avant d'alerter
MENSUELLES = ("vie",)   # reprise une fois par mois : le robot du jour n'y peut rien


def decider_jour(E, maintenant):
    if (E.get("nuit") or "")[:10] != maintenant.strftime("%Y-%m-%d"):
        return True, "pas encore de mise à jour aujourd'hui"
    ko = [s.get("lib", k) for k, s in E.get("sources", {}).items() if s.get("vu") and not s.get("ok") and k not in MENSUELLES]
    if ko and E.get("passages", 1) < PASSAGES:
        return True, "nouvel essai pour : " + ", ".join(ko)
    return False, "tout est déjà à jour aujourd'hui" if not ko else "nombre d'essais du jour atteint"


def decider_mois(E, maintenant):
    if E.get("mensuel") != maintenant.strftime("%Y-%m"):
        return True, "contrôle du mois à faire"
    ko = [s.get("lib", k) for k, s in E.get("sources", {}).items() if k in MENSUELLES and s.get("ok") is False]
    if ko:                     # la tâche est programmée quatre jours de suite : autant s'en servir
        return True, "nouvel essai pour : " + ", ".join(ko)
    return False, "contrôle du mois déjà fait"


def silence(E, maintenant):
    try:
        vu = datetime.datetime.strptime(E["nuit"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=datetime.timezone.utc)
    except (KeyError, ValueError):
        return None
    return (maintenant - vu).total_seconds() / 3600


def sortie(cle, v):
    print(f"{cle}={v}")
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"{cle}={v}\n")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    site, quoi = sys.argv[1], sys.argv[2]
    try:
        E = json.load(open(os.path.join(site, "etat.json"), encoding="utf-8"))
    except (OSError, ValueError):
        E = {}
    now = datetime.datetime.now(datetime.timezone.utc)
    if quoi in ("jour", "mois"):
        manuel = os.environ.get("GITHUB_EVENT_NAME", "schedule") != "schedule"   # bouton, modification du site
        oui, pourquoi = (True, "lancé à la main ou après une modification") if manuel else (decider_jour if quoi == "jour" else decider_mois)(E, now)
        print(pourquoi)
        sortie("faire", "oui" if oui else "non")
    elif quoi == "garde":
        h = silence(E, now)
        if h is not None and h > SILENCE:
            open("/tmp/garde.md", "w", encoding="utf-8").write(
                f"Les données n'ont pas été mises à jour depuis **{int(h)} heures**. Le site reste en ligne avec sa dernière version valide.\n\n"
                "**Que faire** : onglet **Actions** → « Mise à jour des données et publication » → **Run workflow**. "
                "Si GitHub affiche que la tâche est désactivée, cliquer sur **Enable workflow**.\n\n"
                "Cette fiche se ferme toute seule au prochain passage réussi.\n")
            sortie("alerte", "oui")
        else:
            print("dernier passage il y a", "?" if h is None else f"{h:.0f} h")
            sortie("alerte", "non")
    elif quoi == "enligne":
        url = sys.argv[3].rstrip("/") + "/"
        for essai in range(12):
            try:
                r = urllib.request.Request(f"{url}etat.json?v={time.time():.0f}", headers={"Cache-Control": "no-cache", "User-Agent": "robot-vivre-dans"})
                L = json.loads(urllib.request.urlopen(r, timeout=30).read())
                p = urllib.request.urlopen(urllib.request.Request(f"{url}?v={time.time():.0f}", headers={"User-Agent": "robot-vivre-dans"}), timeout=30).read().decode("utf-8", "replace")
                if (L.get("nuit") or "") >= (E.get("nuit") or "") and 'id="qHero"' in p and p.rstrip().endswith("</html>"):
                    print("La version en ligne est la bonne, et la page est complète.")
                    return
                print("version en ligne encore ancienne", L.get("nuit"), "<", E.get("nuit"))
            except (OSError, ValueError) as e:
                print("essai", essai + 1, ":", e)
            time.sleep(20)
        sys.exit("La page en ligne n'est pas celle qui vient d'être enregistrée : voir l'onglet Actions, tâche « publier ».")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
