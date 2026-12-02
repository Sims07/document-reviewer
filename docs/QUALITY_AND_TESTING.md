# Qualité et stratégie de tests

## Contrôles desktop

CI Windows sur Python 3.11.9 : verrous avec empreintes, `pip check`, Ruff, mypy, collecte pytest, tests d’architecture AST, tests métier et Qt sur fixtures synthétiques, couverture lignes et branches, audit des verrous, lancement et installation depuis le ZIP (commande Python accessible via un script batch, lanceur py indisponible, repli sur py, chemin explicite et diagnostic d’échec). Les tests du shell exercent la navigation et la séparation des profils sans contacter les référentiels. Le rapport de couverture établit une première mesure avant fixation d’un seuil. Les tests réels Word et SSO relèvent de la [recette Windows](../desktop/python/WINDOWS.md). Les exigences ci-dessous restent applicables aux prototypes.

Le contexte des remarques vérifie également la compatibilité des colonnes et des règles BO/FO/version avec des cas synthétiques transcrits de `CommentExtractor.bas`, la persistance isolée par campagne, l’obsolescence des ancrages, l’ordre documentaire, l’absence de formules dans le classeur et sa réouverture après écriture.

## Code
SOLID, KISS, DRY et YAGNI sans dogmatisme. Fonctions cohésives, responsabilités explicites, types précis, données immuables quand utile, effets aux frontières. Préférer des erreurs typées et explicites ; ne jamais masquer un échec ni confondre absent/0/false. Éviter logique métier dans composants, gros fichiers d'orchestration, duplication des règles, `any` et `@ts-ignore` non justifiés. Refactoriser avec tests, pas de seuil de lignes arbitraire.

## Pyramide
| Niveau | Ce qu'il prouve | Exemples |
|---|---|---|
| Unitaire | Invariants, calculs, transitions | Valeurs limites, erreurs, cas nominaux |
| Intégration | Ports/adaptateurs, cas d'usage, persistance | Contrats, migration, timeout, rollback |
| Composants | Rendu, actions et accessibilité | Labels, clavier, erreur, chargement |
| E2E | Parcours critiques réels | Création, modification, restauration, navigation |
| Architecture (transversal) | Frontières et dépendances | Imports, cycles, domaine pur |

Favoriser les tests rapides déterministes ; tester le comportement observable, pas les détails d'implémentation. Les tests d'architecture ne portent pas sur le texte des boutons. Utiliser mocks/fakes aux frontières ; aucune requête réseau réelle en CI standard. Tests de contrat sur succès, erreur et format invalide. Fixtures synthétiques anonymisées, seed déterministe, horloge contrôlée. Pas de sleeps arbitraires ; attendre l'état réel. Test de régression qui échoue avant le correctif lorsque faisable.

```text
tests/
  domain/<context>/*.test.ts
  application/<context>/*.test.ts
  adapters/<context>/*.test.ts
  ui/*.test.tsx
  architecture/*.test.ts
  e2e/*.spec.ts
  fixtures/
```
Chaque suite est découverte directement par son runner. Ne jamais importer une suite depuis une autre. Vérifier que tous les tests versionnés sont collectés (conventions et comparaison à la découverte). Tester ce contrôle. Pour UI, préférer rôles accessibles aux sélecteurs CSS ; Playwright teste Chromium et WebKit sur les parcours critiques et tailles utiles.

## Couverture
Publier lignes, branches, fonctions et statements, rapport global et rapport cœur métier (domain/application). Inclure les sources non importées par les tests. Exclure uniquement du généré ou des entrées justifiées. Proposition initiale pour projet neuf : cœur métier >= 90 % lignes et >= 85 % branches ; global >= 80 % lignes et >= 70 % branches. À confirmer dans ADR initial et à encoder réellement en CI ; pas de baisse silencieuse. Une couverture élevée n'est pas une preuve de qualité : contrôler les assertions et invariants, pas uniquement l'exécution. Pour un existant, établir baseline puis ratchet progressif plutôt qu'un seuil impossible.

## Validation
Chaque PR contient code + tests + documentation touchée. Un changement purement documentaire n'exige pas de test métier fictif. Lint, typecheck, architecture, discovery, tests, couverture, build, Storybook si UI, E2E et contrôles sécurité selon le profil. Ne jamais obtenir du vert via skip/only, seuil baissé, timeout gonflé sans diagnostic, ou test supprimé. Les flaky tests ont une cause et un suivi ; pas de masquage silencieux.
