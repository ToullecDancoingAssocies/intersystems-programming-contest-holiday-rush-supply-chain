# Contexte de reprise — 2 décembre 2026

## Projet et attentes

POC open source pour le concours InterSystems Holiday Rush: Supply Chain. Le projet utilise IRIS/SCO dans Docker, le namespace `SC`, Python intégré, une API REST et, plus tard, un front React. L'utilisateur travaille sous Windows avec PowerShell et VS Code. Préférer des explications concrètes, et ne pas ajouter de verrou ou de simulation sans demande.

L'utilisateur veut tester les imports lui-même via Swagger ou Postman, et aussi disposer d'un test REST distinct par fichier CSV. Ces tests envoient réellement le fichier à l'API : pas de faux moteur ni de contrôles présentés comme des imports. L'ordre demandé est par taille croissante, mais les dépendances entre tables peuvent nécessiter un autre ordre.

## Services et accès

- IRIS : conteneur `holiday-rush-iris-serveur`, instance `IRIS`, namespace `SC`. Le port Superserver Windows `1973` correspond au port `1972` du conteneur.
- Terminal : `docker exec -it holiday-rush-iris-serveur iris session IRIS -U SC`.
- Portail : `http://localhost:54774/csp/sys/UtilHome.csp`.
- API : `http://localhost:54774/api/compass/v1` ; authentification JWT native IRIS, compte de démonstration `TDA` / `TDA`.
- Swagger : `http://localhost:8085/`. Le YAML prévoit le nom `swagger-holiday-rush` lors de la prochaine recréation du conteneur Swagger ; ne pas supposer qu'il a déjà été recréé.
- SEEKDATA : `POST http://localhost:54774/csp/sc/seekdata/SEEKDATA`, namespace `SC`, classe `TDA.SEEKDATA`. Lecture vérifiée : `^DM(1)` contient `SeekData ok`. Lors du test, cette application répondait sans authentification.
- Le port Telnet `127.0.0.1:23:23` a été ajouté au YAML mais le conteneur n'a pas de serveur Telnet identifié : la publication seule ne suffit pas. Le changement de YAML n'a pas été appliqué par recréation du conteneur.

## Importation et état vérifié

- `POST /api/compass/v1/importation` reçoit un JSON `filename` et `csv` contenant un fichier complet. Le nom doit figurer dans `models/TDA-import-mapping.json`. JWT requis. Limite du corps : 5 Mio.
- La route JSON a été corrigée et compilée dans `SC` : parenthèses sur les comparaisons de type et accès au champ `http_status` par `%Get`. Le verrou `TDA_IMPORT_SCHEMA_REVIEWED` a été supprimé à la demande de l'utilisateur : une requête valide lance réellement l'import.
- Le moteur effectue un UPSERT par `uid` avec une transaction par fichier. Il écrit `COMMIT` dans le journal juste avant la commande COMMIT. Une erreur entraîne un rollback ; les fichiers reçus sont archivés ou placés dans `error`.
- Vérification SQL le 2 décembre : `SC_Data.Carrier` contient 8 lignes, `SC_Data.Location` contient 17 lignes, et `SC_Data.Supplier` contient 6 lignes. `carriers.csv` a été importé par test REST ; l'utilisateur a importé les localisations via Swagger. Le dernier journal indique ensuite l'insertion des six fournisseurs.
- Une première tentative sur `suppliers.csv` a échoué avec la contrainte de clé étrangère `primaryLocationIdFK` parce que les localisations étaient absentes. Le fichier a été déplacé dans `error` et la transaction annulée ; après import des localisations, un import fournisseur ultérieur a réussi.
- Les journaux sont dans `external/dur/tda-import-logs/` sur Windows et `/external/dur/tda-import-logs/` dans le conteneur. Fichiers reçus sous `external/dur/tda-import/{incoming,archived,error}/`. `external/` n'est pas versionné.
- Les 18 tables SCO ciblées et leurs colonnes de mapping ont été trouvées. Les sept tables d'extension `TDA` étaient absentes lors de la vérification ; leurs classes `.cls` et un schéma SQL existent dans le dépôt, avec des différences. Ne pas supposer qu'elles ont été créées ni qu'elles sont natives SCO.

## Tests et suite

- `python tests/TDA-TestCsvImportation.py CsvRestImportTests.test_02_carriers` lance directement le test REST réel du fichier transporteurs. `python tests/TDA-TestCsvImportation.py -f CsvRestImportTests` lance les 25 tests et s'arrête au premier échec ; ils écrivent réellement en base et le premier concerne une extension TDA encore absente lors de la dernière vérification.
- Les tests JWT réels sont dans `tests/TDA-TestRestImportation.py`. Les anciens tests simulés ont été supprimés à la demande de l'utilisateur. Les tests d'import vérifient la réponse REST ; ajouter des contrôles du contenu en base reste à faire.
- Reprendre avec l'utilisateur : poursuivre l'import des autres fichiers selon leurs dépendances, vérifier les résultats dans IRIS et traiter les extensions TDA en expliquant leur rôle. Ne pas considérer les 25 fichiers comme déjà importés.
- La documentation est dans `README.md`, `documentation/TDA-API-IMPORTATION.md` et `documentation/TDA-IMPORT.md`. Le dépôt contient des modifications non commitées, dont la suppression des anciens tests simulés et les nouvelles sources SEEKDATA et tests CSV : vérifier `git status` avant toute opération Git.
