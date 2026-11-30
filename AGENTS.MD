# Objectif du dépôt

L'objectif de ce dépôt est de développer l'application pour le concours InterSystems « Holiday Rush: Supply Chain » :

https://community.intersystems.com/post/intersystems-programming-contest-holiday-rush-supply-chain

Tous les documents PDF de ce dépôt doivent être rédigés en anglais.

## Choix techniques et reprise

- Développer l'application en Python avec InterSystems IRIS et son intégration Python. Ne pas utiliser Flask.
- Placer les nouveaux fichiers sources de l'application dans `src/`. La priorité actuelle est le back-end ; aucun front-end n'est demandé pour le moment.
- Prévoir les fichiers Python dans le répertoire `MGR/PYTHON` d'InterSystems ; vérifier le chemin et le mode de déploiement de l'instance avant toute installation.
- L'utilisateur apportera son moteur d'intégration lundi soir. Ne pas créer, modifier ou exécuter de mécanisme de chargement des données dans la base avant son apport et ses instructions.
- Préfixer tous les nouveaux fichiers du projet par `TDA-`, selon le format `TDA-FileName`. Cette convention ne renomme pas automatiquement les fichiers existants ; conserver `AGENTS.MD` sous son nom reconnu.
- Tous les fichiers sources, notamment les fichiers `.py`, `.cls` et `.int`, doivent également porter le préfixe `TDA-`.
- Les données du concours et les données fictives enrichies se trouvent dans `data/`. Les correspondances SCO, les propriétés d'import, les KPI candidats, les routes REST et les cas d'usage de Sam se trouvent dans `models/`.
- Les routes marquées `PLANNED` et les KPI candidats décrivent des fonctionnalités à développer ou configurer ; ils ne sont pas nécessairement implémentés. Le mapping d'import doit encore être complété et validé avant utilisation.
- L'instance SCO canonique utilisée pour examiner les propriétés est distincte de celle du dépôt. Ne pas présumer qu'elle est disponible ou modifier ses données sans instruction.
