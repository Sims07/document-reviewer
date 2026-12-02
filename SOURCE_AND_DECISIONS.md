# Provenance et choix du référentiel v1.0

Extraction le 2 décembre 2026 à partir de la branche `main` de [Sims07/Companion-Correcteur-Devoir](https://github.com/Sims07/Companion-Correcteur-Devoir). HEAD observé lors de la consultation : `6ed00a6bc1e2209b3fffa06038d0e7c5347a1a4e`. Lecture ciblée des fichiers via GitHub ; pas d'audit exhaustif de toutes les lignes ni exécution de la CI de Companion.

## Éléments directement repris (généralisés)
- [AGENTS.md](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/AGENTS.md) : livraison, design system, contrat asynchrone complet.
- [Architecture](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/docs/architecture.md) : hexagonal, DDD, API publiques, composition root.
- [Contribution et tests](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/docs/CONTRIBUTING_AI_AND_TESTING.md) : pyramide, discovery, contrôle CI sur HEAD, distinction tests fonctionnels/architecture.
- [Design System](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/docs/design-system.md) : tokens, stories, thème maîtrisé, accessibilité.
- [Package](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/package.json), [TypeScript](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/tsconfig.json), [CI](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/.github/workflows/tests.yml), [Playwright](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/playwright.config.ts) : stack et contrôles.
- [Tests d'architecture](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/tests/architecture.test.ts) : règles de dépendance.
- [PWA](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/docs/pwa.md), [régression visuelle](https://github.com/Sims07/Companion-Correcteur-Devoir/blob/main/docs/visual-regression.md) : isolation, stockage, cache, navigateurs et preuves visuelles.

## Améliorations proposées — pas des acquis vérifiés
| Observation dans Companion | Choix pour le nouveau kit |
|---|---|
| Plusieurs dépendances `latest`, pas de lockfile visible dans le listing racine, `npm install` en CI | Version Node/dépendances maîtrisées, lockfile, `npm ci` |
| Pas de script lint/format dans package.json lu | Ajouter ESLint et Prettier au profil web |
| Tests d'architecture consultés utilisant notamment listes de fichiers et regex | Contrôle exhaustif AST/graphe, tests négatifs et détection cycles |
| Workflow tests avec permissions contents: write et commit de badge sur main | PR en lecture, déploiement séparé, rapports sans push direct |
| Couverture globale et cœur déjà mesurée | Proposer des seuils explicites de démarrage (90/85 cœur et 80/70 global lignes/branches) à confirmer et à encoder réellement |
| Guide de contribution exigeant une instruction explicite avant fusion, mais consigne utilisateur du projet autorisant la fusion après CI/relecture | Autorisation de fusion explicitée pour les réalisations demandées, sans bypass ni fusion de PR hors périmètre |
| Thème Atelier et métier enseignant spécifiques | Garder les conventions de conception, pas leur identité visuelle ni leur domaine |

Les choix additionnels (monolithe modulaire par défaut, Testing Library, seuils de couverture, WCAG 2.2 AA comme objectif, CI à privilège minimal, modèle ADR, contrôle de sécurité) sont des recommandations pour les futurs projets, pas des affirmations que Companion les applique tous. Le profil web n'impose ni PWA, IA, IndexedDB, Pages, backend ni architecture distribuée. Les versions précises et la configuration exécutable sont à établir au premier lot.
