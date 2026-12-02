# ADR-0007 — Campagne, espace de revue et remarques

- Statut : accepté le 2 décembre 2026.

La campagne suit les produits, versions, campagnes et leur avancement. L’espace de revue assemble le triptyque et possède la provenance documentaire. Les remarques possèdent le contenu des observations et les fiches de lecture. Le shell compose ces responsabilités dans un monolithe modulaire. Un contexte exposera ses contrats dans `api.py` et gardera ses adaptateurs internes.

| API publique | Contrat |
|---|---|
| `review_campaign.api` | `ProductId`, `ProductVersionId`, `CampaignId` et `DalId` sont des identifiants UUID opaques. `ReviewItemSummary` est une projection de lecture ; elle ne permet pas de modifier les tables. `ReviewStatus` vaut `TODO`, `IN_PROGRESS` ou `DONE`. |
| `review_workspace.api` | `DocumentSelection` identifie le DAL et la révision ouverte sans exposer de chemin local. `DocumentRevisionId` identifie une révision immuable. `DocumentLocation` référence cette révision, la provenance de la pagination et une page à partir de 1. Une sélection optionnelle utilise un début à partir de 0 et une longueur positive dans le texte de la page. L’aperçu texte seul ne produit aucune localisation paginée. `ReferenceAssociation` expose les liens métier associés à un DAL. |
| `review_findings.api` | `FindingId`, UUID opaque. Le futur cas d’usage associera une remarque au DAL et à une localisation via les APIs publiques. |

Le format de stockage et la génération des identifiants seront décidés lors des usages métier. Une nouvelle révision ou production PDF devra maintenir la référence à la pagination utilisée pour les remarques existantes. Les tests AST couvrent les frontières et cycles du paquet desktop.
