# intersystems-programming-contest-holiday-rush-supply-chain

Projet du concours InterSystems « Holiday Rush: Supply Chain », basé sur
InterSystems IRIS et Supply Chain Orchestrator (SCO). Le namespace utilisé est
`SC`.

Les instructions de démarrage et d'accès sont dans
[documentation/readme.md](documentation/readme.md).

## Sam's local interface

The React interface can be started with `powershell -ExecutionPolicy Bypass -File deploiement/TDA-StartFrontend.ps1` after the IRIS stack is running. Open `http://127.0.0.1:8095/`. Setup, alert behavior and current limitations are documented in [the frontend guide](documentation/TDA-frontend.md).

## Chemin d'une requête HTTP

Une requête envoyée depuis PowerShell ou un navigateur, par exemple vers
`http://localhost:54774/api/compass/v1/auth-check`, suit ce trajet :

```text
Windows : client HTTP (PowerShell, navigateur, futur front React)
    |
    | HTTP vers localhost:54774
    v
Docker : port publié 54774 sur Windows -> port 80 du conteneur
    |
    v
holiday-rush-webgateway : Apache écoute sur le port 80
    |
    | Apache charge le module InterSystems csp_module_sa (CSPa24.so)
    | CSP.conf active la Web Gateway pour le chemin demandé
    v
Web Gateway : CSP.ini désigne le serveur IRIS sco:1972
    |
    | réseau Docker Compose, port 1972
    v
holiday-rush-iris-serveur : instance IRIS, namespace SC
    |
    v
Application REST /api/compass/v1 -> classe de dispatch TDA.JwtProbe
```

La réponse revient par le chemin inverse. `auth-check` et la route POST
`importation` utilisent l'application REST protégée par le JWT natif d'IRIS.
L'import modifie réellement la base ; voir [la documentation d'importation](documentation/TDA-API-IMPORTATION.md).

La configuration Apache [webgateway/CSP.conf](webgateway/CSP.conf) contient :

```apache
<Location />
    CSP On
</Location>
```

Elle demande à Apache de confier les requêtes des URL concernées à la Web
Gateway. Celle-ci utilise ensuite [webgateway/CSP.ini](webgateway/CSP.ini)
pour joindre le serveur `sco` sur le port Superserver `1972`. C'est l'analogue
du raccordement entre IIS et la Gateway sur Windows ; ce mécanisme n'est pas
propre à Docker.

Le Compose publie aussi `1973:1972` pour les connexions directes à IRIS depuis
Windows (`localhost:1973`). Ce port `1973` n'est pas traversé par la requête
HTTP ci-dessus : la Gateway contacte `sco:1972` sur le réseau Docker.

## Authentification et jetons JWT

Les jetons sont **gérés nativement par IRIS**, et non par le code Python ou par
Apache. IRIS authentifie un compte, émet les jetons et vérifie l'access token
présenté sur les routes protégées. La Web Gateway transmet les requêtes à IRIS.

L'application REST `/api/compass/v1` est configurée dans IRIS avec :

| Paramètre | Configuration du projet |
|---|---|
| Namespace | `SC` |
| Classe de dispatch | `TDA.JwtProbe` |
| Authentification | Mot de passe et JWT natif activé |
| Ressource privée | `TDA_API` ; l'utilisateur doit avoir le droit `USE` |
| Durée de l'access token | 900 secondes (15 minutes) |
| Durée du refresh token | 86 400 secondes (24 heures) |
| Émetteur JWT | Paramètre global `JWTIssuer` d'IRIS ; `TDA-Compass` s'il était vide |

Les durées indiquées sont celles appliquées **à la création** de l'application.
Le script ne modifie pas une application existante compatible ; ses durées
effectives peuvent donc être différentes. L'émetteur est commun à l'instance :
le script conserve toute valeur déjà configurée. Il ne change pas l'algorithme
de signature existant.

### Configurer IRIS sur un poste

Après avoir récupéré le dépôt, démarré Docker Desktop et vérifié que le namespace
`SC` existe, exécuter depuis la racine du projet :

```powershell
docker compose up -d --build sco webgateway
.\deploiement\TDA-SetupJwt.ps1 -WhatIf
.\deploiement\TDA-SetupJwt.ps1
```

Le script charge et compile `TDA.JwtProbe` et `TDA.SetupJwt`, crée si nécessaire
la ressource privée `TDA_API` et l'application REST, puis renseigne `JWTIssuer`
s'il est vide. Il s'arrête si l'application existante présente une configuration
incompatible ou si la ressource possède des droits publics. Il **ne crée pas
d'utilisateur** et n'attribue pas de droits : il faut utiliser un compte IRIS
existant autorisé à accéder à `SC` et à `TDA_API`. Le dossier `external/` n'étant
pas versionné, ces comptes et leurs droits doivent être disponibles sur le poste
où la configuration est rejouée.

### Utiliser les jetons

Les routes de connexion et de renouvellement sont fournies par IRIS :

- `POST /api/compass/v1/login` reçoit un JSON avec `user` et `password`, et
  retourne notamment `access_token` et `refresh_token`.
- Les appels protégés envoient `Authorization: Bearer <access_token>`.
- `POST /api/compass/v1/refresh` reçoit un JSON avec `grant_type` égal à
  `refresh_token` et le champ `refresh_token` contenant le jeton de renouvellement.
  Il retourne une nouvelle paire et invalide l'ancien refresh token.

Ne pas enregistrer d'identifiants ni de jetons dans Git, et utiliser HTTPS si
les échanges quittent le poste local. Les commandes de test et les détails de
l'API sont dans [la documentation d'importation](documentation/TDA-API-IMPORTATION.md).

## Dossiers partagés avec le conteneur IRIS

Le fichier [docker-compose.yml](docker-compose.yml) définit les *bind mounts*
suivants. Le chemin de gauche est relatif à la racine du dépôt sur Windows ; le
chemin de droite est celui visible dans `holiday-rush-iris-serveur`.

| Dossier du poste | Chemin dans le conteneur | Accès du conteneur | Rôle |
|---|---|---|---|
| `./src` | `/opt/tda-python` | Lecture seule | Sources Python et classes du projet |
| `./data` | `/opt/tda-data` | Lecture seule | Fichiers CSV du projet |
| `./models` | `/opt/tda-models` | Lecture seule | Modèles et mapping d'import |
| `./external` | `/external` | Lecture et écriture | Données durables et journaux IRIS |

`PYTHONPATH=/opt/tda-python` indique au Python intégré où chercher les modules.
Le montage, lui, rend les fichiers locaux visibles à cet emplacement. Une
modification enregistrée dans `src` sur Windows est visible dans le conteneur ;
un module déjà chargé peut toutefois nécessiter une nouvelle session ou un
rechargement.

Dans la configuration prévue pour l'import, `incoming`, `archived` et `error`
seront sous `external/dur/tda-import/` sur le poste, et sous
`/external/dur/tda-import/` dans le conteneur. Ces dossiers sont créés au premier
traitement et peuvent donc ne pas encore exister. `external/` est exclu de Git : son contenu ne sera
pas transféré avec le dépôt.

Les dossiers locaux se consultent dans l'Explorateur Windows. Pour parcourir
l'ensemble des fichiers Linux du conteneur, ouvrir Docker Desktop, choisir le
conteneur dans **Containers**, puis l'onglet **Files**. Les données internes au
conteneur qui ne sont pas sur un montage ou un volume ne sont pas garanties après
sa recréation.
