# Stack technique de référence — profil Web

## Stack desktop adoptée

Python 3.11 x64 (CI 3.11.9), PySide6 6.12.1, Qt Widgets, WebEngine et Qt PDF. Le lecteur DOCX riche réutilise docx-preview 0.3.6 (bundle Vite construit en CI, profil WebEngine local sans réseau). L’export Word COM facultatif utilise pywin32 sous Windows. SQLite assure la persistance locale des remarques ; openpyxl génère les FDL hors Excel. Ruff, mypy strict, pytest, pytest-qt, coverage et pip-audit servent à la validation. Les fichiers `requirements*.lock` épinglent les dépendances directes et transitives par version et empreinte. Les commandes de régénération figurent dans les en-têtes des verrous.

## Profil historique Web

Choix privilégié pour application web interactive ; ne pas l'imposer si le besoin est différent. Les versions exactes sont choisies et testées lors de l'initialisation, pas devinées ou reprises aveuglément d'un autre dépôt.

| Besoin | Choix de référence |
|---|---|
| Langage | TypeScript strict, ES cible adaptée |
| UI | React, composants fonctionnels, état au bon niveau |
| Build | Vite, scripts npm |
| Styles | CSS, tokens sémantiques et composants partagés |
| Catalogue UI | Storybook + addon a11y |
| Tests | Vitest + environnement DOM si nécessaire ; Testing Library pour interactions ; Playwright Chromium/WebKit |
| Qualité | ESLint + règles TypeScript/React pertinentes, Prettier, contrôles d'architecture |
| CI/CD | GitHub Actions, checks requis et artefacts |
| Déploiement statique | GitHub Pages si compatible avec sécurité et besoins serveur |
| Stockage local optionnel | IndexedDB derrière un port, fake-indexeddb pour tests |
| PWA optionnelle | Manifeste, service worker et tests de cache/upgrade |
| IA optionnelle | Port fournisseur, adaptateurs interchangeables, local si confidentialité exigée |

## Reproductibilité
Version Node LTS validée (fichier de version et engines), gestionnaire npm déclaré ; lockfile commité, `npm ci` en CI. Éviter `latest` et plages non maîtrisées. Mettre à jour via PR séparée avec tests, changelog et audit. Vérifier compatibilité runtime/build/test. Minimiser les dépendances ; vérifier licence et maintenance. Les secrets ne sont jamais injectés dans un bundle Vite. `.env.example` sans valeurs sensibles.

## Contrat de scripts à implémenter au lot 1
`dev`, `typecheck`, `lint`, `format:check`, `test`, `test:architecture`, `test:coverage`, `test:e2e`, `build`, `storybook`, `build-storybook` (pour UI), `check:test-discovery` ou équivalent. Ces commandes sont une cible ; ne pas prétendre qu'elles existent avant leur implémentation. README : installation, lancement, tests, build et troubleshooting.

## Profil PWA/local-first (seulement si retenu)
Identifiant manifeste stable propre au projet, scope/base corrects (notamment plusieurs applications sur GitHub Pages). Stockage isolé par origine et préfixes propres ; migrations IndexedDB testées sur versions antérieures, export/restauration versionné, confirmation des actions destructives, gestion quota/éviction. Cache limité aux assets publics autorisés, pas de données sensibles ni de requêtes IA. Tester update du service worker, offline, retour online, Safari/WebKit et HTTPS/CORS réels. Ne pas confondre cache et sauvegarde ; aucune exposition publique d'un serveur IA local pour contourner le navigateur.
