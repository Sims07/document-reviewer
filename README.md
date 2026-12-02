# Software Engineering Starter Kit — v1.0

Référentiel générique de génie logiciel assisté par IA, extrait de Companion Correcteur Devoir. Il contient des contrats documentaires et un prompt d'initialisation, pas une application compilable. Aucun code métier, donnée utilisateur, identifiant secret ou configuration d'endpoint de Companion n'est embarqué.

## Utilisation
1. Créer un dépôt GitHub distinct (privé par défaut si les données ou besoins le justifient), avec un README initial pour disposer d'une branche principale et permettre une PR d'amorçage.
2. Créer un projet ChatGPT distinct ; copier le contenu de `INSTRUCTIONS_CHATGPT.md` dans ses instructions. Indiquer l'URL GitHub du nouveau dépôt et le besoin métier. Ajouter les documents au projet ChatGPT si utile, mais le GitHub reste la source de vérité.
3. Déposer les fichiers `AGENTS.md`, `docs/`, `.github/pull_request_template.md` via une branche et une PR. Adapter `docs/PROJECT.md`. Utiliser le présent README comme guide d'amorçage, pas comme README définitif du produit. Le fichier d'instructions ChatGPT peut aussi être versionné, pour maintenir la cohérence.
4. Envoyer `BOOTSTRAP.md` à Work, avec le dépôt et le besoin. Il décrit les lots d'initialisation à exécuter. Ne pas développer des fonctionnalités métier avant la mise en place des garde-fous applicables.
5. Faire évoluer les standards via PR/ADR ; chaque produit peut choisir son profil technique sans copier la logique métier des autres.

## Contenu
- `INSTRUCTIONS_CHATGPT.md` : instructions à copier dans le projet ChatGPT.
- `AGENTS.md` : contrat opérationnel lu avant chaque modification.
- `docs/PROJECT.md` : cadrage à compléter.
- `docs/ARCHITECTURE.md` : DDD, hexagonal, frontières contrôlées.
- `docs/TECH_STACK.md` : profil web, dépendances reproductibles, options PWA/local-first.
- `docs/QUALITY_AND_TESTING.md` : code, pyramide, discovery, couverture.
- `docs/DESIGN_SYSTEM.md` : tokens, Storybook, UX asynchrone, accessibilité.
- `docs/SECURITY_AND_OBSERVABILITY.md` : données, sécurité, résilience, IA optionnelle.
- `docs/DELIVERY.md` : PR, CI, revue, fusion, déploiement.
- `docs/adr/0000-template.md` : modèle de décision.
- `.github/pull_request_template.md` : checklist PR.
- `BOOTSTRAP.md` : prompt initial pour transformer les contrats en contrôles exécutables.
- `SOURCE_AND_DECISIONS.md` : provenance et améliorations proposées.

## État
Version documentaire initiale. Aucun workflow CI exécutable ni projet npm n'a été généré ; aucun test applicatif n'a été exécuté. L'amorçage doit produire ces éléments, avec versions compatibles et tests réellement verts. Ce kit n'a pas été poussé vers un dépôt GitHub : le dépôt de destination reste à désigner.
