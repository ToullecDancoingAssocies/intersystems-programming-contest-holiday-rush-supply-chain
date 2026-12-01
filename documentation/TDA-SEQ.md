# Seq local avec Docker Compose

Seq fonctionne dans un conteneur indépendant, sur cet ordinateur. Le premier démarrage télécharge l'image officielle ; les événements et la configuration restent dans le volume Docker `seq-data`.

Le projet Compose s'appelle `holiday-rush-contest`. Le volume externe conserve son nom d'origine `intersystems-programming-contest-holiday-rush-supply-chain_seq-data` afin de préserver les données après le changement de nom. Sur une nouvelle installation, créer ce volume une fois avec :

```powershell
docker volume create intersystems-programming-contest-holiday-rush-supply-chain_seq-data
```

Depuis la racine du dépôt, démarrer Seq seul :

```powershell
docker compose -f TDA-seq.compose.yml up -d
```

Ouvrir http://localhost:15341. La configuration accepte la licence Seq (`ACCEPT_EULA: Y`) et désactive l'authentification au premier démarrage pour cet usage local. Aucun mot de passe n'est configuré : activer l'authentification sous **Settings > Users**. Le port publié n'est accessible que depuis l'ordinateur local, mais les autres conteneurs du même réseau peuvent aussi accéder à Seq.

Pour démarrer Seq et les services SCO dans le même réseau Compose :

```powershell
docker compose -f docker-compose.yml -f TDA-seq.compose.yml up -d
```

Depuis un conteneur du projet, l'adresse de Seq est `http://seq:80`. Depuis Windows, utiliser `http://localhost:15341`. Les applications doivent être configurées pour envoyer leurs journaux à Seq ; ce fichier ne configure pas la collecte des journaux SCO.

Pour contrôler ou arrêter Seq :

```powershell
docker compose -f TDA-seq.compose.yml ps
docker compose -f TDA-seq.compose.yml logs --tail 50 seq
docker compose -f TDA-seq.compose.yml stop seq
```

Ne pas supprimer le volume si les événements et la configuration doivent être conservés. Une seule instance Seq doit utiliser ce volume à la fois. L'image `latest` peut changer lors d'un téléchargement ultérieur : fixer une version après validation si une installation reproductible est nécessaire.
