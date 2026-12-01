# Objectif du dépôt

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

- La route `POST /api/compass/v1/importation` est raccordée au moteur Python : réception d'un CSV par requête JSON, limite de 5 Mio pour le corps, répertoires `incoming`, `archived` et `error` sous `external/dur/tda-import/`. Le verrou serveur `TDA_IMPORT_SCHEMA_REVIEWED` est à `0` par défaut. Aucun chargement réel n'a encore été validé de bout en bout.
- Avant d'activer ce verrou et de charger des données, vérifier le schéma `SC`, les 25 entrées de `models/TDA-import-mapping.json`, les types, les relations et la présence des sept tables d'extension TDA. La validation technique ne remplace pas la validation métier. L'utilisateur souhaite reprendre l'importation depuis son ordinateur personnel ; ne pas lancer de chargement sans vérifications préalables et instruction de sa part.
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
- L'utilisateur souhaite avancer en TDD, avec tests unitaires isolés, tests REST réels et Swagger ; le parcours demandé va des CSV les moins volumineux aux plus volumineux, sous réserve des dépendances de données. Les tests JWT complets ont réussi sur l'instance initiale ; les tests d'import réel et les assertions SQL restent à faire après validation du schéma.
- L'utilisateur accepte explicitement le compte de démonstration `TDA` / `TDA` dans les tests pour faciliter l'évaluation du POC. Les jetons restent gérés par IRIS et ne doivent pas être figés dans le dépôt. La configuration JWT a été pensée pour être rejouable ; elle ne transporte ni le compte ni les données hors de `external/`.
- Pour reprendre : vérifier d'abord ce qui a réellement été cloné et l'état de la nouvelle instance ; démarrer les services et configurer JWT si nécessaire ; vérifier les tables et le mapping ; ensuite seulement convenir du premier import et vérifier son résultat en SQL. Ne pas supposer qu'un commit ou un push a été effectué tant que Git ne le confirme pas.
