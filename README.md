# Document Reviewer — prototype de faisabilité

Poste de relecture de documents d'architecture logicielle : DAL Word, MegaOPEX et Confluence. Le prototype 0.1.0 est expérimental, pas une application métier validée. Ne jamais déposer de données professionnelles dans ce dépôt public.

## Essai Windows

Voir [guide de recette et d'installation](docs/ELECTRON_PROTOTYPE_WINDOWS.md). Le paquet Windows x64, lorsqu'un contrôle CI complet réussit, est disponible dans les artefacts du workflow Electron prototype ; extraire l'archive et lancer Document Reviewer.exe uniquement si autorisé par la politique du poste. Aucun Node.js ni Git requis pour le paquet.

## Développement

Installer le Node épinglé dans .node-version et Git via un canal autorisé. Après versionnement du lockfile :

```powershell
npm ci
npm run dev
```

Contrôles : typecheck, lint, format:check, check:test-discovery, test:coverage, build, build-storybook, test:e2e (Windows après build), npm audit. Packaging Windows x64 : npm run package:windows.

## Périmètre

DOCX local en lecture seule (aperçu non équivalent à Word, limite 20 Mio), deux WebContentsView, largeur du DAL ajustable, URL HTTPS et origines SSO saisies localement. Pas de persistance métier ni de session durable ; réauthentification après fermeture ou rechargement de la source. Aucun serveur distant, scraping ni IA. Les popups et navigations hors origines autorisées sont bloquées ; utiliser le navigateur approuvé en secours.

## Référentiel

- [Contribution](AGENTS.md)
- [Cadrage](docs/PROJECT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Stack](docs/TECH_STACK.md)
- [Qualité](docs/QUALITY_AND_TESTING.md)
- [Design System](docs/DESIGN_SYSTEM.md)
- [Sécurité](docs/SECURITY_AND_OBSERVABILITY.md)
- [Livraison](docs/DELIVERY.md)
- [ADR Electron](docs/adr/0001-electron-feasibility.md)
- [Guide d'amorçage historique](BOOTSTRAP.md)

Le prototype ne doit être testé avec des données réelles qu'après autorisation professionnelle. Les artefacts CI ne sont pas signés à ce stade ; vérifier les exigences de signature et d'exécution.
