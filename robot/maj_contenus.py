#!/usr/bin/env python3
"""Contenus tenus dans Grist : textes, phrases des communes, rencontres, contacts, histoires insolites.

Les agents modifient un document Grist (sans jamais voir de code). Ce script, lancé plusieurs fois par jour
et chaque nuit par GitHub, le relit, contrôle chaque valeur, puis réécrit :
  - le texte des blocs marqués data-c="…" dans site/index.html (plein texte, échappé) ;
  - le bloc <script type="application/json" id="contenus"> (lu par la page : communes, insolite,
    mots qui tournent, anglais, rencontres, contacts, destinataire des messages).
Une valeur refusée (balise, lien piégé, trop longue) est écartée et signalée dans le bilan ;
le texte déjà en ligne reste. Si Grist ne répond pas, rien ne change et le bilan le dit.

Réglage : contenus-grist.json à la racine du dépôt (serveur et identifiant du document).
Le document est lu en accès public (lecture seule) ; si on préfère un document privé, mettre
la clé d'un compte en lecture seule dans le secret GitHub GRIST_KEY.

Ménager Grist : l'offre gratuite de Grist en ligne accorde 3 000 appels par mois à tout le compte. Avec
--si-change (tâche des contenus, plusieurs fois par jour), un seul appel demande la date de dernière
modification du document ; les tables ne sont lues que si elle a changé. La mise à jour du jour, elle, lit toujours tout.

Usage : python3 robot/maj_contenus.py site/  [--si-change] [--essai fichier_de_reponses.json]
"""
import html, json, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import journal

DANGER = re.compile(r"<[a-zA-Z/!?]|javascript:|vbscript:|data:[a-z0-9.+-]*[/;,]|file:/|\{\{|\$\{", re.I)
MAIL = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[a-z]{2,}$", re.I)
TEL = re.compile(r"^[\d+ .()-]{6,25}$")
TABLES = ("Textes", "Communes", "Rencontres", "Contacts", "Insolite")
LONGUEUR = 900

dossier = sys.argv[1] if len(sys.argv) > 1 else "site"
racine = os.path.dirname(os.path.abspath(dossier.rstrip("/")))
essai = sys.argv[sys.argv.index("--essai") + 1] if "--essai" in sys.argv else None
avert = []


def lire_conf():
    try:
        c = json.load(open(os.path.join(racine, "contenus-grist.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return c if (c.get("doc") or "").strip() else None


def acces(conf):
    """Adresse du document et en-têtes (clé facultative).
    « doc » accepte l'identifiant ou l'adresse copiée du navigateur ; elle donne alors aussi le serveur. Un document
    d'équipe ne se lit qu'à l'adresse de son équipe (https://equipe.getgrist.com), jamais sur docs.getgrist.com."""
    serveur, doc = (conf.get("serveur") or "https://docs.getgrist.com").rstrip("/"), conf["doc"].strip()
    if "://" in doc:
        u = urllib.parse.urlsplit(doc)
        bouts = [x for x in u.path.split("/") if x]
        while len(bouts) > 1 and bouts[0] in ("o", "doc"):      # /o/equipe/ID ou /doc/ID
            bouts = bouts[2:] if bouts[0] == "o" and len(bouts) > 2 else bouts[1:]
        serveur, doc = f"{u.scheme}://{u.netloc}", bouts[0] if bouts else ""
    if not serveur.startswith("https://"):
        raise RuntimeError("Grist : le serveur doit commencer par https://")
    h = {"User-Agent": "robot-vivre-dans", "Accept": "application/json"}
    cle = journal.secret("GRIST_KEY")
    if cle:
        h["Authorization"] = "Bearer " + cle
    return f"{serveur}/api/docs/{urllib.parse.quote(doc, safe='')}", h


def date_grist(conf):
    """Dernière modification du document (un appel). Vide si l'instance ne la donne pas : on lira tout.
    On ne garde que la date : cette réponse contient aussi le nom du propriétaire du document."""
    try:
        base, h = acces(conf)
        with urllib.request.urlopen(urllib.request.Request(base, headers=h), timeout=60) as r:
            d = json.load(r).get("updatedAt")
        return base.rsplit("/", 1)[1][:12] + " " + d if isinstance(d, str) and re.match(r"^\d{4}-\d\d-\d\dT[\d:.]+Z$", d) else ""
    except Exception:  # noqa: BLE001 — la lecture complète dira ce qui ne va pas
        return ""


def lire_grist(conf):
    if essai:
        return json.load(open(essai, encoding="utf-8"))
    base, h = acces(conf)
    T = {}
    for t in TABLES:
        url = f"{base}/tables/{t}/records"
        for n in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
                    T[t] = [x.get("fields", {}) for x in json.load(r).get("records", [])]
                break
            except urllib.error.HTTPError as e:
                if e.code == 404 and t != "Textes":
                    T[t] = []  # table facultative absente
                    break
                if e.code in (401, 403, 404, 429) or n == 2:   # 429 : insister userait encore le quota
                    raise RuntimeError(f"Grist : HTTP {e.code} sur la table {t}")
                time.sleep(5 * (n + 1))
            except (urllib.error.URLError, TimeoutError) as e:
                if n == 2:
                    raise RuntimeError(f"Grist injoignable (timeout ou connexion) : {e}")
                time.sleep(5 * (n + 1))
    return T


def texte(v, ou, maxi=LONGUEUR, vide_ok=False):
    """Texte simple, sans balise ni lien piégé ; None si refusé."""
    if v is None:
        v = ""
    if not isinstance(v, str):
        v = str(v)
    v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029]", " ", v)
    v = re.sub(r"[ \t\r\n]+", " ", v).strip(" \t\r\n")   # garde les espaces insécables de la typographie
    if not v:
        return "" if vide_ok else None
    if DANGER.search(v):
        avert.append(f"{ou} : texte refusé (balise ou code)")
        return None
    if len(v) > maxi:
        avert.append(f"{ou} : texte refusé (plus de {maxi} caractères)")
        return None
    return v


def date_iso(v):
    if isinstance(v, (int, float)):
        return time.strftime("%Y-%m-%d", time.gmtime(v))
    if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v):
        return v[:10]
    return None


def nombre(v):
    try:
        f = float(v)
        return f if abs(f) <= 180 else None
    except (TypeError, ValueError):
        return None


def construire(T, page, communes_connues, illustrations):
    out = {"maj": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), "en": {}}
    en = out["en"]
    cles_page = set(re.findall(r'data-c="([a-z0-9_.]+)"', page))
    textes, sans_anglais = {}, 0
    for r in T.get("Textes", []):
        cle = (r.get("Cle") or "").strip()
        ou = (r.get("Emplacement") or cle or "?").split("(")[0].strip()
        if not cle:
            continue
        if cle not in cles_page and cle != "accueil.mots":
            avert.append(f"« {ou} » : emplacement inconnu de la page, ignoré")
            continue
        fr = texte(r.get("Texte"), ou, vide_ok=cle.endswith("_badge"))
        if fr is None:
            continue
        textes[cle] = fr
        a = texte(r.get("Anglais"), ou + " (anglais)", vide_ok=True)
        if fr and a:
            en[fr] = a
        elif fr and cle != "accueil.mots":
            sans_anglais += 1
    if "accueil.mots" in textes:
        mots = [m.strip() for m in textes.pop("accueil.mots").split("|") if m.strip()]
        if mots:
            out["mots"] = mots[:8]
    com = {}
    for r in T.get("Communes", []):
        n = (r.get("Commune") or "").strip()
        if not n:
            continue
        if communes_connues and n not in communes_connues:
            avert.append(f"Commune « {n[:40]} » inconnue, ignorée")
            continue
        p = texte(r.get("Phrase"), f"Phrase de {n}", maxi=400)
        if p:
            com[n] = p
            a = texte(r.get("Anglais"), f"Phrase de {n} (anglais)", maxi=400, vide_ok=True)
            if a:
                en[p] = a
            else:
                sans_anglais += 1
    out["communes"] = com
    ren = []
    for r in T.get("Rencontres", []):
        d = date_iso(r.get("Date"))
        if not d:
            continue
        x = {"date": d}
        for k, col, m in (("heure", "Heure", 40), ("commune", "Commune", 80), ("lieu", "Lieu", 140), ("texte", "Precisions", 300)):
            v = texte(r.get(col), f"Rencontre du {d}", maxi=m, vide_ok=True)
            if v:
                x[k] = v
        lien = journal.lien(r.get("Inscription"))
        if (r.get("Inscription") or "").strip() and not lien:
            avert.append(f"Rencontre du {d} : lien d'inscription refusé (doit commencer par https://)")
        if lien:
            x["lien"] = lien
        ren.append(x)
    hier = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400))
    out["rencontres"] = sorted((x for x in ren if x["date"] >= hier), key=lambda x: x["date"])
    con, dest = [], None
    for r in sorted(T.get("Contacts", []), key=lambda r: (r.get("Ordre") or 0)):
        m = (r.get("Courriel") or "").strip()
        if r.get("Recoit_les_messages") and not dest and MAIL.match(m):
            dest = m  # même masqué, un contact peut recevoir les messages du site
        if r.get("Afficher") is False:
            continue
        f = texte(r.get("Fonction"), "Contact", maxi=120)
        if not f:
            continue
        x = {"fonction": f}
        s = texte(r.get("Structure"), f"Contact {f}", maxi=160, vide_ok=True)
        if s:
            x["structure"] = s
        tel = (r.get("Telephone") or "").strip()
        if tel:
            if TEL.match(tel):
                x["tel"] = tel
            else:
                avert.append(f"Contact « {f} » : téléphone refusé")
        m = (r.get("Courriel") or "").strip()
        if m:
            if MAIL.match(m):
                x["courriel"] = m
            else:
                avert.append(f"Contact « {f} » : courriel refusé")
        lien = journal.lien(r.get("Site_web"))
        if lien:
            x["lien"] = lien
        con.append(x)
    out["contacts"] = con
    if dest:
        out["destinataire"] = dest
    ins, sans_source = [], 0
    for r in sorted(T.get("Insolite", []), key=lambda r: (r.get("Ordre") or 0)):
        if r.get("Afficher") is False:
            continue
        t = texte(r.get("Titre"), "Insolite", maxi=120)
        la, lo = nombre(r.get("Latitude")), nombre(r.get("Longitude"))
        if not t:
            continue
        if la is None or lo is None or (not la and not lo):
            avert.append(f"Insolite « {t[:40]} » : position manquante, histoire non affichée")
            continue
        x = {"titre": t, "lat": la, "lon": lo,
             "ill": r.get("Illustration") if r.get("Illustration") in illustrations else (illustrations[0] if illustrations else "")}
        src = (r.get("Source") or "").strip()
        if journal.lien(src):
            x["src"] = journal.lien(src)
        elif src:
            v = texte(src, f"Insolite « {t[:40]} » (source)", maxi=200, vide_ok=True)
            if v:
                x["srct"] = v
        else:
            sans_source += 1
        for k, col, m in (("lieu", "Lieu", 80), ("q", "Question", 240), ("rep", "Reponse", 200), ("txt", "Texte", 700)):
            v = texte(r.get(col), f"Insolite « {t[:40]} »", maxi=m, vide_ok=True)
            x[k] = v or ""
        for k, col in (("titre", "Titre_anglais"), ("lieu", "Lieu_anglais"), ("q", "Question_anglais"), ("rep", "Reponse_anglais"), ("txt", "Texte_anglais")):
            a = texte(r.get(col), f"Insolite « {t[:40]} » (anglais)", maxi=700, vide_ok=True)
            if a and x.get(k):
                en[x[k]] = a
        ins.append(x)
    if ins:
        out["insolite"] = ins
    if sans_source:
        avert.append(f"{sans_source} histoire(s) insolite(s) sans source précise (colonne Source : lien ou référence)")
    if sans_anglais:
        avert.append(f"{sans_anglais} texte(s) sans traduction anglaise (affichés en français sur la version anglaise)")
    return out, textes


def appliquer(page, out, textes):
    n = 0
    for cle, fr in textes.items():
        m = re.search(r'(<(\w+)[^>]*\sdata-c="' + re.escape(cle) + r'"[^>]*>)([^<]*)(</\2>)', page)
        if not m:
            continue
        nouveau = html.escape(fr, quote=False)
        if html.unescape(m.group(3)).strip(" \t\r\n") != fr:
            page = page[:m.start(3)] + nouveau + page[m.end(3):]
            n += 1
    bloc = json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    m = re.search(r'(<script type="application/json" id="contenus">)(.*?)(</script>)', page, re.S)
    if not m:
        raise RuntimeError("bloc « contenus » absent de la page")
    page = page[:m.start(2)] + bloc + page[m.end(2):]
    return page, n


def main():
    conf = lire_conf()
    if not conf:
        print("Contenus : aucun document Grist branché (contenus-grist.json), rien à faire.")
        return
    chemin = os.path.join(dossier, "index.html")
    page = open(chemin, encoding="utf-8").read()
    try:
        D = json.load(open(os.path.join(dossier, "data.json"), encoding="utf-8"))
        connues = {c.get("n") for c in D.get("communes", []) if c.get("n")}
    except (OSError, ValueError):
        connues = set()
    version = "" if essai else date_grist(conf)
    if "--si-change" in sys.argv and version and version == journal.lire(dossier).get("grist_vu"):
        print("Contenus : le document Grist n'a pas bougé depuis la dernière lecture.")
        return
    illus = re.findall(r"^ (\w+):`<svg", page[page.find("const ILL={"):page.find("const INS=[")], re.M)
    try:
        T = lire_grist(conf)
    except Exception as e:  # noqa: BLE001 — tout échec est noté dans le bilan
        journal.noter(dossier, "contenus", False, f"{e}")
        print(f"Contenus non mis à jour : {journal.propre(e)}", file=sys.stderr)
        sys.exit(1)
    if not T.get("Textes"):
        journal.noter(dossier, "contenus", False, "Grist : table Textes vide (aucune donnée)")
        sys.exit(1)
    if version:
        E = journal.lire(dossier)
        E["grist_vu"] = version
        journal.ecrire(dossier, E)
    out, textes = construire(T, page, connues, illus)
    avant = re.search(r'<script type="application/json" id="contenus">(.*?)</script>', page, re.S)
    try:
        ancien = json.loads(avant.group(1)) if avant else {}
    except ValueError:
        ancien = {}
    nouvelle, n = appliquer(page, out, textes)
    comparer = lambda o: {k: v for k, v in o.items() if k != "maj"}
    if comparer(ancien) == comparer(out) and n == 0:
        print("Contenus : rien n'a changé dans Grist.")
        journal.noter(dossier, "contenus", True, chg={"ajouts": 0, "retraits": 0, "modifs": 0}, avert=avert)
        return
    plat = lambda o: [[k, json.dumps(v, ensure_ascii=False, sort_keys=True)] for k, v in sorted(comparer(o).items())]
    chg = journal.compter(plat(ancien), plat(out), cle=lambda r: r[0])
    chg["modifs"] += n
    open(chemin + ".tmp", "w", encoding="utf-8").write(nouvelle)
    os.replace(chemin + ".tmp", chemin)
    journal.noter(dossier, "contenus", True, chg=chg, avert=avert)
    print(f"Contenus mis à jour : {n} bloc(s) de texte réécrit(s).")
    for a in avert:
        print(" ⚠", a)
    if os.environ.get("GITHUB_STEP_SUMMARY") and avert:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### Contenus (Grist) : à corriger\n\n" + "\n".join(f"- {a}" for a in avert) + "\n")


if __name__ == "__main__":
    main()
