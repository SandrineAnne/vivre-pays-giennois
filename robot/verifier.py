#!/usr/bin/env python3
"""Contrôle avant publication des sites « Vivre dans… ».

Les seuils viennent de data.json → cfg.controle (calculés par construire.py à 70 % de ce qui a été construit).

Usage : python3 verifier.py site/

Vérifie que les fichiers de données sont lisibles et complets, et que la page elle-même
fonctionne encore après une modification faite à la main (crayon de GitHub) : scripts sans
erreur de syntaxe, éléments indispensables présents. Si quelque chose est abîmé
ou anormalement vide, le script sort en erreur : la tâche de nuit remet alors la version
précédente (déjà publiée) et prévient le propriétaire du dépôt. Le site ne publie donc
jamais de données cassées.
"""
import json, os, re, shutil, subprocess, sys, tempfile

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


def verifier_page(nom="index.html"):
    """Filet de sécurité des modifications à la main : la page doit toujours fonctionner.

    Une virgule ou un guillemet de travers dans un texte suffit à bloquer tout le script de la
    page (page blanche). On relit donc chaque script de la page avec Node.js (présent sur les
    machines de GitHub) ; en cas d'erreur, rien n'est publié et le message dit où regarder.
    """
    chemin = os.path.join(dossier, nom)
    try:
        html = open(chemin, encoding="utf-8").read()
    except OSError as err:
        problemes.append(f"{nom} illisible ({err})")
        return
    if "</html>" not in html.lower()[-400:]:
        problemes.append(f"{nom} : la fin de la page manque (fichier coupé ?)")
    for marque, quoi in (('id="qHero"', "la recherche d'adresse de l'accueil"), ('class="onglets"', "le menu")):
        if marque not in html:
            problemes.append(f"{nom} : {quoi} a disparu ({marque} introuvable)")
    node = shutil.which("node")
    scripts = [(m.start(), m.group(2)) for m in re.finditer(r"<script(\s[^>]*)?>(.*?)</script>", html, re.S | re.I)
               if not re.search(r"\bsrc=", m.group(1) or "")]
    for n, (debut, code) in enumerate(scripts, 1):
        attrs = re.match(r"<script(\s[^>]*)?>", html[debut:]).group(1) or ""
        ligne0 = html.count("\n", 0, debut) + 1
        if "json" in attrs:
            try:
                json.loads(code)
            except ValueError as err:
                problemes.append(f"{nom}, ligne {ligne0} : bloc de données (JSON) abîmé ({err})")
            continue
        if node is None or not code.strip():
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run([node, "--check", f.name], capture_output=True, text=True)
        os.unlink(f.name)
        if r.returncode:
            m = re.search(r":(\d+)\n", r.stderr)
            ligne = ligne0 + int(m.group(1)) - 1 if m else ligne0
            extrait = html.splitlines()[ligne - 1].strip()[:90] if ligne <= html.count("\n") + 1 else ""
            cause = next((l for l in r.stderr.splitlines() if "Error" in l), "erreur de syntaxe")
            problemes.append(f"{nom}, ligne {ligne} : le script de la page est cassé ({cause.strip()}). "
                             f"Près de : « {extrait} ». Souvent un guillemet ou une virgule en trop ou en moins "
                             f"dans un texte modifié.")
    if node is None:
        print("(Node.js absent : la syntaxe des scripts de la page n'a pas été vérifiée.)")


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
if os.path.exists(os.path.join(dossier, "vie.json")):     # comparaison « avant / après » et « votre future nuit »
    Vie = lire("vie.json")
    if Vie is not None and not (((Vie.get("nuit") or {}).get("c")) and (Vie.get("arr") or {}).get("tot") and (Vie.get("bmo") or {}).get("bassins")):
        problemes.append("vie.json : comparaison incomplète (relancer construire_vie.py)")
    for f in ("lib/vie.js", "lib/vie.css"):
        if not os.path.exists(os.path.join(dossier, f)):
            problemes.append(f"{f} manque : la comparaison de l'accueil ne s'afficherait pas")
if os.path.exists(os.path.join(dossier, "quotidien.json")):   # vie quotidienne (construire_quotidien.py)
    Quo = lire("quotidien.json")
    ici = {c.get("i") for c in (D or {}).get("communes") or []}
    if Quo is not None:
        C = Quo.get("c") or {}
        if set(C) != ici:
            problemes.append("quotidien.json : ses communes ne sont pas celles du site (relancer construire_quotidien.py)")
        for i, v in C.items():
            if v.get("tf") and not 0 < v["tf"][0] < 120 or v.get("p") and not 0 < v["p"][0] < 3e6 or v.get("met") and len(v["met"]) != 8 or \
               v.get("eau") and v["eau"][0] is not None and not .2 < v["eau"][0] < 12:
                problemes.append(f"quotidien.json : valeur invraisemblable pour {i}")
                break
        for k in ("bruit", "air"):
            if any(not 0 <= x <= 100 for x in ((Quo.get(k) or {}).get("c") or {}).values()):
                problemes.append(f"quotidien.json : « {k} » hors de l'échelle")
        for c in (D or {}).get("communes") or []:
            p = (C.get(c.get("i")) or {}).get("p")
            if p and c.get("p") != p[0]:
                problemes.append(f"population de {c.get('n')} différente entre data.json et quotidien.json")
                break
    deps = [n for n in sorted(os.listdir(os.path.join(dossier, "quotidien")))] if os.path.isdir(os.path.join(dossier, "quotidien")) else []
    France = {}
    for n in deps:
        France.update(lire("quotidien/" + n) or {})
    if len(deps) < 96 or len(France) < 34000 or any(len(v) != 13 for v in France.values()):
        problemes.append("quotidien/ : comparaison nationale incomplète")
if os.path.exists(os.path.join(dossier, "emploi.json")):
    E = lire("emploi.json")
    if E is not None and not E.get("of"):
        problemes.append("emploi.json : aucune offre")

verifier_page()

if problemes:
    print("Contrôle échoué : rien n'a été publié, le site en ligne reste tel qu'il était.")
    for p in problemes:
        print(" -", p)
    print("Que faire : corriger la ligne indiquée, ou annuler la dernière modification "
          "(onglet Code → Commits → la modification → « Revert »).")
    sys.exit(1)
print("Contrôle réussi : la page fonctionne et toutes les données sont lisibles et complètes.")
