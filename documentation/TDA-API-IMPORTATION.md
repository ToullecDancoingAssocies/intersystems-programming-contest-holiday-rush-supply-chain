# API d'importation : contrat du POC

Le traitement des fichiers est préparé dans `src/TDA-ImportationService.py`.
La classe REST `TDA.JwtProbe` expose `GET /api/compass/v1/auth-check` et
`POST /api/compass/v1/importation`. Elle utilise le JWT natif d'IRIS et
contrôle le droit `TDA_API:USE` avant de traiter l'import.

## Authentification

Utiliser l'authentification JWT native d'une application REST InterSystems IRIS,
configurée dans le namespace `SC`, avec les comptes IRIS existants. La configuration
doit exiger l'authentification et limiter l'import aux utilisateurs autorisés.
IRIS fournit les points d'entrée `/login`, `/refresh`, `/logout` et `/revoke` ;
ils ne doivent pas être redéfinis dans la table des routes de la classe REST.
Le renouvellement retourne une nouvelle paire access/refresh et invalide l'ancienne.
Les chemins ci-dessous supposent une application REST `/api/compass/v1`.

La configuration de développement utilise la ressource privée `TDA_API`,
le namespace `SC`, l'authentification par mot de passe, un access token de
900 secondes et un refresh token de 86400 secondes. Un compte doit détenir
le privilège d'utilisation de `TDA_API` (ou le rôle `%All`) pour y accéder.
Le paramètre global IRIS `JWTIssuer`, précédemment vide, a été défini à
`TDA-Compass` ; l'algorithme existant `ES256` a été conservé. Ce paramètre
concerne l'ensemble de l'instance. Les réponses HTTP 401 observées sans jeton
ne prouvent pas à elles seules que la route JWT fonctionne. La connexion, le
renouvellement et l'accès à `auth-check` ont ensuite été vérifiés avec le compte TDA.

## Rejouer la configuration sur un autre poste

Récupérer le dépôt, démarrer Docker Desktop puis, dans le répertoire du projet :

```powershell
docker compose up -d --build sco webgateway
.\deploiement\TDA-SetupJwt.ps1 -WhatIf
.\deploiement\TDA-SetupJwt.ps1
```

Le script nécessite une instance `IRIS` démarrée, le namespace `SC` déjà présent
et le montage Compose `src` sur `/opt/tda-python`. Il charge et compile les classes
`TDA.JwtProbe` et `TDA.SetupJwt`, crée la ressource privée et l'application REST
si elles n'existent pas, et renseigne l'émetteur global uniquement s'il est vide.
Il conserve un émetteur existant et s'arrête si une application du même nom est
configurée différemment ou si la ressource a des droits publics. Les classes
portant ces deux noms sont recompilées à partir des fichiers du dépôt.

Le script ne crée pas de compte et n'attribue pas de rôle : le compte utilisé sur
l'autre instance doit avoir accès à `TDA_API`. Le dossier `external/` est exclu
de Git : les données durables, les utilisateurs et autres configurations de
l'instance de ce poste ne sont pas transférés par le dépôt. La procédure
ne crée ni les tables SCO supplémentaires ni les données importées.

- `POST /api/compass/v1/login` : identifiants IRIS dans le JSON (`user`, `password`).
- `POST /api/compass/v1/refresh` : JSON avec `refresh_token` et `grant_type` valant `refresh_token`.
- Les requêtes d'import utilisent `Authorization: Bearer <access_token>`.

Ne pas enregistrer d'identifiants ou de jetons dans le dépôt. Utiliser HTTPS si
les échanges quittent le poste local.

## Import d'un CSV

`POST /api/compass/v1/importation` avec `Content-Type: application/json` :

```json
{
  "filename": "products.csv",
  "csv": "ID,Name\nP001,Chocolat\n"
}
```

Une requête transporte un CSV complet. `filename` sélectionne une entrée connue du
mapping ; il ne doit jamais être utilisé directement comme chemin sur le disque.
Le contenu doit être validé avant traitement, notamment le nom, les en-têtes et
la taille. Limite du corps JSON : 5 Mio (réponse 413 au-delà), à
vérifier avec les limites effectives du serveur web et à adapter aux fichiers.

Une requête valide lance réellement l'import dans le namespace configuré.

Les fichiers reçus sont à déposer sous `/external/dur/tda-import/incoming`, puis
à déplacer sous `/external/dur/tda-import/archived` en cas de succès ou
`/external/dur/tda-import/error` en cas d'échec. `./external` étant monté dans
`/external`, ces répertoires correspondent à `external/dur/tda-import/` dans le
dépôt sur le poste. Utiliser un identifiant unique pour éviter les collisions et
ne pas exposer les données ou les jetons dans la réponse HTTP.

Le mapping et les tables cibles doivent correspondre aux données importées.
Un échec de déplacement après validation en base doit être distingué d'un échec
de la transaction, afin d'éviter une réintégration par erreur.
Le service retourne un identifiant unique ; si l'archivage échoue après retour
du moteur, il signale un résultat distinct et conserve le fichier dans `incoming`.
Une erreur pendant le commit peut nécessiter un contrôle manuel de la base avant
une nouvelle tentative : le résultat de la transaction peut être incertain.

Référence : https://docs.intersystems.com/supplychain20241/csp/docbook/DocBook.UI.Page.cls?KEY=ROARS_iam_jwt

## Swagger et tests

Pour démarrer Swagger UI après les services existants :

```powershell
docker compose --profile swagger up -d --no-deps swagger
```

Ouvrir http://localhost:8085/. Le conteneur Swagger sert la spécification
`models/TDA-openapi.json` et relaie `/api/` vers la Web Gateway : le navigateur
reste ainsi sur la même origine. Le port Swagger est limité à la machine locale.
Dans Swagger, appeler `/login`, puis cliquer sur **Authorize** et saisir la valeur
de `access_token`. Ne jamais committer ces jetons.

Pour lancer tous les tests REST d'intégration (JWT puis les 25 imports), depuis
la racine du dépôt :

```powershell
python tests/TDA-TestAllIntegration.py
```

Cette commande effectue de vrais imports qui modifient la base, et s'arrête au
premier échec. Elle utilise le compte de démonstration `TDA` / `TDA` par défaut ;
`TDA_TEST_USER`, `TDA_TEST_PASSWORD` et `TDA_TEST_BASE_URL` permettent de changer
la cible et le compte. Les tables et leurs dépendances doivent être disponibles :
les référentiels sont importés avant les tables qui les utilisent.
Pour afficher les tests prévus sans envoyer de requête :

```powershell
python tests/TDA-TestAllIntegration.py --list
```

Pour charger uniquement le référentiel d'unités et les CSV des localisations,
produits, fournisseurs, clients et transporteurs :

```powershell
python tests/TDA-TestReferenceData.py
```

Ce lanceur initialise les unités par SQL, puis appelle les cinq tests REST
existants, et s'arrête au premier échec. Il écrit réellement dans IRIS. Docker,
le conteneur IRIS et l'API REST doivent être disponibles. Ajouter `--list` pour
voir les tests sans les exécuter.

Pour vider les 25 tables correspondant aux CSV importés et vérifier leur contenu :

```powershell
python tests/TDA-TestDeleteImportedData.py
```

Attention : ce test supprime toutes les lignes de ces tables dans `SC`, y compris
les lignes qui ne proviennent pas des tests. Il utilise une transaction et
annule les suppressions si une suppression ou une vérification échoue. Le
référentiel `SC_Data.UnitOfMeasure` est conservé. Docker et le conteneur IRIS
doivent être accessibles. Si d'autres tables référencent les données à supprimer,
une contrainte peut empêcher le nettoyage.
Après validation des suppressions en base, le test supprime les fichiers directement
présents dans `external/dur/tda-import-logs` et vérifie qu'il n'en reste aucun.
Les sous-dossiers sont conservés. Si le nettoyage des fichiers échoue, les
suppression déjà validée en base ne peut pas être annulée par IRIS.

`tests/TDA-TestCsvImportation.py` contient un test d'intégration REST
distinct pour chacun des 25 CSV. Pour les exécuter, après préparation des tables
nécessaires :

```powershell
python tests/TDA-TestCsvImportation.py -f CsvRestImportTests
```

Les tests se connectent avec le compte de démonstration `TDA` / `TDA`, vérifient
le namespace `SC`, puis envoient les fichiers à l'API ; `-f` arrête la suite au
premier échec. Pour un seul fichier, remplacer `CsvRestImportTests` par exemple
par `CsvRestImportTests.test_05_carriers`. Ces tests modifient réellement la base,
ne sont pas annulés automatiquement et contrôlent la réponse REST, pas encore
le contenu SQL. L'ordre tient compte des dépendances entre les fichiers connus.

Pour tester le cycle JWT complet avec une **nouvelle session de test**, le compte
de démonstration `TDA` / `TDA` est utilisé par défaut :

```powershell
$env:TDA_TEST_REST = '1'
$env:TDA_TEST_JWT_LOGIN = '1'
try {
    python tests/TDA-TestRestImportation.py JwtRestTests
} finally {
    Remove-Item Env:TDA_TEST_JWT_LOGIN -ErrorAction SilentlyContinue
}
```

Le test contrôle la connexion, l'accès avec le jeton émis, le renouvellement,
l'accès avec le nouveau jeton et le rejet de l'ancien refresh token. Il vérifie
aussi le rejet de jetons et d'identifiants invalides. Le renouvellement invalide
le refresh token de cette nouvelle session ; il n'utilise pas celui de `$jetons`.
Le compte doit exister dans IRIS et avoir les droits nécessaires : le script
de configuration JWT ne le crée pas. Pour utiliser un autre compte, définir
`TDA_TEST_USER` et `TDA_TEST_PASSWORD` dans l'environnement. Ces tests vérifient
le service JWT natif d'IRIS par des appels REST réels.

Le fichier `humidityPolicies.csv` cible une table d'extension dont la
présence et le mapping doivent être vérifiés. Ses plages de température par pas
de 5 °C vont de 0 à 30 °C ; elles sont interprétées borne inférieure incluse
et borne supérieure exclue. Les seuils de 70 % et 80 % sont des paramètres de
démonstration identiques pour chaque plage, à valider selon les produits stockés.
Le choix de la règle en fonction de la température reste à implémenter.
L'identifiant de la règle initiale est conservé pour que l'UPSERT mette à jour
cette ligne lors du prochain import.
Avec `-f`, la suite s'arrête au premier échec. **Ces appels écrivent réellement dans SC** : ils
ne constituent pas une base de test isolée et ne sont pas annulés en fin de test.
L'ordre fixe ne respecte pas nécessairement les dépendances entre tables ;
un échec peut donc imposer de charger les référentiels avant les tables liées.
Le statut HTTP et l'identifiant d'import ne remplacent pas une vérification SQL
du contenu des tables. Le test ne prouve pas encore les nombres de lignes insérées.
Ne pas relancer automatiquement après une erreur de commit ou d'archivage.
# Journal des appels API

Les routes applicatives `auth-check`, `importation` et `SEEKDATA` envoient un
événement à Seq
(`http://localhost:15341/`). Le nom DNS interne par défaut est
`http://holiday-rush-seq-log:80` ; `TDA_SEQ_URL` permet de le modifier. Si Seq
est injoignable ou refuse l'événement, l'appel reste traité et un diagnostic de
connexion est écrit dans `external/dur/tda-import-logs/seq-unavailable.log`.
Ce diagnostic ne contient pas l'événement et celui-ci n'est pas renvoyé ensuite.
Pour un import, seul le nom du fichier est journalisé, avec le code HTTP,
`IntegrationStatus`, `Table` et `RecordCount`. Ce compteur désigne les lignes
CSV traitées dans une transaction validée, y compris les mises à jour ; un
rollback est signalé avec zéro ligne. Une erreur d'archivage après validation
est distinguée par `imported_archive_failed`. Si la table ou le nombre ne sont
pas connus (par exemple rejet avant traitement), ils valent `null`.
Le niveau Seq est `Error` pour une réponse HTTP d'échec (400 ou plus) ou une
intégration en échec, et `Information` pour une intégration réussie.
Le niveau `Warning` est réservé aux échecs sans conséquence et aux paramètres
incohérents mais non critiques ; aucune situation de ce type n'est encore
identifiée par les points d'entrée actuels.
Les routes JWT natives et les requêtes refusées avant le dispatch applicatif ne
passent pas par ce journal. Les journaux détaillés d'import existants restent
distincts et peuvent contenir des valeurs de lignes.



## IRIS production integration

The active SC demonstrator routes `POST /api/compass/v1/importation` through `TDA.ImportService` and the queued `TDA.ImportOperation`, which invokes the existing Python importer. Authentication, the 5 MiB limit, transactional import and file archive/error behavior remain in effect. The installer `deploiement/TDA-ConfigureImportProduction.ps1` compiles the components, checks that the expected SCO production is active and has no unrelated pending updates, adds the components, updates it without forcing job termination, checks the service and enables routing. Replaying it succeeded locally. Run this installer on a new deployment; before activation the route uses the legacy direct Python path. Once production mode is enabled, an unavailable service returns 503 rather than silently switching paths.

`tests/TDA-TestImportProductionRest.py` imported a uniquely named fictional carrier through REST, verified a new `Ens.MessageHeader` for the operation and checked the SCO carrier row. It leaves the test carrier and production messages in the local database. `tests/TDA-TestImportProduction.py` and `tests/TDA-TestImportInstaller.py` use an isolated USER production and never stop the active SCO production. Production message retention includes the import payload; configure retention and access controls appropriately for the deployment. Unknown outcome after a timeout still requires checking the production message and import result before retrying.
