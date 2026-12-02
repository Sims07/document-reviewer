# ADR-0001 — Évaluer Electron sur Windows

- Statut : remplacé par [ADR-0002](0002-pwa-platform.md) après blocage SmartScreen
- Date : 2026-12-02

## Contexte

Le relecteur doit consulter un DOCX local et deux référentiels authentifiés simultanément. Les iframes peuvent être interdites ; l'installation et le SSO sur poste professionnel sont inconnus.

## Options

PWA avec fenêtres externes, extension de navigateur autorisée, Electron WebContentsView isolées, WebView2. Electron permet une expérimentation rapide sans backend, mais introduit une dépendance native et un moteur à maintenir.

## Décision expérimentale

Prototype Windows x64, React/TypeScript/Vite, Electron épinglé, deux vues indépendantes sans accès privilégié ni profil persistant ; DOCX en lecture locale via docx-preview et ouverture native volontaire. Origines HTTPS explicites, redirections non autorisées bloquées, permissions et fenêtres secondaires refusées. Aucune extraction des sites, sauvegarde de DAL, IA, télémétrie ou diffusion de données. Le navigateur système par défaut ne doit être utilisé que s'il est approuvé par l'organisation.

## Vérification et réexamen

Voir [recette Windows](../ELECTRON_PROTOTYPE_WINDOWS.md). Le prototype n'est pas une adoption définitive. Vérifier SSO, fidélité DOCX, proxy, politique d'exécution et sécurité. Les métriques de couverture ne concernent initialement que les règles pures de navigation ; une couverture globale doit être établie avant adoption du socle. Aucun contournement des protections ; retour possible vers un espace web avec fenêtres externes approuvées.

## Points de vigilance avant adoption du socle

L'audit intermédiaire a signalé deux alertes modérées sur les dépendances transitives de développement glob/minimatch, non incluses dans le paquet portable ; le seuil bloquant reste élevé, sans masquer les alertes. À traiter avant l'adoption définitive du socle. Le prototype portable est non signé ; l'autorisation professionnelle reste obligatoire. La couverture globale et les protections de branche GitHub sont à établir avant généralisation.
