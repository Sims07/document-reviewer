# ADR-0005 — Socle Windows Python et Qt

- Statut : accepté le 2 décembre 2026.
- Remplace les choix de plateforme des [ADR-0002](0002-pwa-platform.md), [ADR-0003](0003-multi-window-review.md) et [ADR-0004](0004-wpf-webview2-feasibility.md).

Electron a rencontré SmartScreen. Les iframes sont bloquées par les référentiels. Les fenêtres PWA indépendantes sont difficiles à disposer. Le chargement de WPF/WebView2 a été bloqué sur le poste. Python et Qt WebEngine ont affiché simultanément les deux pages de connexion lors de l’expérimentation.

Adopter Python 3.11, PySide6 et une fenêtre à deux séparateurs. Utiliser deux profils WebEngine en mémoire distincts, avec validation des origines par profil, pour garder des authentifications séparées. La distribution utilise un ZIP de sources et des roues épinglées dans un venv. Conserver les prototypes et leurs contrôles pendant la migration.

Vérifier démarrage, SSO, politiques réseau et ergonomie sur le poste autorisé. Si une contrainte SSO bloquante apparaît, revoir son intégration avec l’organisation sans modifier les protections du poste.

## Évolution de l’espace de relecture

Le triptyque reste la disposition initiale. La comparaison et la maximisation
masquent des panneaux dans les séparateurs existants. Les vues Qt, leurs pages et
leurs profils restent les mêmes pendant ces changements. La maximisation est
temporaire. À la réouverture, l’application rétablit la disposition de base,
les proportions et les zooms.

L’application conserve dans `review-workspace.ini`, à côté de la base locale,
les préférences d’affichage et les origines HTTPS explicitement approuvées, par
référentiel. Elle enregistre uniquement le schéma, l’hôte et le port de ces sites.
Une adresse de page saisie dans la barre est autorisée pour la consultation en
cours après confirmation si son site est inconnu. Une référence liée à un DAL
continue de permettre la restauration de ce lien confirmé. Les redirections ou
ressources d’une autre origine restent bloquées tant que l’utilisateur ne les a
pas approuvées. Les profils et leurs cookies restent en mémoire, avec les mêmes
restrictions de navigation et de permissions. La remise à zéro de l’affichage
préserve les autorisations HTTPS.
