# ADR-0007 — Campagne, espace de revue et remarques

- Statut : accepté le 2 décembre 2026.

La campagne suit les produits, versions, campagnes et leur avancement. L’espace de revue assemble le triptyque et possède la provenance documentaire. Les remarques possèdent le contenu des observations et les fiches de lecture. Le shell compose ces responsabilités dans un monolithe modulaire. Chaque contexte expose ses contrats dans `api.py` et garde ses adaptateurs internes.

| API publique | Contrat |
|---|---|
| `review_campaign.api` | `ProductId`, `ProductVersionId`, `CampaignId` et `DalId` sont des identifiants UUID opaques. `ReviewItemSummary` est une projection de lecture ; elle ne permet pas de modifier les tables. `ReviewStatus` vaut `TODO`, `IN_PROGRESS` ou `DONE`. |
| `review_workspace.api` | `DocumentSelection` identifie le DAL et la révision ouverte sans exposer de chemin local. `DocumentRevisionId` identifie une révision immuable. `DocumentLocation` référence cette révision, la provenance de la pagination et une page à partir de 1. Une sélection optionnelle utilise un début à partir de 0 et une longueur positive dans le texte de la page. L’aperçu texte seul ne produit aucune localisation paginée. `ReferenceAssociation` expose les liens métier associés à un DAL. |
| `review_findings.api` | `FindingId`, `ReviewFindingService`, remarques, priorités et ancrages. Associe une remarque à `CampaignId`, `DalId` et `DocumentRevisionId` via les contrats publics. |

Le stockage des campagnes est décrit dans [ADR-0008](0008-local-campaign-storage.md), et la persistance des remarques et leur export dans [ADR-0009](0009-review-findings-storage-and-export.md). Une nouvelle révision rend les ancrages existants à vérifier ; la pagination et le texte du DAL original ne sont jamais modifiés. Les tests AST couvrent les frontières et cycles du paquet desktop.
