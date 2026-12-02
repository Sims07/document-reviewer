# Document Reviewer

Application Windows de relecture d’un DAL avec Word/PDF, MegaOPEX et Confluence dans une même fenêtre. Le socle Python est distribué sous forme de ZIP versionné par le workflow « Python desktop ». Voir le [guide Windows](desktop/python/WINDOWS.md) pour l’installation, le lancement, le diagnostic et la recette SSO/Word.

Le DOCX est rendu par défaut avec le même moteur `docx-preview` que la PWA, dans une vue WebEngine hors réseau. Depuis la racine, exécuter `npm ci` puis `npm exec -- vite build --config scripts/desktop-preview.config.mjs` avant les tests ou le packaging desktop. Aucun Node.js n’est nécessaire à l’exécution du ZIP.

Depuis `desktop/python`, les commandes de développement sont `python -m pip install --require-hashes -r requirements-dev.lock`, `python -m ruff check .`, `python -m mypy document_reviewer package_desktop.py` et `python -m pytest --cov`. `python package_desktop.py dist` génère l’archive.

## Prototypes historiques


Poste de relecture de DAL Word, MegaOPEX et Confluence, sans installation native. Electron a été écarté suite au blocage SmartScreen sur le poste professionnel.

## Utilisation

Voir [recette PWA](docs/PWA_PROTOTYPE.md). Ouvrir le site HTTPS validé dans le navigateur professionnel autorisé. L'installation PWA est facultative. DOCX en mémoire, sources HTTPS ouvertes dans deux fenêtres indépendantes avec placement indicatif à droite du DAL. Edge peut ignorer les dimensions ; utiliser les dispositions Windows si nécessaire. Aucune restriction n'est contournée. Aucun stockage des documents ou des URL, aucune IA ni télémétrie.

## Développement

```sh
npm ci
npm run build
npm run preview
```

Contrôles : typecheck, lint, format:check, discovery, tests/coverage, build, Storybook, E2E Chromium/WebKit, audit.

## Référentiel

- [Contribution](AGENTS.md)
- [Cadrage](docs/PROJECT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Stack](docs/TECH_STACK.md)
- [Qualité](docs/QUALITY_AND_TESTING.md)
- [Design System](docs/DESIGN_SYSTEM.md)
- [Sécurité](docs/SECURITY_AND_OBSERVABILITY.md)
- [Livraison](docs/DELIVERY.md)
- [ADR multifenêtre](docs/adr/0003-multi-window-review.md)
- [ADR PWA](docs/adr/0002-pwa-platform.md)
- [ADR historique Electron](docs/adr/0001-electron-feasibility.md)
- [Guide d'amorçage historique](BOOTSTRAP.md)

Le dépôt public contient uniquement du code et des exemples synthétiques. Ne jamais déposer de documents ou de liens professionnels dans GitHub.

## Expérimentation desktop

[Prototype WPF/WebView2 0.4.0](docs/WPF_PROTOTYPE.md) : recette séparée de faisabilité, sans remplacement de la PWA. Voir [ADR-0004](docs/adr/0004-wpf-webview2-feasibility.md).
