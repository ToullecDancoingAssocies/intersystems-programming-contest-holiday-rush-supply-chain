# Contexte de reprise — 2 décembre 2026

## Projet et attentes

POC open source pour le concours InterSystems Holiday Rush: Supply Chain. Le projet utilise IRIS/SCO dans Docker, le namespace `SC`, Python intégré, une API REST et, plus tard, un front React. L'utilisateur travaille sous Windows avec PowerShell et VS Code. Préférer des explications concrètes, et ne pas ajouter de verrou ou de simulation sans demande.

L'utilisateur veut tester les imports lui-même via Swagger ou Postman, et aussi disposer d'un test REST distinct par fichier CSV. Ces tests envoient réellement le fichier à l'API : pas de faux moteur ni de contrôles présentés comme des imports. La suite est désormais ordonnée selon les dépendances entre tables.

## Services et accès

- IRIS : conteneur `holiday-rush-iris-serveur`, instance `IRIS`, namespace `SC`. Le port Superserver Windows `1973` correspond au port `1972` du conteneur.
- Terminal : `docker exec -it holiday-rush-iris-serveur iris session IRIS -U SC`.
- Portail : `http://localhost:54774/csp/sys/UtilHome.csp`.
- API : `http://localhost:54774/api/compass/v1` ; authentification JWT native IRIS, compte de démonstration `TDA` / `TDA`.
- Swagger : `http://localhost:8085/`. Le conteneur et le Compose ont été nommés `holoday-rush-swagger`, selon la demande explicite de l'utilisateur.
- SEEKDATA : `POST http://localhost:54774/csp/sc/seekdata/SEEKDATA`, namespace `SC`, classe `TDA.SEEKDATA`. Lecture vérifiée : `^DM(1)` contient `SeekData ok`. Lors du test, cette application répondait sans authentification.
- Le port Telnet `127.0.0.1:23:23` a été ajouté au YAML mais le conteneur n'a pas de serveur Telnet identifié : la publication seule ne suffit pas. Le changement de YAML n'a pas été appliqué par recréation du conteneur.

## Importation et état vérifié

- `POST /api/compass/v1/importation` reçoit un JSON `filename` et `csv` contenant un fichier complet. Le nom doit figurer dans `models/TDA-import-mapping.json`. JWT requis. Limite du corps : 5 Mio.
- La route JSON a été corrigée et compilée dans `SC` : parenthèses sur les comparaisons de type et accès au champ `http_status` par `%Get`. Le verrou `TDA_IMPORT_SCHEMA_REVIEWED` a été supprimé à la demande de l'utilisateur : une requête valide lance réellement l'import.
- Le moteur effectue un UPSERT avec une transaction par fichier : clé `uid` par défaut, ou `key_target` si le mapping en définit une. Il écrit `COMMIT` dans le journal juste avant la commande COMMIT. Une erreur entraîne un rollback ; les fichiers reçus sont archivés ou placés dans `error`.
- Vérification SQL le 2 décembre : `SC_Data.Carrier` contient 8 lignes, `SC_Data.Location` contient 17 lignes, et `SC_Data.Supplier` contient 6 lignes. `carriers.csv` a été importé par test REST ; l'utilisateur a importé les localisations via Swagger. Le dernier journal indique ensuite l'insertion des six fournisseurs.
- Une première tentative sur `suppliers.csv` a échoué avec la contrainte de clé étrangère `primaryLocationIdFK` parce que les localisations étaient absentes. Le fichier a été déplacé dans `error` et la transaction annulée ; après import des localisations, un import fournisseur ultérieur a réussi.
- Les journaux sont dans `external/dur/tda-import-logs/` sur Windows et `/external/dur/tda-import-logs/` dans le conteneur. Fichiers reçus sous `external/dur/tda-import/{incoming,archived,error}/`. `external/` n'est pas versionné.
- Les 18 tables SCO ciblées et leurs colonnes de mapping ont été trouvées. Les tables d'extension du projet sont dans le schéma `SC_Data`, et non un schéma SQL `TDA` séparé. Elles ont été créées dans l'instance examinée ; ne pas les confondre avec des tables natives SCO. Les scripts SQL de création figurent dans `models/`.

## Tests et suite

- `python tests/TDA-TestCsvImportation.py -f CsvRestImportTests` lance les 25 tests d'import réels, en ordre de dépendances, et s'arrête au premier échec. Les noms et numéros des tests individuels correspondent à cet ordre. `python tests/TDA-TestReferenceData.py` charge uniquement les unités, localisations, produits, fournisseurs, clients et transporteurs. L'utilisateur a confirmé que ce dernier fonctionne.
- `python tests/TDA-TestDeleteImportedData.py` vide les 25 tables correspondant aux CSV, vérifie les comptes, puis supprime les fichiers directement présents dans `external/dur/tda-import-logs`. La table `SC_Data.UnitOfMeasure` est conservée. Ce test est destructif ; ne pas le lancer sans que l'utilisateur le demande. Sa syntaxe COMMIT/ROLLBACK a été corrigée après un échec ; l'utilisateur n'a pas confirmé une nouvelle exécution complète depuis cette correction.
- Les tests JWT réels sont dans `tests/TDA-TestRestImportation.py`. Les anciens tests simulés ont été supprimés à la demande de l'utilisateur. Les tests d'import vérifient la réponse REST ; ajouter des contrôles du contenu en base reste à faire.
- Les tests ont progressé jusqu'à `inventoryThresholds`, où l'ancien ordre échouait car les produits n'étaient pas encore chargés ; l'ordre a ensuite été corrigé. Ne pas considérer les 25 fichiers comme déjà importés ni déduire l'état courant de la base des comptages historiques ci-dessus.
- La documentation est dans `README.md`, `documentation/TDA-API-IMPORTATION.md` et `documentation/TDA-IMPORT.md`. Le dépôt contient des modifications non commitées, dont la suppression des anciens tests simulés et les nouvelles sources SEEKDATA et tests CSV : vérifier `git status` avant toute opération Git.

## Réflexion métier : ordre des actions et flux parallèles

L'utilisateur demande d'abord de réfléchir à une chronologie simple sur une ligne, puis de la représenter avec plusieurs lignes parallèles. Il s'agit d'une analyse à discuter, pas d'une fonctionnalité déjà développée. Sam gère l'entrepôt et prépare les commandes clients pour les magasins ; le périmètre demandé s'arrête à la préparation et à la livraison, sans facturation. Une commande d'un magasin est une commande de vente pour CrunchCo ; une commande d'approvisionnement est une commande d'achat auprès d'un fournisseur.

### Chronologie initiale, sur une ligne

Entrées et référentiels disponibles → réception d'une commande client → analyse des lignes et de la date → vérification des paniers, composants, lots et disponibilités → réservation ou signalement d'un manque → préparation par les équipes → bon de livraison et expédition → confirmation et mise à jour des stocks. En parallèle dans la réalité, les prévisions, l'humidité et les niveaux de stock évoluent continuellement ; leur placement sur une seule ligne sert seulement à expliquer les dépendances, pas à imposer leur exécution après chaque commande.

### Quatre flux à considérer en parallèle

```text
Temps                 ───────────────────────────────────────────────────────────→
Commande client       réception → disponibilité/réservation → préparation → livraison
Prévision             prévision → projection → proposition d'achat → réception → révision
Humidité              observation météo → comparaison → issue → suivi / résolution
Stock réel            sortie / inventaire → risque de rupture → action → réception
```

Ces lignes sont simultanées : la réception d'un achat met à jour le stock partagé ; une alerte humidité peut conduire à une inspection puis à une correction de stock. Une proposition prévisionnelle et une alerte sur stock réel doivent tenir compte l'une de l'autre.

1. **Commande client / livraison.** Déclencheur : réception d'une commande et de ses lignes (`salesOrders.csv`, `salesOrderLines.csv`). Identifier le client, le lieu de livraison, les quantités et dates ; calculer le besoin en paniers et, si nécessaire, en composants à partir de `BOM.csv`. Consulter `productInventory.csv` et les réservations, éviter de compter plusieurs fois le même stock ; choisir les lots éligibles selon FEFO. Préparer les instructions pour les équipes, puis un bon de livraison et une expédition suivie (`salesShipments.csv`, `salesShipmentLines.csv`). Un manque ou un retard attendu doit être visible, pas une livraison prétendue complète. Les CSV d'expédition représentent des données d'expédition et leurs lignes ; ils ne prouvent pas qu'un document de bon de livraison existe déjà. Définir ultérieurement le contenu du document et le moment précis où il est émis. Aucune facturation.
2. **Approvisionnement prévisionnel.** Déclencheur : révision périodique des prévisions (`demandPlan.csv`) ou modification des commandes à venir. Par produit, lieu et horizon, rapprocher la demande prévue, le stock disponible, les réservations, les approvisionnements déjà commandés ou en transit, les dates de péremption, la nomenclature et les délais fournisseurs (`productSupplier.csv`). Détecter un déficit futur et proposer un achat ou une action au bon moment ; suivre la commande d'achat et la réception via `purchaseOrders.csv`, `purchaseOrderLines.csv`, `supplyShipments.csv`, `supplyShipmentLines.csv`. Une prévision peut inclure les commandes fermes : la convention reste à déterminer pour ne pas additionner deux fois la demande.
3. **Alerte humidité.** Déclencheur : nouvelle observation ou prévision météo extérieure pour le site. Récupérer l'humidité et, si nécessaire pour les règles envisagées, la température ; comparer aux seuils `humidityPolicies.csv` correspondant au lieu et à la plage de température. En cas de seuil dépassé, créer ou mettre à jour une issue SCO visible par Sam et suivre sa résolution. Les données météo extérieures indiquent un risque et ne sont pas une mesure de l'intérieur du hangar ; distinguer la source et la date, et le cas échéant des relevés intérieurs. Prévoir le comportement si la température ou la plage est absente, sans inventer de règle. Seuils et choix de plage restent à valider métier ; la sélection de plage et la création d'issue ne sont pas encore implémentées.
4. **Réapprovisionnement sur consommation réelle.** Déclencheur : sortie effective, réservation, inventaire corrigé ou surveillance périodique révélant un stock qui baisse plus vite que prévu. Par produit et lieu, comparer le stock disponible et sa vitesse de consommation aux seuils (`inventoryThresholds.csv`), à la demande à venir, aux réceptions en cours et au délai fournisseur. Signaler le risque de rupture avant la prochaine réception ; proposer un complément, une accélération ou une substitution si disponible. Réutiliser la même vue des approvisionnements en cours que le flux prévisionnel afin de ne pas proposer deux commandes pour le même besoin. Les réservations réduisent le disponible sans forcément constituer une sortie physique ; définir les événements qui modifient chaque quantité.

### Éléments communs et points à trancher

- Les quatre lignes partagent les mêmes référentiels, produits et lieux, un état de stock cohérent et des événements datés. L'humidité est un flux indépendant, mais une alerte peut déclencher une inspection ou une perte de stock, qui affecte ensuite les deux flux d'approvisionnement et les commandes.
- Le concours demande une API de prochain lot disponible qui exclut les lots périmés ou expirant dans les trois semaines, un KPI de ponctualité des fournisseurs, une alerte humidité alimentée par une source météo et une issue SCO, ainsi qu'un tableau de bord. Source : https://community.intersystems.com/post/intersystems-programming-contest-holiday-rush-supply-chain. La date de référence du jeu de données est le 11 décembre 2026 ; distinguer cette date métier de l'heure réelle du système pour les calculs.
- À discuter avant développement : commandes fermes comprises ou non dans la prévision ; durée d'horizon et seuil d'alerte ; source et périodicité météo ; température extérieure ou capteur intérieur ; réservation, déstockage et réception effectifs ; plage `[min,max[` et valeur à la frontière supérieure finale ; gestion des données absentes ; contenu et date d'émission du bon de livraison ; traitement des manques et substitutions ; droits et validation humaine avant commande fournisseur.
- La politique d'humidité existe dans `SC_Data.HumidityPolicy` avec `TemperatureMin`, `TemperatureMax`, `WarningPercent` et `CriticalPercent`. Le CSV utilise des plages de 5 °C et l'import les charge ; aucune logique de sélection de plage ni de création automatique d'issue n'a été validée ici.
