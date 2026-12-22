# Vivre dans le Pays Giennois — prototype

Prototype de démonstration d'un portail d'accueil des nouveaux salariés du Pays Giennois (50 communes du Loiret), proposé au MEPAG et aux intercommunalités du bassin. **Ce n'est pas un service officiel.**

Le visiteur tape sa future adresse : écoles et collège de secteur, santé, commerces, transports, temps de trajet, balades, sorties, entreprises qui recrutent et prix du logement s'affichent, chacun avec sa source.

> **Gestionnaires** : le mode d'emploi complet (suivi de chaque nuit, ce qu'il faut tenir à jour, limites, coûts) est dans [GUIDE-GESTIONNAIRE.md](GUIDE-GESTIONNAIRE.md). Pendant la phase de démonstration, l'onglet « Coulisses » du site le montre aussi, pour mesurer ce que permet l'outil et ce qu'il reste à faire au porteur ; il sera retiré à la mise en service (le site public ne garde alors que les mentions légales et les sources).

## Comment ça marche

- `site/` : le site, uniquement des fichiers fixes (aucun serveur, aucune base de données, aucun service tiers).
- `robot/` : trois scripts Python (bibliothèque standard seulement) qui relisent chaque nuit les sources ouvertes.
- `.github/workflows/mise-a-jour.yml` : chaque nuit, GitHub lance les scripts, enregistre les données du jour et publie le site sur GitHub Pages. Si une source ne répond pas, la version de la veille est gardée et le bilan de la nuit (`site/etat.json`) l'indique dans le récapitulatif de la nuit (onglet **Actions**).

## Modifier les textes sans code

Textes du site, phrases des communes, dates des rencontres, contacts et histoires insolites se modifient dans [le document Grist des contenus](https://docs.getgrist.com/o1oXaWghdywr/Vivre-dans-le-Pays-Giennois-contenus-du-site), comme dans un tableur. La colonne « Contrôle » dit tout de suite si la saisie sera publiée ; le site est mis à jour dans la journée (onglet Actions → « Contenus (Grist) et publication » → Run workflow pour publier tout de suite). Une saisie refusée ne casse jamais le site. Détail dans [GUIDE-GESTIONNAIRE.md](GUIDE-GESTIONNAIRE.md) et dans le [pas à pas illustré](https://github.com/SandrineAnne/vivre-dans-un-territoire/blob/main/PAS-A-PAS-GRIST.md).

## Être prévenu quand des données ne sont plus mises à jour

Chaque nuit, le robot écrit un bilan source par source (mise à jour ou non, pourquoi, que faire), visible dans l'onglet **Actions** du dépôt (récapitulatif de chaque nuit). Si une même source échoue **deux nuits de suite**, il ouvre une fiche « Données non mises à jour » dans l'onglet **Issues**, la tient à jour, puis la ferme seule quand tout est revenu.

Pour recevoir ces fiches par courriel : avoir un compte GitHub (gratuit), puis bouton **Watch** en haut de la page du dépôt → « Custom » → cocher « Issues ». Chaque gestionnaire le fait pour lui-même.

## Corriger une information en attendant la source officielle

Les lieux viennent des sources publiques (Assurance maladie, FINESS, OpenStreetMap…), qui ont parfois des mois de retard sur le terrain. Chaque lieu de la carte a un bouton « Signaler une erreur » qui prépare un e-mail au référent.

Le référent note le changement dans `site/corrections.json` (bouton ✏️ sur GitHub) : action `deplacer` (nouvelle adresse et position) ou `fermer`. Le site applique la correction aussitôt, avec la mention « corrigé par… le… ». Chaque nuit, le robot vérifie si la source a rattrapé son retard ; le bilan de la nuit (onglet **Actions**) indique alors « correction à retirer ». Pensez aussi à prévenir le producteur (une fiche OpenStreetMap se corrige en deux minutes ; pour la santé, le professionnel déclare son changement à l'Assurance maladie et à l'ARS).

## Reprendre le site en autonomie

1. Créer un compte « organisation » GitHub gratuit au nom du porteur, avec deux administrateurs.
2. **Settings → Transfer ownership** sur ce dépôt, vers ce compte : site, robot et historique suivent.
3. Dans le nouveau dépôt : **Settings → Pages** → Source « GitHub Actions » ; **Settings → Secrets and variables → Actions** → ajouter les clés (tableau ci-dessous).
4. Facultatif : adresse à soi (**Settings → Pages → Custom domain**), après avoir ajouté l'enregistrement demandé chez le gestionnaire du nom de domaine.
5. Remplacer l'adresse du référent (`REFERENT_MAIL` dans `site/index.html`) par la boîte e-mail du référent accueil.

Le détail de tous les coûts est dans [GUIDE-GESTIONNAIRE.md](GUIDE-GESTIONNAIRE.md).

## Réglages (une seule fois)

Dans **Settings → Secrets and variables → Actions** :

| Nom | Type | Contenu |
|---|---|---|
| `DATATOURISME_KEY` | Secret | Clé API DATAtourisme |
| `FT_CLIENT_ID` | Secret | Identifiant client de l'application France Travail |
| `FT_CLIENT_SECRET` | Secret | Clé secrète de l'application France Travail |
| `FT_OFFRES` | Variable | `oui` seulement quand France Travail aura accordé l'accès à l'API Offres d'emploi |

Les clés ne doivent jamais être écrites dans un fichier du dépôt.

## Mettre à jour à la main

Onglet **Actions** → « Mise à jour des données et publication » → **Run workflow**.

## Ce que le MEPAG tiendrait à jour

Textes d'accueil, référents, ambassadeurs, dates des rencontres, témoignages, liste des adhérents (`robot/adherents.txt`, un nom d'entreprise par ligne). Le détail est dans [GUIDE-GESTIONNAIRE.md](GUIDE-GESTIONNAIRE.md).

## Sources et licences

Données publiques sous Licence Ouverte Etalab 2.0 (Base adresse nationale, IGN, Éducation nationale, Assurance maladie, FINESS, Hub'eau, Rémi, SNCF, service-public.fr, Arcep, Géorisques, DVF, carte des loyers, ADEME, France Travail, DATAtourisme, transport.data.gouv.fr, Géo'DAE) ; OpenStreetMap © contributeurs OpenStreetMap, ODbL ; fond Plan IGN © IGN. Bibliothèque Leaflet (BSD-2) ; polices Montserrat et Open Sans (SIL Open Font License 1.1).
