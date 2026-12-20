# Objectif du dépôt

## Current continuation - 20 December 2026

- Read the current working-state section at the top of `REPRISECONTEXT.MD`; it supersedes older status descriptions below. Continue autonomously on remaining project work and fresh GitHub deployment, with the user aiming to submit on the evening of 20 December; the user says the contest date is in Boston and extends into 21 December in Paris.
- `tasktodo.csv` has the status in column B and is sorted by status. Preserve that order and use the column header instead of assuming status is the last field.
- The backend now implements supported receiving, environmental inspection/repair, line-level package preparation and physical carrier handover. Financial reporting, storage attribution and profitability decline alerts are implemented with incomplete-data checks; an isolated short end-to-end game passed; broader reconciliation, 90-day scenario validation, calibrated difficulty and exceptional React front workflows remain incomplete. The local React interface and tested workflows are documented in `documentation/TDA-frontend.md`; fresh setup and replay are in `documentation/TDA-github-deploy.md`. The user permits resetting demo data to replay; archive existing durable data and validate paths.
- The initial stock, supplier weights/prices, product sale prices and indoor policies are explicitly authorized fictional demonstrator data. Reproducible preparation is `deploiement/TDA-PrepareDemoData.ps1`; activate production-based import separately with `deploiement/TDA-ConfigureImportProduction.ps1`. Area-wide environmental tests must not be run against the shared stock.
- Keep all new user-facing documentation in English. Maintain concise progress updates in French and report the task slope only in the user-requested form.

## Task progress tracking

- After completing a task, update its status in `tasktodo.csv` and append a checkpoint to `TDA-task-progress.csv` after accounting for any tasks added, reopened or split. Report the task slope to the user: positive when the number of open tasks increases, zero when it stays constant, and negative when it decreases. Include the current open count and its change.
- Track the highest **observed** number of open tasks from the recorded checkpoints. When reporting whether the project is before or after its peak, distinguish the observed peak from the ultimate peak: a decline does not prove that more tasks will not be discovered. Do not invent historical checkpoints.
- Keep project documentation in English. During sustained work, review its organization approximately every 20 minutes and reorganize when useful; this applies while actively working, not as a background job.

## Reprise du 9 décembre 2026

- Le guide HTML en anglais commence à `documentation/TDA-guide-index.html` ; les flux et limitations du simulateur sont dans `documentation/TDA-guide-flows.html`. Le joueur fait lui-même ses prévisions ; les seuils environnementaux par article sont des axiomes de Sam, pas des données fabricants.
- L'historique est fictif, hebdomadaire, séparé du stock opérationnel et chargé par `tests/TDA-TestHistoryData.py`. La route unique `/api/compass/v1/history/{year}/{week}` sert l'année ISO courante et les cinq précédentes ; la date de référence est configurable par `TDA_HISTORY_AS_OF`, la semaine 23 n'est qu'un exemple. Les consommateurs externes simulés ont un préfixe `SIM` ; leur enregistrement REST ne met pas en œuvre le moteur de simulation.
- Pour les structures et la préparation du démonstrateur, consulter la mise à jour dans `REPRISECONTEXT.MD`. Les nouvelles tables sont des structures de travail : les règles, relations et workflows ne sont pas tous implémentés. Le lanceur `deploiement/TDA-Deploy.ps1 -AllowAnonymous` exécute aussi les tests de chargement des références et de l'historique ; ils modifient la base.
- Sam choisit dans le futur front le nombre d'années de comparaison. Le back-end opérationnel est en construction : prévisions, lecture des référentiels, saisie des réceptions en attente et sélection prudente d'un lot sont disponibles, mais les workflows complets ne le sont pas. Règles choisies : rupture globale A+B, quarantaine suivie d'une décision de perte de Sam, disponibilité après validation du contrôle. Hypothèse de jeu : 90 jours simulés en 30 minutes réelles, soit 20 secondes par jour simulé.
- Surveiller uniquement l'humidité et la température intérieures des magasins de stockage A et B. L'utilisateur exclut la météo extérieure du projet ; l'énoncé du concours mentionne néanmoins une source météo, écart potentiel à signaler sans réintroduire ce flux.
- Sam doit saisir article, quantité, fournisseur et date/heure simulées de commande. Un ordonnanceur encore à développer appellera un consommateur fournisseur REST simulé `SIM` à l'échéance ; le moteur devra simuler avance et retard. L'API de prévision actuelle stocke seulement la date de besoin, pas la date de commande ni le fournisseur.
- Ordre de travail : définir structures, flux et contrats du back-end ; construire le moteur fournisseurs/livreur/clients ; jouer une partie via les API et IRIS pour vérifier les points d'entrée ; définir puis tester des scénarios facile, difficile et catastrophique avec des écarts-types croissants. Ne pas considérer ces étapes comme déjà achevées.

L'objectif de ce dépôt est de développer l'application pour le concours InterSystems « Holiday Rush: Supply Chain » :

https://community.intersystems.com/post/intersystems-programming-contest-holiday-rush-supply-chain

Tous les documents PDF de ce dépôt doivent être rédigés en anglais.

## Choix techniques et reprise

- Développer l'application en Python avec InterSystems IRIS et son intégration Python. Ne pas utiliser Flask.
- Placer les nouveaux fichiers sources de l'application dans `src/`. La priorité actuelle est le back-end ; un front-end React est prévu ultérieurement.
- Avec le Compose actuel, `src/` est monté en lecture seule sur `/opt/tda-python`, qui figure dans `PYTHONPATH`. Ne pas supposer que `/usr/irissys/mgr/PYTHON` existe ou est utilisé. Le script de copie vers ce dernier chemin est une alternative, pas le déploiement utilisé par Compose.
- Préfixer tous les nouveaux fichiers du projet par `TDA-`, selon le format `TDA-FileName`. Cette convention ne renomme pas automatiquement les fichiers existants ; conserver `AGENTS.MD` sous son nom reconnu.
- Tous les fichiers sources, notamment les fichiers `.py`, `.cls` et `.int`, doivent également porter le préfixe `TDA-`.
- Les données du concours et les données fictives enrichies se trouvent dans `data/`. Les correspondances SCO, les propriétés d'import, les KPI candidats, les routes REST et les cas d'usage de Sam se trouvent dans `models/`.
- Les routes marquées `PLANNED` et les KPI candidats décrivent des fonctionnalités à développer ou configurer ; ils ne sont pas nécessairement implémentés.
- L'instance SCO canonique utilisée pour examiner les propriétés est distincte de celle du dépôt. Ne pas présumer qu'elle est disponible ou modifier ses données sans instruction.

## État au 1 décembre 2026 et reprise

- La route `POST /api/compass/v1/importation` est raccordée au moteur Python : réception d'un CSV par requête JSON, limite de 5 Mio pour le corps, répertoires `incoming`, `archived` et `error` sous `external/dur/tda-import/`. Le 2 décembre 2026, `carriers.csv` a été importé via REST : huit lignes ont été vérifiées dans `SC_Data.Carrier`.
- Les 18 tables SCO ciblées existent ; sept tables d'extension TDA sont absentes de l'instance vérifiée. Le mapping, les types et les relations des autres fichiers restent à vérifier au fil des imports. L'utilisateur a demandé de retirer le verrou d'import : ne pas le réintroduire.
- Les CSV de référence sont dans `data/`. Le plus petit est `humidityPolicies.csv` (79 octets) et cible une table d'extension. Les tests REST peuvent parcourir les fichiers par taille croissante, mais cet ordre ne garantit pas le respect des dépendances ; ils s'arrêtent à la première erreur. Ajouter des assertions SQL sur les données chargées : une réponse HTTP réussie ne suffit pas à vérifier le contenu des tables.
- L'application REST utilise le JWT natif d'IRIS. `deploiement/TDA-SetupJwt.ps1` permet de rejouer la configuration, sans créer le compte ni attribuer ses droits. Le compte de démonstration attendu par les tests est `TDA` / `TDA` ; il doit exister et être autorisé dans l'instance. Les tests du login, du refresh, de la rotation et des rejets ont réussi sur l'instance actuelle.
- Swagger UI est disponible avec le profil Compose `swagger`, sur `http://localhost:8085/`. La spécification est `models/TDA-openapi.json`. Les tests isolés et les tests d'intégration REST sont dans `tests/` ; leur exécution et leurs prérequis sont décrits dans `documentation/TDA-API-IMPORTATION.md`.
- Sur un nouveau poste, cloner le dépôt, démarrer les services, vérifier que le namespace `SC` existe, puis rejouer le script JWT. `external/` n'est pas versionné : données, utilisateurs, configuration durable et tables supplémentaires de ce poste ne sont pas transférés par Git. Voir `README.md` et `documentation/TDA-IMPORT.md` pour les prérequis et les limites.

## Contexte de la collaboration et décisions prises

- L'utilisateur travaille sous Windows, avec Docker Desktop, PowerShell et l'extension InterSystems pour VS Code. Il apprécie les explications pédagogiques et concrètes, notamment sur les chemins Windows/Linux, les ports, les variables d'environnement et le rôle de chaque composant. Le projet est un POC open source pour un concours : privilégier des solutions simples, compréhensibles et rejouables.
- Le trajet HTTP observé est : client Windows sur `localhost:54774` → Apache sur le port 80 du conteneur Web Gateway → module Web Gateway → IRIS `sco:1972` sur le réseau Docker → application REST dans `SC`. Le port publié `1973` sert aux connexions directes IRIS et ne fait pas partie de ce trajet HTTP. Swagger sur `localhost:8085` relaie aussi `/api/` vers la Gateway.
- Sur la machine initiale, `iris list` indiquait une instance `IRIS` installée sous `/usr/irissys`, avec données sous `/external/dur/`. `$SYSTEM.Version.IsUnicode()` retournait `1`. Ce sont des observations de cette instance, à revérifier sur une nouvelle installation.
- Dans le portail d'administration, le compte `Admin` ne proposait que `%SYS` et `USER` dans le sélecteur SQL ; la connexion avec le compte `TDA` permettait d'accéder au namespace `SC`. La table des produits était alors vide. Ne pas en déduire que toutes les autres tables sont vides.
- L'utilisateur souhaite un back-end REST et un futur front-end React. Il a demandé un fichier CSV complet dans le JSON de chaque requête, et non un découpage en plusieurs messages. L'import doit déposer le fichier, puis l'archiver ou le déplacer en erreur selon le résultat. Le moteur fonctionne par transactions par fichier et peut nécessiter un contrôle manuel si l'état du commit ou l'archivage est incertain.
- L'utilisateur souhaite des tests réels sans moteur ni réponses simulés, ainsi que Swagger ; le parcours demandé va des CSV les moins volumineux aux plus volumineux, sous réserve des dépendances de données. Les tests JWT complets ont réussi sur l'instance initiale ; les tests d'import réel et les assertions SQL restent à faire après validation du schéma.
- L'utilisateur accepte explicitement le compte de démonstration `TDA` / `TDA` dans les tests pour faciliter l'évaluation du POC. Les jetons restent gérés par IRIS et ne doivent pas être figés dans le dépôt. La configuration JWT a été pensée pour être rejouable ; elle ne transporte ni le compte ni les données hors de `external/`.
- Pour reprendre : vérifier d'abord ce qui a réellement été cloné et l'état de la nouvelle instance ; démarrer les services et configurer JWT si nécessaire ; vérifier les tables et le mapping ; ensuite seulement convenir du premier import et vérifier son résultat en SQL. Ne pas supposer qu'un commit ou un push a été effectué tant que Git ne le confirme pas.
