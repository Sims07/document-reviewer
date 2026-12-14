# Architecture — DDD et ports/adaptateurs

## Socle desktop

`desktop/python/document_reviewer` regroupe le shell, le Design System et les contextes. Le shell assemble les adaptateurs et les widgets ; `review_workspace` possède le lecteur, les ports de conversion et de présentation et la navigation des référentiels et le catalogue local des références confirmées par DAL et référentiel. `review_campaign` possède produits, versions, campagnes, DAL, révisions et statuts, et lit les indicateurs d’association via un port ; `review_findings` possède les remarques, les ancrages, le profil local, la persistance et l’export XLSX. Les adaptateurs SQLite partagent le fichier local, mais chaque contexte possède ses tables et migrations. Les jointures de présentation passent par les contrats publics, jamais par les tables d'un autre contexte. Le moteur de rendu DOCX est mutualisé avec la PWA dans `src/review/ui/docxPreview.ts` ; son bundle est consommé par l’adaptateur de présentation `docx_ui`, sans dépendance du domaine vers JavaScript ou Qt. Les choix sont décrits dans [ADR-0007](adr/0007-review-contexts.md), [ADR-0008](adr/0008-local-campaign-storage.md) et [ADR-0009](adr/0009-review-findings-storage-and-export.md). Le schéma TypeScript ci-dessous décrit le profil historique.

Le shell compose `ReviewLayout` avec les panneaux existants et fournit les réglages de
présentation via `WorkspacePreferences` dans le fichier de configuration applicatif.
Les associations aux DAL et les autorisations HTTPS passent par le catalogue
SQLite de l’espace de relecture.
Voir [ADR-0005](adr/0005-python-desktop.md).

## Principes
Monolithe modulaire par défaut ; DDD stratégique pour découvrir les bounded contexts, langage ubiquitaire, invariants et relations. Utiliser entités, value objects et agrégats uniquement quand ils clarifient le modèle. Aucun découpage par technologie seul. Les frontières suivent les responsabilités métier ; ne pas créer un contexte par écran ou par table.

```text
src/
  main.tsx                    # composition root, assemblage des dépendances
  shell/                      # navigation, orchestration inter-contextes
  <bounded-context>/
    domain/                   # règles, invariants, objets métier purs
    application/              # cas d'usage, orchestration métier
    ports/                    # contrats d'entrée/sortie, types indépendants
    adapters/                 # HTTP, stockage, fournisseurs, mapping
    ui/                       # présentation, événements, état de vue
    api/index.ts              # façade publique, types/événements stables
  shared/                     # primitives véritablement transversales
    ui/design-system/
    domain/                   # petit shared kernel si justifié
    adapters/                 # technique mutualisée sans logique métier
```

Ne créer que les dossiers utiles. Les adaptateurs entrants UI appellent les cas d'usage ; les sorties concrètes sont injectées.

| Couche | Dépendances internes autorisées |
|---|---|
| domain | domain propre et noyau pur partagé |
| ports | domain, ports propres |
| application | domain, ports, application propre |
| adapters | domain, ports, utilitaires techniques ; pas d'UI ni d'implémentation applicative |
| ui | API/cas d'usage/ports d'entrée, types métier, Design System ; pas d'adaptateur concret |
| api | contrats et cas d'usage qu'elle expose ; pas d'UI ni d'adaptateurs concrets |
| composition root | assemblage de toutes les couches, pas de règles métier |

Entre contextes : importer uniquement l'API publique de l'autre contexte, même pour les types. L'intégration inter-contexte se fait dans le shell ou via un port et un adaptateur dédié ; le domaine reste indépendant. Éviter cycles, accès directs aux données d'autrui, objets partagés mutables. Les événements décrivent un fait accompli, sont typés/versionnés lorsque nécessaire et ont un consommateur explicite. Documenter synchronisme, gestion d'erreur et idempotence si pertinente.

## Contrôles automatisés
Scanner tous les fichiers source, résoudre imports relatifs/alias, imports de types, réexports et imports dynamiques statiques. Utiliser AST TypeScript ou outil de graphe adapté plutôt qu'une simple regex sur quelques fichiers. Refuser les imports interdits, cycles, API navigateur/React dans le domaine, dépendances transversales privées. Les exceptions sont explicites, documentées et testées ; pas d'exclusion générale. Tester le contrôleur lui-même sur cas permis/interdits. Les tests fonctionnels ne sont pas des tests d'architecture.

## Décisions et évolutions
ADR pour stack, frontière métier, stockage, sécurité, contrats externes et décisions difficiles à inverser. Documenter contexte, options, conséquences, tests et migration. Toute évolution d'API ou de schéma traite compatibilité, données existantes et restauration. Pas de framework de médiation, bus ou microservice sans besoin démontré.

Le shell transmet le chemin du DAL original au panneau Word natif. Aucun magasin de copies n’intervient dans le parcours. Le contexte des remarques utilise l’identité de révision de la campagne. Voir [ADR-0011](adr/0011-native-word-review.md).

Le contexte remarques projette les commentaires du DAL original enregistré via un adaptateur local injecté par le shell. Les commentaires Word ne sont pas dupliqués en base. Voir [ADR-0012](adr/0012-word-comments.md).

La disposition de relecture dépend du mode d’ouverture réellement utilisé pour le DAL.
Avec Word séparé, elle masque le panneau Word et mémorise le choix des référentiels
indépendamment du mode intégré. Les vues web existantes ne sont ni recréées ni
renaviguées par le changement de disposition.

Les ADR Confluence restent des associations locales par version de produit,
séparées des liens par DAL. Le panneau ne crée pas de profil WebEngine : le
navigateur par défaut ouvre explicitement le lien sélectionné. MegaOPEX conserve
son rendu intégré. Voir [ADR-0014](adr/0014-version-confluence-adr-tabs.md).
