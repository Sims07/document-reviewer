# ADR-0005 — Socle Windows Python et Qt

- Statut : accepté le 2 décembre 2026.
- Remplace les choix de plateforme des [ADR-0002](0002-pwa-platform.md), [ADR-0003](0003-multi-window-review.md) et [ADR-0004](0004-wpf-webview2-feasibility.md).

Electron a rencontré SmartScreen. Les iframes sont bloquées par les référentiels. Les fenêtres PWA indépendantes sont difficiles à disposer. Le chargement de WPF/WebView2 a été bloqué sur le poste. Python et Qt WebEngine ont affiché simultanément les deux pages de connexion lors de l’expérimentation.

Adopter Python 3.11, PySide6 et une fenêtre à deux séparateurs. Utiliser deux profils WebEngine en mémoire distincts, avec origines autorisées par session, pour garder des authentifications séparées. La distribution utilise un ZIP de sources et des roues épinglées dans un venv. Conserver les prototypes et leurs contrôles pendant la migration.

Vérifier démarrage, SSO, politiques réseau et ergonomie sur le poste autorisé. Si une contrainte SSO bloquante apparaît, revoir son intégration avec l’organisation sans modifier les protections du poste.
