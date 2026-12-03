# Livraison, GitHub et CI/CD

## ZIP Python portable

Le workflow « Python desktop » teste et publie le ZIP versionné en artefact d’exécution. L’archive contient les sources nécessaires, le bundle Word local construit avec le verrou npm, le verrou de production Python, le guide Windows et les commandes Install/Start. Elle ne contient pas les roues, l’environnement virtuel, les fixtures ou les réglages locaux. Le poste doit disposer de Python 3.11 x64 et d’un accès approuvé à l’index des roues. Le workflow installe et démarre depuis une copie extraite, sans variable de configuration obligatoire, et vérifie aussi les chemins de détection alternatifs et les échecs de l’installateur. Les workflows des prototypes PWA et WPF sont conservés.

## Flux
1. Cadrer critères, non-objectifs, données, architecture et risques ; découper si utile en lots testables et fusionnables indépendamment.
2. Lire l'état actuel de main et PR ouvertes. Créer branche courte depuis base à jour. Éviter collisions entre lots parallèles ; coordonner fichiers communs.
3. Implémenter code + tests + doc ; commits lisibles. Exécuter contrôles accessibles localement, ouvrir PR avec critères et preuves. Ne pas commiter secrets, artefacts ou données réelles.
4. Contrôler tous les checks requis sur le SHA HEAD actuel, et non le vert d'un ancien commit. Si checks absents/en cours/échoués, lire logs, corriger et relancer. Aucun contournement, aucun faux vert.
5. Après vert, relire diff complet (métier, dépendances, tests, UX, sécurité, performance, documentation). Toute modification invalide le vert précédent : retour au point 4. Vérifier conflits et revue requise ; ne pas se substituer à une approbation indépendante obligatoire.
6. Fusion autorisée pour les réalisations demandées après validation complète ; mode squash par défaut si accepté par le dépôt, sinon politique GitHub. Vérifier HEAD avant fusion, statut réellement merged et, si demandé, déploiement + smoke test. Aucun push direct main. Les migrations destructives, coûts, exposition de données et changements hors périmètre nécessitent accord spécifique.

## Pipeline cible
PR : checkout, Node fixé, npm ci, format/lint, typecheck, discovery, architecture, tests et couverture, build, Storybook si UI, E2E Chromium/WebKit et sécurité. Publier rapports, traces et captures même si échec (sans données sensibles). Préférer réutiliser les résultats de tests plutôt que trois exécutions identiques. Jobs/checks nommés de façon stable ; aucune étape obligatoire `continue-on-error`. Rejouer sur main si nécessaire ; déploiement uniquement sur main validée, artefact buildé et versionné, environnement protégé si requis. Aucun commit de badge automatique sur main : publier métriques en artefact ou service approuvé.

Configurer protection/ruleset main : PR obligatoire, checks requis, branche à jour ou merge queue selon concurrence, interdiction force push/suppression, permissions minimales. Si droits admin absents, documenter configuration manuelle et ne pas simuler l'activation. Éviter les workflows ignorés par filtre de chemins lorsqu'un check est requis. Distinguer statut CI PR et statut de déploiement.

## Definition of Ready / Done
Ready : objectif, critères vérifiables, non-objectifs, données et dépendances connus ou hypothèses documentées. Done : critères prouvés, tests adaptés, docs, CI verte SHA actuel, relecture complète, fusion confirmée, déploiement si demandé. Blocage = état réel indiqué ; pas de promesse de surveillance en arrière-plan. Déploiement : version visible/commit, smoke test, procédure de rollback (migrations compatibles ou restauration explicitement planifiée).

## Publication des mises à jour desktop

Le workflow Python desktop publie sur les pushes main réussis une release stable
`desktop-build-<run_number>` avec le ZIP déjà testé. Les PR ne publient rien.
Le numéro de build monotone distingue les livraisons même lorsque la version produit
reste identique. Pour chaque évolution visible du desktop, incrémenter la version
dans `desktop/python/pyproject.toml` et rédiger les nouveautés dans
`desktop/python/releases/<version>.md`. Rédiger ces notes en français et en texte
lisible dans l’application. Le workflow les publie sur GitHub sous le titre qui
combine la version et le numéro de build. À défaut de fichier, GitHub génère
les notes à partir des changements du dépôt.
La release reste en brouillon jusqu’au dépôt du ZIP et du manifeste statique
`update.json`, construit à partir du ZIP validé et des notes de release.
Le client lit le manifeste via `/releases/latest/download/update.json`, sans quota REST.
Le téléchargement est vérifié avec le digest SHA-256 calculé en CI ; ce digest ne constitue pas une signature indépendante du compte de
publication. Voir [ADR mise à jour](adr/0010-desktop-updates.md).
