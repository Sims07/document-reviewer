# ADR-0003 — Revue multifenêtre sans iframe distante

- Statut : accepté pour le prototype
- Date : 2026-12-02
- Amende : [ADR-0002](0002-pwa-platform.md) (intégration des sources)

## Contexte

La navigation de premier niveau fonctionne sur le poste cible, mais les deux référentiels refusent leur intégration par X-Frame-Options ou CSP frame-ancestors. Aucune politique de sécurité ne doit être modifiée.

## Décision

Conserver la PWA et l'aperçu DOCX local isolé. Supprimer les iframes distantes et limiter frame-src aux documents locaux about:. Calculer en domaine pur trois rectangles sur la surface disponible : DAL à gauche (32 à 68 %, défaut 50 %), sources en haut et en bas à droite. L'adaptateur navigateur demande la géométrie à l'ouverture, un geste explicite par source, avec noopener/noreferrer. Un bouton demande le déplacement de la fenêtre du DAL ; un navigateur peut ignorer ces appels. Réglages repliables, aperçu sur toute la surface de la PWA, fallback d'ouverture native et placement manuel Windows.

Ne pas conserver de handle, de document ni d'URL en stockage persistant. L'isolation prévaut sur la fermeture, le réemploi et le repositionnement automatique des sources après navigation. Aucun proxy, extension, backend, permission supplémentaire, télémétrie ni contournement. L'ouverture et le placement ne sont pas confirmables automatiquement ; la recette Edge est requise.

## Alternatives

Conserver les iframes : rejeté (protections des sites). Réactiver Electron ou WebView2 : non retenu pour cette itération (installation et politiques du poste). Modifier les en-têtes ou le navigateur : exclu.

## Vérification

Tests unitaires de géométrie et isolation, E2E synthétiques de validation HTTPS, demandes de placement, fallback et navigation de premier niveau avec protection de framing. Conserver les tests DOCX et offline. Recette manuelle Edge sur poste autorisé, sans publier de données réelles.
