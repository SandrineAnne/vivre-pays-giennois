# Vivre dans le Pays Giennois — prototype

Prototype de démonstration d'un portail d'accueil des nouveaux salariés du Pays Giennois (50 communes du Loiret), réalisé par les services du Département du Loiret pour être présenté au MEPAG et aux collectivités du bassin. **Ce n'est pas un service officiel.**

Le visiteur tape sa future adresse : écoles et collège de secteur, santé, commerces, transports, temps de trajet, balades, sorties, entreprises qui recrutent et prix du logement s'affichent, chacun avec sa source.

## Comment ça marche

- `site/` : le site, uniquement des fichiers fixes (aucun serveur, aucune base de données, aucun service tiers).
- `robot/` : trois scripts Python (bibliothèque standard seulement) qui relisent chaque nuit les sources ouvertes.
- `.github/workflows/mise-a-jour.yml` : chaque nuit, GitHub lance les scripts, enregistre les données du jour et publie le site sur GitHub Pages. Si une source ne répond pas, la version de la veille est gardée et le propriétaire du dépôt reçoit un courriel.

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

Textes d'accueil, référents, ambassadeurs, dates des rencontres, témoignages, liste des adhérents (`robot/adherents.txt`, un nom d'entreprise par ligne). Le détail est dans l'onglet « Coulisses » du site.

## Sources et licences

Données publiques sous Licence Ouverte Etalab 2.0 (Base adresse nationale, IGN, Éducation nationale, Assurance maladie, FINESS, Hub'eau, Rémi, SNCF, service-public.fr, Arcep, Géorisques, DVF, carte des loyers, ADEME, France Travail, DATAtourisme, transport.data.gouv.fr, Géo'DAE) ; OpenStreetMap © contributeurs OpenStreetMap, ODbL ; fond Plan IGN © IGN. Bibliothèque Leaflet (BSD-2) ; polices Montserrat et Open Sans (SIL Open Font License 1.1).
