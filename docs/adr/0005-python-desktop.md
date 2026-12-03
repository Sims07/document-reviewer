# ADR-0005 — Socle Windows Python et Qt

- Statut : accepté le 2 décembre 2026.
- Remplace les choix de plateforme des [ADR-0002](0002-pwa-platform.md), [ADR-0003](0003-multi-window-review.md) et [ADR-0004](0004-wpf-webview2-feasibility.md).

Electron a rencontré SmartScreen. Les iframes sont bloquées par les référentiels. Les fenêtres PWA indépendantes sont difficiles à disposer. Le chargement de WPF/WebView2 a été bloqué sur le poste. Python et Qt WebEngine ont affiché simultanément les deux pages de connexion lors de l’expérimentation.

Adopter Python 3.11, PySide6 et une fenêtre à deux séparateurs. Utiliser deux profils WebEngine en mémoire distincts, avec validation des origines par profil, pour garder des authentifications séparées. La distribution utilise un ZIP de sources et des roues épinglées dans un venv. Conserver les prototypes et leurs contrôles pendant la migration.

Vérifier démarrage, SSO, politiques réseau et ergonomie sur le poste autorisé. Si une contrainte SSO bloquante apparaît, revoir son intégration avec l’organisation sans modifier les protections du poste.

## Évolution de l’espace de relecture

Le triptyque reste la disposition initiale. La disposition Lecture du DAL privilégie sa largeur sans masquer les deux référentiels.
La comparaison et la maximisation
masquent des panneaux dans les séparateurs existants. Les vues Qt, leurs pages et
leurs profils restent les mêmes pendant ces changements. La maximisation est
temporaire. À la réouverture, l’application rétablit la disposition de base,
les proportions et les zooms.

L’application conserve les préférences d’affichage dans `review-workspace.ini`.
Les sites HTTPS explicitement approuvés restent dans SQLite, par référentiel,
selon l’[ADR-0008](0008-local-campaign-storage.md). Une adresse saisie dans la
barre est autorisée pour le DAL courant après confirmation si son site est
inconnu. Les redirections et ressources d’une autre origine restent bloquées
jusqu’à son approbation. Les profils et leurs cookies restent en mémoire, avec les
mêmes restrictions de navigation et de permissions. La remise à zéro de
l’affichage préserve les autorisations HTTPS.
