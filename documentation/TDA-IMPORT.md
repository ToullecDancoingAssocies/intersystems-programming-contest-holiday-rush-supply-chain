# Préparation de l'import SCO

Le namespace prévu par le projet est `SC`. Vérifier sa présence et la correspondance des tables dans l'instance cible avant tout import. Les sources Python restent dans `src/`, monté en lecture seule sur `/opt/tda-python` et ajouté à `PYTHONPATH`. Sur l'instance examinée, `/usr/irissys/mgr/PYTHON` n'existait pas ; ce chemin n'est pas utilisé par le Compose actuel. Les noms de fichiers avec tirets se chargent par chemin via `importlib`.

Le Compose monte les CSV sur `/opt/tda-data`, le mapping sur `/opt/tda-models`, et place les journaux sous `/external/dur/tda-import-logs`. Après changement du Compose, le conteneur doit être recréé pour appliquer ces montages. Aucune importation ne s'exécute au démarrage.

Le mapping `models/TDA-import-mapping.json` est une proposition construite depuis les mappings du dépôt. Les sept tables `TDA` doivent exister avant utilisation : leurs définitions n'ont pas été déployées. Les relations SCO, les formats de dates et les types doivent être vérifiés ; la préparation SQL et la présence des colonnes ne garantissent pas la validité métier. `ImageUrl`, `Type` des commandes et deux métadonnées fournisseurs ne sont pas chargés : leurs attributs personnalisés ne sont pas confirmés et `ImageUrl` contient des valeurs `USD`.

En Python intégré, dans le namespace `SC`, charger le runner par chemin et exécuter uniquement la validation en lecture seule :

```python
from importlib.machinery import SourceFileLoader
runner = SourceFileLoader("tda_runner", "/opt/tda-python/TDA-ImportationRunner.py").load_module()
runner.validate()
```

La validation prépare des projections SQL pour toutes les tables et contrôle les en-têtes des 25 CSV. Elle ne modifie pas les données. Elle ne remplace pas l'examen du schéma, des relations et des transformations. `runner.run_file("products.csv")` lance un fichier, et `runner.run_all()` les chaîne. Chaque fichier utilise une transaction distincte : si un fichier échoue, les précédents restent intégrés. Le mode par défaut est UPSERT par `uid` ; les valeurs vides sont ignorées à l'insertion et à la mise à jour.

Les journaux contiennent des détails d'import et potentiellement des valeurs de données. Le moteur d'origine a été adapté pour les chemins Linux, UTF-8 et le déclenchement d'une erreur en cas de code SQL négatif. Le fichier `carriers.csv` a été importé via REST et ses huit lignes vérifiées dans IRIS le 2 décembre 2026 ; les autres fichiers restent à vérifier.
