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

L'import réel est désactivé par défaut : la variable serveur
`TDA_IMPORT_SCHEMA_REVIEWED` doit valoir `1` après validation du schéma et du
mapping. Sinon, une requête JSON valide reçoit HTTP 503 sans import. Pour une
session PowerShell de développement où cette validation a été effectuée :

```powershell
$env:TDA_IMPORT_SCHEMA_REVIEWED = '1'
docker compose up -d sco
```

Compose doit recréer le conteneur pour appliquer un changement d'environnement.
Le client ne peut pas activer l'import par le corps JSON. Une nouvelle session
PowerShell ne conserve pas automatiquement cette variable.

Les fichiers reçus sont à déposer sous `/external/dur/tda-import/incoming`, puis
à déplacer sous `/external/dur/tda-import/archived` en cas de succès ou
`/external/dur/tda-import/error` en cas d'échec. `./external` étant monté dans
`/external`, ces répertoires correspondent à `external/dur/tda-import/` dans le
dépôt sur le poste. Utiliser un identifiant unique pour éviter les collisions et
ne pas exposer les données ou les jetons dans la réponse HTTP.

Le mapping et les tables cibles doivent être validés avant d'activer l'import.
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
de `access_token`. Ne jamais committer ces jetons. L'authentification n'active pas
le verrou d'import.

Les tests Python isolés ne chargent pas IRIS :

```powershell
Get-ChildItem tests -Filter 'TDA-Test*.py' | ForEach-Object { python $_.FullName }
```

Les tests REST sont des tests d'intégration, pas des tests unitaires. Dans la
session PowerShell contenant le jeton obtenu par `/login` :

```powershell
$env:TDA_TEST_ACCESS_TOKEN = $jetons.access_token
$env:TDA_TEST_REST = '1'
python tests/TDA-TestRestImportation.py
```

Ces contrôles vérifient l'authentification et le rejet d'un JSON incomplet sans
charger de données. Le jeton expire : se reconnecter si nécessaire. Pour tester
ensuite un seul fichier, après validation du schéma et activation du verrou :

```powershell
$env:TDA_TEST_FILENAME = 'humidityPolicies.csv'
$env:TDA_TEST_IMPORT = '1'
python tests/TDA-TestRestImportation.py
Remove-Item Env:TDA_TEST_IMPORT
Remove-Item Env:TDA_TEST_FILENAME
```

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
le service JWT natif d'IRIS : ce sont des tests d'intégration REST, tandis que les
tests unitaires simulent les réponses HTTP et ne valident pas la cryptographie JWT.

Ce fichier est le plus petit (79 octets) mais sa table est une extension dont
la présence et le mapping doivent être vérifiés. Sans `TDA_TEST_FILENAME`, le
test tente tous les CSV référencés par le mapping, du plus petit au plus grand,
et s'arrête au premier échec. **Ces appels écrivent réellement dans SC** : ils
ne constituent pas une base de test isolée et ne sont pas annulés en fin de test.
L'ordre par taille ne respecte pas nécessairement les dépendances entre tables ;
un échec peut donc imposer de charger les référentiels avant les tables liées.
Le statut HTTP et l'identifiant d'import ne remplacent pas une vérification SQL
du contenu des tables. Le test ne prouve pas encore les nombres de lignes insérées.
Ne pas relancer automatiquement après une erreur de commit ou d'archivage.
