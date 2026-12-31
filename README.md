# Vivre dans le Pays Giennois — prototype

<p align="center">
<a href="https://sandrineanne.github.io/vivre-pays-giennois/"><img src="https://sandrineanne.github.io/images/boutons/ouvrir.png" width="200" alt="Ouvrir le site, sans compte"></a>
<a href="https://sandrineanne.github.io/ecrire/?outil=vivre"><img src="https://sandrineanne.github.io/images/boutons/aide.png" width="200" alt="Poser une question sur une carte postale"></a>
</p>

<p align="center"><b>Première visite ici ?</b> Rien à comprendre, rien à casser, pas de compte à créer. <a href="https://sandrineanne.github.io/premiere-visite/">GitHub, en deux minutes</a></p>

Prototype de démonstration d'un portail d'accueil des nouveaux salariés du Pays Giennois (50 communes du Loiret), proposé au MEPAG et aux intercommunalités du bassin. **Ce n'est pas un service officiel.**

**[Voir le site](https://sandrineanne.github.io/vivre-pays-giennois/)** · [un exemple, de Palaiseau à Gien](https://sandrineanne.github.io/vivre-pays-giennois/#accueil?o=91477&p=45155&ici=45155&f=famille) · [la future nuit](https://sandrineanne.github.io/vivre-pays-giennois/#nuit)

Le candidat répond à trois questions : où il vit, où serait le poste, avec qui il viendrait. Le site lui montre **ce qui change**, sources à l'appui. Son pouvoir d'achat d'abord : loyer, prix de l'eau, taxe foncière. Puis **une journée sur place** (le calme et l'air, la cantine, la lumière, les fermes et les marchés d'à côté) et **ses passions** (les clubs, lieux et balades les plus proches). Et aussi : lumière la nuit, personnes qui ont fait le même chemin, emploi du conjoint, garde des tout-petits, et ce qu'il faut savoir avant de dire oui (voiture, gare, hôpital, médecin). Il peut ajouter la commune d'un autre poste, et envoyer la comparaison à son conjoint.

![De Palaiseau à Gien : le loyer et la facture d'eau d'abord, puis une journée sur place](docs/comparaison.webp)

![Une journée à Gien : 7 h, midi, 17 h, 19 h](docs/journee.webp)

![Trois passions choisies, trois réponses autour de Gien](docs/passions.webp)

![Votre future nuit : le paysage d'ici, sous le ciel mesuré par satellite](docs/future-nuit.webp)

S'il a déjà une adresse en tête, il la tape : écoles et collège de secteur, santé, commerces, transports, temps de trajet, balades, sorties, entreprises qui recrutent et prix du logement s'affichent, chacun avec sa source.

> **Gestionnaires** : le mode d'emploi complet (suivi de chaque jour, ce qu'il faut tenir à jour, limites, coûts) est dans [GUIDE-GESTIONNAIRE.md](GUIDE-GESTIONNAIRE.md). Pendant la phase de démonstration, l'onglet « Coulisses » du site le montre aussi, pour mesurer ce que permet l'outil et ce qu'il reste à faire au porteur ; il sera retiré à la mise en service (le site public ne garde alors que les mentions légales et les sources).

## Comment ça marche

- `site/` : le site, uniquement des fichiers fixes (aucun serveur, aucune base de données, aucun service tiers).
- `robot/` : trois scripts Python (bibliothèque standard seulement) qui relisent chaque jour les sources ouvertes.
- `.github/workflows/mise-a-jour.yml` : une fois par jour (heure non garantie par GitHub, le plus souvent le matin), relit les sources, contrôle, publie, puis vérifie que la page en ligne est la bonne. La tâche est programmée quatre fois : la première qui passe travaille, les suivantes réessaient seulement les sources en panne. La version de la veille est gardée si une source ne répond pas.
- `.github/workflows/contenus.yml` : plusieurs fois par jour, publie les textes tenus dans Grist et vérifie que le robot est bien passé depuis moins de 36 heures.
- `.github/workflows/mensuel.yml` : une fois par mois, reprend les données annuelles, cherche les nouvelles éditions et envoie le bilan aux gestionnaires.

## Modifier les textes sans code

Textes du site, phrases des communes, dates des rencontres, contacts et histoires insolites se modifient dans [le document Grist des contenus](https://vivre.getgrist.com/pCE2Dh4RTjzi/Vivre-dans-le-Pays-Giennois-contenus-du-site), comme dans un tableur. La colonne « Contrôle » dit tout de suite si la saisie sera publiée ; le site est mis à jour dans la journée (onglet Actions → « Contenus (Grist) et publication » → Run workflow pour publier tout de suite). Une saisie refusée ne casse jamais le site. Détail dans [GUIDE-GESTIONNAIRE.md](GUIDE-GESTIONNAIRE.md) et dans le [pas à pas illustré](https://github.com/SandrineAnne/vivre-dans-un-territoire/blob/main/PAS-A-PAS-GRIST.md).

## Être prévenu quand des données ne sont plus mises à jour

Chaque jour, le robot écrit un bilan source par source (mise à jour ou non, pourquoi, que faire), visible dans l'onglet **Actions** du dépôt (récapitulatif de chaque jour). Si une même source échoue **deux jours de suite**, il ouvre une fiche « Données non mises à jour » dans l'onglet **Issues**, la tient à jour, puis la ferme seule quand tout est revenu.

**Chaque mois**, un bilan d'une page arrive de la même façon : jours sans panne, changements repris, ce qu'il reste à faire. Si le robot se tait 36 heures, une fiche le signale aussi. La fiabilité des 30 derniers jours est affichée dans la rubrique « Coulisses » du site.

Pour recevoir ces fiches par courriel : avoir un compte GitHub (gratuit), puis bouton **Watch** en haut de la page du dépôt → « Custom » → cocher « Issues ». Chaque gestionnaire le fait pour lui-même.

## Corriger une information en attendant la source officielle

Les lieux viennent des sources publiques (Assurance maladie, FINESS, OpenStreetMap…), qui ont parfois des mois de retard sur le terrain. Chaque lieu de la carte a un bouton « Signaler une erreur » qui prépare un e-mail au référent.

Le référent note le changement dans `site/corrections.json` (bouton ✏️ sur GitHub) : action `deplacer` (nouvelle adresse et position) ou `fermer`. Le site applique la correction aussitôt, avec la mention « corrigé par… le… ». Chaque jour, le robot vérifie si la source a rattrapé son retard ; le bilan du jour (onglet **Actions**) indique alors « correction à retirer ». Pensez aussi à prévenir le producteur (une fiche OpenStreetMap se corrige en deux minutes ; pour la santé, le professionnel déclare son changement à l'Assurance maladie et à l'ARS).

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

Le code est libre et réutilisable : [EUPL 1.2](LICENSE), comme le [kit pour un autre territoire](https://github.com/SandrineAnne/vivre-dans-un-territoire). Les données, photos, fonds de carte, bibliothèques et polices gardent leur propre licence.

Données publiques sous Licence Ouverte Etalab 2.0 (Base adresse nationale, IGN, Éducation nationale, Assurance maladie, FINESS, Hub'eau, Insee, Cerema, Caf, Météo-France, DGFiP, SISPEA (OFB), Lig'Air, « ma cantine », Agence Bio, DDT du Loiret, Rémi, SNCF, service-public.fr, Arcep, Géorisques, DVF, carte des loyers, ADEME, France Travail, DATAtourisme, transport.data.gouv.fr, Géo'DAE) ; OpenStreetMap © contributeurs OpenStreetMap, ODbL ; fond Plan IGN © IGN. Bibliothèque Leaflet (BSD-2) ; polices Montserrat et Open Sans (SIL Open Font License 1.1).
