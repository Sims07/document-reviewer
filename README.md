# Document Reviewer

Application Windows de gestion des campagnes de relecture de DAL avec Word Desktop, MegaOPEX et les liens Confluence. Le socle Python est distribué sous forme de ZIP versionné par le workflow « Python desktop ». Voir le [guide Windows](desktop/python/WINDOWS.md) pour l’installation, le lancement, le diagnostic, le stockage local et la recette SSO/Word.

Le DAL original est ouvert dans Word Desktop, sans copie de relecture. Le moteur historique `docx-preview` reste construit pour les tests du lecteur passif. Depuis la racine, exécuter `npm ci` puis `npm exec -- vite build --config scripts/desktop-preview.config.mjs` avant les tests ou le packaging desktop. Aucun Node.js n’est nécessaire à l’exécution du ZIP.

Depuis `desktop/python`, les commandes de développement sont `python -m pip install --require-hashes -r requirements-dev.lock`, `python -m ruff check .`, `python -m mypy document_reviewer package_desktop.py` et `python -m pytest --cov`. `python package_desktop.py dist` génère l’archive.

## Prototypes historiques


Poste de relecture de DAL Word, MegaOPEX et Confluence, sans installation native. Electron a été écarté suite au blocage SmartScreen sur le poste professionnel.

## Utilisation

L’application courante démarre sur le tableau de bord des campagnes. La base locale conserve le suivi et les liens confirmés ; les documents restent à leur emplacement. Voir le [guide Windows](desktop/python/WINDOWS.md) pour la sauvegarde et la restauration. Les consignes [PWA](docs/PWA_PROTOTYPE.md) décrivent uniquement le prototype historique.

## Développement

Les commandes principales sont indiquées dans le [guide Windows](desktop/python/WINDOWS.md) et le workflow GitHub Actions. Le profil desktop utilise Ruff, mypy, pytest et pip-audit.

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
- [ADR persistance des campagnes](docs/adr/0008-local-campaign-storage.md)
- [ADR PWA](docs/adr/0002-pwa-platform.md)
- [ADR historique Electron](docs/adr/0001-electron-feasibility.md)
- [Guide d'amorçage historique](BOOTSTRAP.md)

Le dépôt public contient uniquement du code et des exemples synthétiques. Ne jamais déposer de documents ou de liens professionnels dans GitHub. Les campagnes, chemins locaux et liens métier confirmés sont conservés dans la base SQLite locale du profil applicatif Windows ; la base n’est pas chiffrée par défaut. Les procédures de sauvegarde et de restauration figurent dans [le guide Windows](desktop/python/WINDOWS.md).

Dans la relecture, le menu « ⋯ » permet de choisir le triptyque ou de comparer le DAL à un seul référentiel. Chaque panneau dispose d’une commande de maximisation, avec retour par Échap. Les barres compactes donnent accès aux adresses, au zoom et aux associations. Les dispositions, les zooms et les autorisations HTTPS approuvées sont mémorisés localement. Le [guide Windows](desktop/python/WINDOWS.md) détaille les réglages de connexion.

Le panneau Confluence conserve les ADR de la version et le lien du DAL. Choisissez un lien et ouvrez-le dans le navigateur du poste. En mode Word séparé, l’objet de la dernière révision reste lisible sur place. Voir [ADR-0014](docs/adr/0014-version-confluence-adr-tabs.md).

Les remarques architecturales restent elles aussi dans SQLite locale, associées au DAL et à sa révision. Le panneau de relecture permet d’exporter une FDL par DAL ou les FDL individuelles d’une campagne en XLSX compatible avec la macro historique. Les exports ne sont ni consolidés ni envoyés automatiquement. Voir [ADR-0009](docs/adr/0009-review-findings-storage-and-export.md).

## Expérimentation desktop

[Prototype WPF/WebView2 0.4.0](docs/WPF_PROTOTYPE.md) : recette séparée de faisabilité, sans remplacement de la PWA. Voir [ADR-0004](docs/adr/0004-wpf-webview2-feasibility.md).
