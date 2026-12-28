# Guide du gestionnaire — Vivre dans le Pays Giennois

Ce guide est destiné à la structure qui porte le site et à ses gestionnaires. Il n'apparaît pas sur le
site : les visiteurs n'y voient que les mentions légales et les sources (lien en bas de page).

Site : https://sandrineanne.github.io/vivre-pays-giennois/

## Modifier les textes sans code (Grist)

👉 **Pas à pas illustré, sans jargon** (modifier un texte, annoncer une rencontre, lire la colonne Contrôle) :
https://github.com/SandrineAnne/vivre-dans-un-territoire/blob/main/PAS-A-PAS-GRIST.md

Textes du site, phrases des communes, dates des rencontres, contacts et histoires insolites se modifient
dans le document Grist « Vivre dans le Pays Giennois — contenus du site » : https://vivre.getgrist.com/pCE2Dh4RTjzi/Vivre-dans-le-Pays-Giennois-contenus-du-site

- **Dans Grist, on écrit ; le robot publie.** Plusieurs fois par jour, il relit le document, contrôle chaque valeur
  et met le site à jour (moins d'une heure). Pour publier tout de suite : onglet **Actions** du dépôt →
  « Contenus (Grist) et publication » → **Run workflow**.
- **La colonne « Contrôle »** dit, dès la saisie, ce que le robot fera de la ligne : ✔ conforme (en ligne
  dans la journée), ⚠ à vérifier (anglais manquant, lien refusé…), ⛔ refusé (mise en forme, texte trop long,
  position manquante). Pas besoin d'aller sur GitHub pour savoir si une modification passera.
- **On ne peut pas casser le site depuis Grist.** Un texte refusé (mise en forme, lien qui ne commence pas
  par https://, texte trop long) est écarté et signalé dans le récapitulatif ; le texte déjà en ligne reste.
- **Ce qui est verrouillé** : la colonne « Emplacement » des textes et le nom des communes (ils relient la
  ligne au site) ; on ne supprime pas de ligne dans ces deux tables. Pour enlever une pastille, vider le texte.
- **Anglais** : chaque table a sa colonne. Vide, la version anglaise affiche le français.
- **Rencontres** : une ligne par date ; elle disparaît du site le lendemain.
- **Contacts** : fonctions et adresses de service seulement, jamais un nom ni une adresse personnelle. Le
  premier contact coché « Reçoit les messages du site » reçoit le formulaire et les signalements d'erreur.
- **Accès** : le MEPAG invite les éditeurs par courriel (Partager → rôle Éditeur). Le document reste en
  lecture publique pour que le robot le lise : il ne contient que ce qui est déjà sur le site. L'ouvrir dans un espace d'équipe
  au nom du porteur : un document public d'un espace personnel laisse lire le nom de son propriétaire.
- **Gratuit, avec des limites suffisantes** (offre gratuite de Grist en ligne, décembre 2026) :
  5 000 lignes par document (le nôtre en a une centaine), **3 000 appels par mois pour tout le compte** (limite abaissée en
  juillet 2026 ; le robot fait un seul appel par passage tant que le document n'a pas changé), historique de 30 jours.
  **Deux éditeurs invités gratuits par document** : au-delà, espace d'équipe ou offre
  payante. L'offre peut changer : le site ne dépend jamais de Grist pour s'afficher, et le document se
  déménage (menu ⋯ → Télécharger → .grist, import dans une autre instance, puis changer `serveur` et `doc`
  dans `contenus-grist.json`).
- **Historique** : Grist garde chaque version (menu ⋯ → Historique du document) ; GitHub aussi.

## Suivre le site au quotidien

- **Bilan de chaque mois, par courriel** : le robot envoie une page simple (jours sans panne, changements repris,
  ce qu'il reste à faire, nouvelles éditions de données à reprendre). Tous les bilans restent dans l'onglet
  **Issues**, étiquette `bilan-mensuel`.
- **Une nouvelle édition** (population de l'Insee, taxe foncière, année météo) est reprise toute seule. Le bilan du jour et celui
  du mois l'annoncent : rien à faire, sauf à la dire aux élus si elle les intéresse.
- **« Résultat inattendu »** sur une source : la valeur a trop changé, le site garde l'ancienne. Comparer avec le site de la source.
- **La fiabilité, visible par tous** : rubrique **Coulisses** du site, un carré par jour sur 30 jours.
- **Le robot est surveillé** : programmé quatre fois par jour (GitHub en saute), il réessaie les sources en panne,
  vérifie après publication que la page en ligne est la bonne, et une fiche « Le robot de mise à jour ne passe
  plus » s'ouvre s'il se tait 36 heures. Il passe une fois par jour, le plus souvent le matin.
- **Bilan de chaque passage** : onglet **Actions** du dépôt → dernière exécution « Mise à jour des données
  et publication » → récapitulatif. Il dit, source par source, ce qui a été mis à jour, ce qui ne l'a pas
  été, pourquoi, et que faire.
- **Alerte par courriel** : si une même source échoue deux jours de suite malgré les nouveaux essais, le robot ouvre une fiche
  « Données non mises à jour » (onglet **Issues**). Pour la recevoir par courriel : bouton **Watch** en haut
  du dépôt → « Custom » → « Issues ». La fiche se ferme seule quand tout est revenu.
- **Corrections locales** (lieu déplacé ou fermé, pas encore corrigé à la source) : fichier
  `site/corrections.json` (bouton ✏️ sur GitHub). Le bilan de la nuit indique quand une correction peut
  être retirée parce que la source officielle est à jour.
- **Filet de sécurité des modifications** : un texte modifié à la main (crayon ✏️ de GitHub) est
  contrôlé avant publication. Si la page ne fonctionne plus (guillemet ou virgule de travers, fichier
  coupé), rien n'est publié : le site en ligne reste tel qu'il était, la tâche apparaît en rouge dans
  l'onglet **Actions** avec la ligne à corriger, et GitHub prévient par courriel l'auteur de la
  modification. Pour revenir en arrière : onglet **Code** → **Commits** → la modification → « Revert ».
- **Mises à jour de sécurité** : une fois par mois au plus, GitHub propose une mise à jour des actions du
  robot (onglet **Pull requests**). Cliquer sur « Merge », puis vérifier que la nuit suivante est verte.

## D'où viennent les données, ce qu'il reste à tenir, les limites

Le principe : reprendre automatiquement tout ce que l'État et ses opérateurs publient déjà, et ne garder à la main que ce qu'aucune donnée publique ne dit. Sur le site, le bouton « Voir d'où viennent les données », tout en haut, le montre bloc par bloc.

### 1. Données publiques ouvertes

17 jeux de données branchés : adresses, IGN, Insee, Éducation nationale, Assurance maladie, FINESS, SNCF, Rémi, service-public.fr, DVF, loyers, Arcep, Hub'eau, Géorisques, OpenStreetMap… Gratuites et réutilisables. Plus de 1 800 lieux sur la carte.

### 2. Mise à jour automatique, chaque nuit

Un petit programme télécharge les sources, garde les 50 communes du bassin et régénère le site. Aucune saisie, aucune base à administrer.

### 3. Une courte liste tenue par le MEPAG

Référents, ambassadeurs, dates des rencontres, témoignages, quelques textes. Ils se modifient en ligne, depuis un navigateur, sans rien installer.

### La fiabilité vient de la simplicité

**Une seule source par information** — Chaque donnée vient de celui qui la produit (Éducation nationale, Assurance maladie, SNCF…). Rien n'est recopié à la main.

**Chaque bloc dit d'où il vient** — Bouton « Voir d'où viennent les données » : vert = automatique, orange = MEPAG. Une erreur se corrige chez le producteur.

**Si une source tombe en panne** — Le site garde la dernière version valide et l'indique dans le bilan de la nuit (voir plus bas). Si la panne dure deux nuits, les gestionnaires du MEPAG reçoivent un courriel automatique. Même chose, mais dès le premier passage, quand une source **change de forme** (une colonne qui change de nom, par exemple) : la fiche nomme la colonne. Cela ne se règle pas tout seul : la transmettre à la personne qui suit la partie technique.

**Données annuelles** — Les données de la comparaison de l'accueil se tiennent presque seules : lumière la nuit, garde d'enfants et métiers recherchés sont repris **chaque mois** par le robot. Pour les loyers, les nouveaux arrivants et les données de fond (écoles, commerces, horaires des mairies), le bilan du mois signale quand une nouvelle édition est à reprendre ; la personne qui suit la partie technique s'en charge avec la skill.

**Peu de choses à tenir à la main** — Une dizaine de rubriques (référents, rencontres, témoignages, textes), à relire une fois par an.

| Rubrique | Source publique | Mise à jour par la source | État |
|---|---|---|---|
| Adresses (recherche) | Base adresse nationale | En continu | ✔ Branché : 38 063 adresses |
| Fond de carte | IGN : Plan IGN v2 | En continu | ✔ Branché : extrait figé jusqu'au zoom 13 |
| Contours des communes | IGN Admin Express | Chaque année | ✔ Branché : 50 communes |
| Population, évolution sur six ans | Insee, populations communales | À chaque édition, reprise toute seule | ✔ Branché : 2025 |
| Prix de l'eau et de l'assainissement | Observatoire national SISPEA (OFB) | Chaque semaine | ✔ Branché |
| Taxe foncière | DGFiP | À chaque édition, reprise toute seule | ✔ Branché : taux 2025 |
| Qualité de l'air | Lig'Air, indice Atmo | Chaque nuit | ✔ Branché |
| Cantines scolaires, part de bio | « ma cantine », ministère de l'Agriculture | Chaque nuit | ✔ Branché : cantines déclarées |
| Fermes bio en vente directe | Agence Bio | Chaque nuit | ✔ Branché : sociétés nommées, les autres comptées |
| Soleil, pluie, chaleur, gel ; étés vers 2050 | Météo-France | Une fois l'année close ; à chaque édition | ✔ Branché : depuis 2015 |
| Bruit des grands axes | Préfecture (DDT), classement sonore | Tous les cinq ans environ, à relancer à la main | ✔ Branché : 2025 |
| Écoles, collèges, lycées | Éducation nationale : annuaire de l'éducation | Chaque jour | ✔ Branché : 67 établissements |
| Cars Rémi (arrêts, lignes) | Région Centre-Val de Loire (GTFS) | À chaque changement de service | ✔ Branché : 76 arrêts, 13 lignes |
| Trains directs vers Paris | SNCF (GTFS national) | À chaque changement de service | ✔ Branché : 6 allers et 6 retours par jour depuis Gien et Briare |
| Médecins, dentistes, kinés, infirmiers… | Assurance maladie : annuaire des professionnels de santé | En continu | ✔ Branché : 217 soignants libéraux |
| Pharmacies, hôpitaux, maisons de santé, PMI, labos | Ministère de la Santé : FINESS | Chaque mois | ✔ Branché : 47 établissements |
| Mairies, France services, CAF, CPAM, CCAS… (horaires, téléphone) | Annuaire de l'administration (service-public.fr) | En continu | ✔ Branché : 103 services |
| Gares, piscines, médiathèques, musées, zones d'activité | IGN : BD TOPO | Chaque trimestre | ✔ Branché |
| Commerces, restaurants, aires de jeux, sport, bornes de recharge, hébergements | OpenStreetMap (base collaborative) | En continu | ✔ Branché : environ 800 lieux |
| Loyers | Carte des loyers de l'État | Chaque année | ✔ Branché : 50 communes |
| Prix des ventes immobilières | DVF (Direction générale des finances publiques) | Deux fois par an | ✔ Branché : ventes 2023-2025 |
| Fibre optique | Arcep | Chaque trimestre | ✔ Branché : taux par commune |
| Qualité de l'eau du robinet | Hub'eau (ministère de la Santé) | À chaque contrôle | ✔ Branché : dernier contrôle par commune |
| Risques naturels et technologiques | Géorisques | En continu | ✔ Branché : risques par commune |
| Résultats au brevet et au bac, effectifs des écoles | Éducation nationale : indicateurs de valeur ajoutée, effectifs par école | Chaque année | ✔ Branché : 12 collèges et lycées, 48 écoles |
| Performance énergétique des logements (DPE) | ADEME : DPE des logements existants | En continu | ✔ Branché : 14 112 diagnostics, par commune |
| Covoiturage et autostop organisé | Base nationale des lieux de covoiturage (transport.data.gouv.fr) | En continu | ✔ Branché : 4 aires, 53 points d'autostop |
| Défibrillateurs | Géo'DAE, base nationale des défibrillateurs | En continu | ✔ Branché : 22 appareils |
| Stationnements vélo, points d'eau potable | OpenStreetMap | En continu | ✔ Branché : 76 et 35 points |
| Sorties et événements (60 jours) | DATAtourisme (offices de tourisme) | Chaque nuit | ✔ Branché : 71 sorties au 10/12/2026 |
| Balades, sites à visiter, activités, producteurs, hébergements | DATAtourisme (offices de tourisme) | Chaque nuit | ✔ Branché : 105 balades, 644 lieux |
| Agences, entreprises qui recrutent, événements emploi | France Travail : Référentiel des agences, La Bonne Boite, Mes événements emploi | Chaque nuit | ✔ Branché : 120 établissements, 29 événements dans le Loiret |
| Chiffres de l'emploi du bassin | France Travail : API Marché du travail | Chaque trimestre | ✔ Branché : offres sur 12 mois, part de CDI |
| Offres d'emploi détaillées | France Travail : API Offres d'emploi | En continu | → Accès demandé le 10/12/2026 (accès sous conditions) ; script prêt |
| Crèches et assistantes maternelles | Insee : base permanente des équipements ; monenfant.fr | Chaque année | ✖ Pas de fichier ouvert accessible pour ces communes : renvoi vers le relais petite enfance |
| Collège public de secteur selon l'adresse | Éducation nationale : carte scolaire des collèges publics | À chaque révision | ✔ Branché : 50 communes, Gien rue par rue |
| École de secteur (Gien, Briare, Sully, Bray-Saint-Aignan) | Mairies : périmètres scolaires, non publiés en données ouvertes | À chaque révision | → À demander aux 4 mairies ; d'ici là, renvoi vers la mairie |
| Vues à 360° de la visite | Panoramax (Licence Ouverte) : SDIS 45 et contributeurs | Figé | ✔ Branché : 6 vues choisies, copiées sur le site |
| Places en crèche, médecins qui prennent de nouveaux patients, logements à louer | Aucune source ouverte | — | ✖ Renvoi vers un référent |

### Ce que le MEPAG devra tenir à jour

- **Annuaire des référents** (À chaque changement) : Accueil, logement, santé, emploi du conjoint : fonction, téléphone, courriel.
- **Réseau d'ambassadeurs** (Chaque trimestre) : Salariés volontaires, avec accord écrit (RGPD) et durée de conservation.
- **Rencontres des nouveaux arrivants** (2 à 4 fois par an) : Date, lieu, inscription.
- **Témoignages et photos** (1 à 2 fois par an) : Avec autorisation de diffusion écrite.
- **Entreprises adhérentes et page recrutement** (Chaque année) : Nom, secteur, lien vers leurs offres.
- **Textes courts (communes, thèmes, territoire insolite)** (Relecture annuelle) : Rédigés une fois, relus avec les communes et les offices de tourisme.
- **Offres réservées au réseau (facultatif)** (Au fil de l'eau) : Seulement si elles ne sont pas déjà sur France Travail.
- **Réponses aux demandes du formulaire** (En continu) : C'est un service : quelqu'un doit répondre sous 48 h.

**En pratique :** une personne référente, quelques heures par trimestre pour les fiches. La vraie charge, c'est de répondre aux nouveaux arrivants : c'est un service, pas une base de données.

### Les limites à connaître

- **Une donnée publique dit ce qui existe, pas ce qui est disponible.** Places en crèche, médecins qui acceptent de nouveaux patients, logements à louer : aucune source ouverte. Le site oriente vers le bon interlocuteur.
- **Le collège de secteur est fiable, l'école de secteur ne l'est pas partout.** La carte scolaire des collèges est publiée par l'Éducation nationale et branchée. Celle des écoles relève des mairies : à Gien, Briare, Sully-sur-Loire et Bray-Saint-Aignan, le site affiche l'école la plus proche et renvoie vers la mairie.
- **Temps de trajet estimés** (vol d'oiseau majoré de 30 %, vitesses moyennes). Un service de calcul d'itinéraires peut être branché ensuite.
- **OpenStreetMap est collaboratif.** Commerces, restaurants et aires de jeux y sont nombreux mais pas exhaustifs ; un commerçant ou une mairie peut les compléter gratuitement.
- **Indicateurs, pas expertises.** Loyers et prix sont des moyennes communales ; les risques sont ceux de la commune, pas de la parcelle (l'état des risques reste obligatoire à la vente ou à la location).
- **Deux rythmes de mise à jour.** Sorties, balades, lieux touristiques, santé et emploi : chaque nuit, automatiquement. Données de fond (adresses, écoles, commerces, transports, prix) : photographie du 10/12/2026, à rafraîchir une à deux fois par an (voir les coûts ci-dessous). Le fond de carte est intégré au site pour la vue d'ensemble ; en zoomant, et pour la vue aérienne, il est chargé en direct depuis l'IGN (gratuit, sans clé).
- **Qualité des sources.** Une école fermée ou un arrêt déplacé peut rester affiché le temps que le producteur corrige ; chaque information affiche sa source.
- **Accessibilité et données personnelles.** Le site ne collecte rien : le message au référent part de la messagerie de l'habitant. Reste la déclaration d'accessibilité (RGAA), obligatoire pour un site public, à publier par le MEPAG.
- **Un site ne remplace pas l'accueil humain.** Sans référent qui répond et sans ambassadeurs, l'outil reste une vitrine.

### Faire vivre l'outil en autonomie

Le site est un dossier de fichiers, sans base de données ni serveur à administrer. Un robot gratuit le met à jour chaque nuit. Le MEPAG peut tout porter seul, avec un compte gratuit.

#### Un compte GitHub au nom du MEPAG

0 €

- Créer un compte « organisation » gratuit sur github.com (10 minutes).
- Le dépôt actuel y est transféré en un clic : site, robot de nuit et historique suivent.
- Ajouter les deux clés d'accès gratuites (DATAtourisme, France Travail) dans les réglages.
- Adresse fournie : nom-du-compte.github.io/…

#### Même chose, à une sous-adresse du site du MEPAG

0 € à ≈ 15 € par an

- Sous-adresse du site existant : gratuite, une ligne à ajouter chez le prestataire qui gère le nom de domaine.
- Ou nouveau nom de domaine : ≈ 10 à 15 € par an.
- Le cadenas (https) est fourni gratuitement.

#### Chez l'hébergeur du site du MEPAG

Selon le contrat actuel

- Le dossier du site se copie tel quel chez n'importe quel hébergeur.
- Le robot de nuit reste sur le compte GitHub gratuit, ou est repris par le prestataire web (sur devis).
- Utile pour garder un seul prestataire, ou un hébergement en France.

### Tous les coûts, sans oubli

Aucun abonnement logiciel n'est nécessaire. Le seul coût récurrent obligatoire est du temps humain.

| Poste | Coût | Qui s'en charge | À savoir |
|---|---|---|---|
| Hébergement du site | 0 € | GitHub Pages | Gratuit pour un dépôt public. Limites : site de 1 Go (celui-ci pèse moins de 10 Mo), 100 Go de trafic par mois, largement suffisant. |
| Robot de mise à jour de nuit | 0 € | GitHub Actions | Gratuit pour un dépôt public. |
| Compte GitHub | 0 € | Le MEPAG | Offre gratuite pour les organisations. Deux personnes administratrices conseillées, pour ne jamais perdre l'accès. |
| Données publiques | 0 € | État et opérateurs | Licence Ouverte : réutilisation gratuite, en citant la source (déjà fait sur le site). |
| Clé DATAtourisme | 0 € | Le MEPAG | Compte gratuit sur datatourisme.fr. |
| Clés France Travail | 0 € | Le MEPAG | Compte gratuit sur francetravail.io. L'accès aux offres d'emploi détaillées est restreint : il se demande à francetravail.io/contact, sans garantie. |
| Fond de carte, polices, photos | 0 € | — | Plan IGN, polices et bibliothèques libres ; photos sous licence libre, auteurs cités. |
| Messages des habitants | 0 € | Le MEPAG | Une boîte e-mail existante (accueil, référent). Le site ne stocke rien. |
| Adresse du site | 0 € à ≈ 15 €/an | Le MEPAG | Gratuite en sous-adresse ; nouveau nom de domaine : ≈ 10 à 15 € par an. Le prestataire du nom de domaine peut facturer la petite intervention. |
| Mise en route | ≈ 1 journée | Un agent | Compte, transfert du dépôt, clés, adresse du référent, relecture des textes. |
| Référent accueil | Le vrai coût | Le MEPAG | Répondre aux messages, organiser les rencontres, animer les ambassadeurs. |
| Textes et rubriques | Quelques heures par trimestre | Le référent | Modifiables en ligne, depuis un navigateur. |
| Surveillance | ≈ 5 min par semaine | Le référent | Lire les courriels d'alerte ; la plupart du temps, rien à faire. |
| Corrections locales | Quelques minutes par signalement | Le référent | Noter le changement dans le fichier des corrections, prévenir le producteur (OpenStreetMap, Assurance maladie, ARS), retirer la correction quand le robot l'indique. |
| Données de fond | ½ journée, 1 à 2 fois par an | Une personne à l'aise avec l'informatique, ou un prestataire | Relancer le programme fourni pour rafraîchir écoles, commerces, transports et prix. |
| Réparation du robot | Rare, sur devis | Une personne à l'aise avec l'informatique, ou un prestataire | Seulement si une source change sa façon de publier. |
| Accessibilité (obligation légale) | Temps interne, ou audit sur devis | Le MEPAG | Déclaration d'accessibilité à publier : auto-évaluation possible. |
| Photos du territoire | 0 € ou sur devis | Le MEPAG | Facultatif : photos des services ou d'habitants (avec leur accord), ou photographe. |
| Faire connaître le site | Impression | Le MEPAG | Facultatif : affiche ou carte avec QR code, dans les entreprises et les mairies. |

**En résumé :** 0 € de frais obligatoires, environ 15 € par an pour une adresse à soi, et du temps : une journée pour démarrer, puis surtout celui du référent qui répond aux nouveaux arrivants.
