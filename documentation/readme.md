# Accès et démarrage du projet

## Portail InterSystems IRIS

- Portail d'administration : [http://localhost:54774/csp/sys/UtilHome.csp](http://localhost:54774/csp/sys/UtilHome.csp)
- Namespace du Supply Chain Orchestrator : `SC`
- Pour VS Code : serveur web `localhost`, port `54774`, namespace `SC` et compte IRIS autorisé pour le développement. Les droits et l'accès de l'extension restent à tester.
- Connexion IRIS depuis la machine hôte : `localhost:1973` (port SuperServer).
- Connexion depuis un autre service du réseau Docker Compose : `sco:1972`.

## Commandes Docker

À exécuter depuis la racine du dépôt :

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail 50 sco
docker compose stop
```

SCO et la passerelle web démarrent ensemble ; la passerelle expose le portail. `docker compose stop` arrête les services sans supprimer leurs données.

Pour ouvrir le terminal IRIS dans le namespace `SC` :

```powershell
docker compose exec sco iris session IRIS -U SC
```

Dans le terminal IRIS, saisir `halt` pour quitter.

## Sources et données

- Les classes et futurs sources du back-end se trouvent dans `src/`.
- Le dossier local `src/` est monté en lecture seule dans le conteneur à `/opt/tda-python` et accessible au Python intégré à IRIS. Le lanceur autonome `irispython` utilise un chemin de recherche différent, à configurer séparément si nécessaire. Le conteneur doit être recréé après modification du montage.
- Les données du concours et les données fictives sont dans `data/` ; elles ne sont pas automatiquement chargées dans SCO. Le moteur d'intégration sera apporté séparément.
- Le répertoire durable de SCO se trouve dans `external/dur/` sur la machine hôte, monté sur `/external/dur` dans le conteneur. Après copie et vérification, l'ancien volume `crunchco-compass_sco-data-initialized` a été supprimé. Le volume antérieur partiellement initialisé `crunchco-compass_sco-data` a été conservé.

## Logi Report, optionnel

Le profil `reporting` est préparé mais nécessite une licence compatible et le pilote JDBC. Les instructions se trouvent dans [TDA-REPORTING.md](../reporting/TDA-REPORTING.md). Designer s'installe séparément avec son kit officiel.
