# Cadrage du projet — à compléter avant le premier lot

Statut : brouillon. Ne pas inventer les choix métier manquants.

| Champ | Valeur |
|---|---|
| Nom et dépôt GitHub | Document Reviewer — Sims07/document-reviewer |
| Problème à résoudre | Relire un DAL Word en comparant ses ajouts ADR aux référentiels MegaOPEX et Confluence sans jongler entre les fenêtres. |
| Utilisateurs et parcours prioritaires | Architecte logiciel : ouvrir le DAL et ses références, vérifier l’historique des ADR puis la conformité des ajouts ; suivi des contrôles dans une phase ultérieure. |
| Résultats attendus / indicateurs | Prototype : trois sources consultables simultanément, authentification autorisée et fidélité documentaire à vérifier sur poste. |
| MVP et exclusions explicites | Prototype : aperçu Word local, deux fenêtres indépendantes du navigateur professionnel avec placement indicatif. Gestion des DAL, suivi, extraction et compagnon IA hors prototype. |
| Données et classification | Données professionnelles confidentielles par défaut ; classification officielle à confirmer. |
| Contraintes légales, sécurité et confidentialité | Aucun DAL/ADR réel ni URL interne dans GitHub ; local-first sur poste professionnel autorisé, aucun transfert externe non autorisé. Voir [sécurité](SECURITY_AND_OBSERVABILITY.md). |
| Plateformes et navigateurs | PWA dans le navigateur professionnel (Edge prioritaire) ; Electron écarté après blocage SmartScreen. |
| Hébergement, offline et coûts | MVP sans backend distant ni télémétrie ; navigation réseau vers les sources autorisées. Hébergement statique générique et politique du navigateur à valider. |
| Responsabilités et validation | À renseigner |

## Modèle métier
DAL : Document d’Architecture Logicielle. ADR : décision d’architecture à intégrer et vérifier. MegaOPEX et Confluence : sources de référence. L’architecte reste responsable de la validation. Le prototype ne persiste pas les données ; aucun moteur IA ni contexte supplémentaire n’est créé à ce stade.

## Exigences non fonctionnelles
Définir des objectifs mesurables adaptés : latence, volumes, disponibilité, accessibilité, sauvegarde/restauration, compatibilité, coût, sécurité. Pour chaque objectif, préciser la méthode de mesure et les conditions. Ne pas inventer de SLA.

## Choix initiaux
Les standards du starter kit sont des propositions tant que ce cadrage et les ADR initiaux ne sont pas validés. Tracer les écarts et motifs. En cas de projet web simple, commencer avec un seul contexte métier et faire émerger les autres au besoin.

## Plateforme PWA
Voir [ADR-0002](adr/0002-pwa-platform.md) et [ADR-0003](adr/0003-multi-window-review.md), ainsi que la [recette PWA](PWA_PROTOTYPE.md).

## Expérimentation desktop

[ADR-0004](adr/0004-wpf-webview2-feasibility.md) : tester deux vues WebView2 indépendantes avec WPF/PowerShell, sans remplacer la PWA avant validation sur poste autorisé.
