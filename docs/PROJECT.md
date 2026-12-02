# Cadrage du projet — à compléter avant le premier lot

Statut : brouillon. Ne pas inventer les choix métier manquants.

| Champ | Valeur |
|---|---|
| Nom et dépôt GitHub | Document Reviewer — Sims07/document-reviewer |
| Problème à résoudre | Relire un DAL Word en comparant ses ajouts ADR aux référentiels MegaOPEX et Confluence sans jongler entre les fenêtres. |
| Utilisateurs et parcours prioritaires | Architecte logiciel : ouvrir le DAL et ses références, vérifier l’historique des ADR puis la conformité des ajouts ; suivi des contrôles dans une phase ultérieure. |
| Résultats attendus / indicateurs | Prototype : trois sources consultables simultanément, authentification autorisée et fidélité documentaire à vérifier sur poste. |
| MVP et exclusions explicites | Prototype : aperçu Word local, deux vues web isolées et navigateur de secours. Gestion des DAL, suivi, extraction et compagnon IA hors prototype. |
| Données et classification | Données professionnelles confidentielles par défaut ; classification officielle à confirmer. |
| Contraintes légales, sécurité et confidentialité | Aucun DAL/ADR réel ni URL interne dans GitHub ; local-first sur poste professionnel autorisé, aucun transfert externe non autorisé. Voir [sécurité](SECURITY_AND_OBSERVABILITY.md). |
| Plateformes et navigateurs | Windows x64 prioritaire ; Electron évalué, non définitivement retenu ; navigateur professionnel approuvé en secours. |
| Hébergement, offline et coûts | MVP sans backend distant ni télémétrie ; navigation réseau vers les sources autorisées. Installation et politique du poste à valider. |
| Responsabilités et validation | À renseigner |

## Modèle métier
DAL : Document d’Architecture Logicielle. ADR : décision d’architecture à intégrer et vérifier. MegaOPEX et Confluence : sources de référence. L’architecte reste responsable de la validation. Le prototype ne persiste pas les données ; aucun moteur IA ni contexte supplémentaire n’est créé à ce stade.

## Exigences non fonctionnelles
Définir des objectifs mesurables adaptés : latence, volumes, disponibilité, accessibilité, sauvegarde/restauration, compatibilité, coût, sécurité. Pour chaque objectif, préciser la méthode de mesure et les conditions. Ne pas inventer de SLA.

## Choix initiaux
Les standards du starter kit sont des propositions tant que ce cadrage et les ADR initiaux ne sont pas validés. Tracer les écarts et motifs. En cas de projet web simple, commencer avec un seul contexte métier et faire émerger les autres au besoin.

## Étude de faisabilité Desktop
Electron est un candidat, non une stack actée. Voir le [guide du prototype Windows](ELECTRON_PROTOTYPE_WINDOWS.md). Valider la compatibilité des sources et les politiques du poste avant de retenir la plateforme.
