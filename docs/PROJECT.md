# Cadrage du projet — à compléter avant le premier lot

Statut : brouillon. Ne pas inventer les choix métier manquants.

| Champ | Valeur |
|---|---|
| Nom et dépôt GitHub | Document Reviewer — Sims07/document-reviewer |
| Problème à résoudre | À renseigner |
| Utilisateurs et parcours prioritaires | À renseigner |
| Résultats attendus / indicateurs | À renseigner |
| MVP et exclusions explicites | À renseigner |
| Données et classification | Données professionnelles confidentielles par défaut ; classification officielle à confirmer. |
| Contraintes légales, sécurité et confidentialité | Aucun DAL/ADR réel ni URL interne dans GitHub ; local-first sur poste professionnel autorisé, aucun transfert externe non autorisé. Voir [sécurité](SECURITY_AND_OBSERVABILITY.md). |
| Plateformes et navigateurs | À renseigner |
| Hébergement, offline et coûts | MVP sans backend distant ni télémétrie ; navigation réseau vers les sources autorisées. Installation et politique du poste à valider. |
| Responsabilités et validation | À renseigner |

## Modèle métier
Lister les termes métier et leurs définitions ; identifier les acteurs, capacités, invariants et décisions humaines. Cartographier les contextes uniquement lorsque le besoin est compris. Décrire leurs interactions et propriétaires de données.

## Exigences non fonctionnelles
Définir des objectifs mesurables adaptés : latence, volumes, disponibilité, accessibilité, sauvegarde/restauration, compatibilité, coût, sécurité. Pour chaque objectif, préciser la méthode de mesure et les conditions. Ne pas inventer de SLA.

## Choix initiaux
Les standards du starter kit sont des propositions tant que ce cadrage et les ADR initiaux ne sont pas validés. Tracer les écarts et motifs. En cas de projet web simple, commencer avec un seul contexte métier et faire émerger les autres au besoin.

## Étude de faisabilité Desktop
Electron est un candidat, non une stack actée. Voir le [guide du prototype Windows](ELECTRON_PROTOTYPE_WINDOWS.md). Valider la compatibilité des sources et les politiques du poste avant de retenir la plateforme.
