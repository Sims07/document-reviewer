# ADR-0009 — Persistance locale et export des remarques

- Statut : accepté
- Date : 2026-12-02
- Décideurs : équipe Document Reviewer
- Liens : [ADR-0007](0007-review-contexts.md), [ADR-0008](0008-local-campaign-storage.md), [macro historique](https://github.com/Sims07/word-comments-to-excel)

## Contexte et contraintes

Les remarques, extraits et identités de relecteur sont des données professionnelles confidentielles. Elles doivent survivre à la fermeture de l’application et produire une fiche de lecture compatible avec la macro VBA publique, sans modifier le DAL ni exécuter Excel. Le lecteur fournit une révision immuable, une provenance de pagination et les offsets de sélection disponibles. Un changement de révision ne peut pas conserver silencieusement les ancrages.

## Options considérées

- SQLite local, fichier JSON ou stockage serveur pour les remarques.
- Automatisation Excel/VBA, génération XLSX via une bibliothèque Python locale, ou service distant.
- Réutiliser la référence séquentielle FDL comme identifiant métier, ou conserver un identifiant stable distinct.

## Décision

- `review_findings` possède ses tables et migrations dans la base SQLite locale du profil applicatif Windows, partagée avec `review_campaign` sans partager son schéma. La base contient les remarques et le profil local ; le dépôt, les journaux et les référentiels ne reçoivent pas leur contenu.
- Chaque remarque garde un identifiant UUID stable, les IDs publics `CampaignId` et `DalId`, une révision, le relecteur historique, les dates, la priorité P0–P9 facultative, la référence JIRA et un ancrage facultatif.
- Une pagination de PDF ou d’export Word est distinguée d’une page saisie et d’une estimation. Les pages saisies et estimées portent une mention explicite dans l’export ; une page inconnue reste vide ou reçoit une position textuelle sans numéro inventé.
- Si l’ID de révision change, les ancrages deviennent « à vérifier ». Leur navigation et l’export des FDL sont bloqués jusqu’à une réassociation explicite au passage sélectionné dans la nouvelle révision.
- L’adaptateur `openpyxl` écrit hors Excel un onglet `Detail` avec exactement les dix colonnes de la macro : `RefFDL`, `Relecteur`, `Date ouverture remarque`, `Priorite`, `JIRA`, `BO / FO`, `Version`, `Page, Paragraphe`, `Contenu - Si applicable`, `Remarque`.
- La déduction BO/FO et version suit le code VBA : BO prioritaire, NA sans correspondance, regex `(?:^|[^A-Za-z0-9])V(\d{1,2})(?![0-9])`, insensible à la casse. Les corrections utilisateur remplacent les valeurs déduites. `RefFDL` est renuméroté à partir de 1 à chaque export sans modifier l’ID interne.
- Les exports par lot sont des fichiers individuels, un par DAL. Aucun classeur consolidé n’est créé. Les chaînes utilisateur sont écrites comme du texte et le classeur final est rouvert pour vérification.

## Conséquences

Les remarques restent locales et les exports ne dépendent pas de Microsoft Excel. La migration du schéma appartient au contexte `review_findings`. La sélection textuelle PDF repose sur le texte extrait par Qt et ses offsets de page ; le lecteur texte DOCX ne garantit aucune pagination Word. Le profil de relecteur local n’altère pas les remarques historiques. La durée de conservation et l’emplacement professionnel de destination restent sous le contrôle de l’utilisateur.

## Vérification et réexamen

Tests synthétiques couvrent les invariants, la reprise SQLite, l’indépendance des campagnes, les règles de nommage VBA, le tri, la numérotation séquentielle, l’onglet et les colonnes, l’Unicode, les multilignes et les chaînes de formule. Réexaminer si la macro historique change, si l’organisation impose un autre répertoire local ou si le lecteur offre des ancrages de page plus précis.
