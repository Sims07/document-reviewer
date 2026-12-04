# ADR-0012 — Projection des commentaires Word enregistrés

- Statut : proposé.
- Date : 2026-12-04
- Liens : [ADR-0009](0009-review-findings-storage-and-export.md), [ADR-0011](0011-native-word-review.md).

La copie Word reste la source de vérité de ses commentaires. Ne pas dupliquer ces
commentaires dans SQLite : chaque actualisation ou export relit la copie
enregistrée, et projette une identité dérivée de campagne, DAL, révision et
identifiant de commentaire OOXML. La liste fusionne cette projection avec
les remarques locales existantes. Les lignes Word restent en lecture seule
dans Document Reviewer ; elles se modifient ou se suppriment dans Word.
Les copies d'anciennes révisions sont conservées, mais ne sont pas agrégées
automatiquement dans la révision courante. Une reprise ou migration de ces
commentaires devra être explicite.

Le lecteur OOXML borné ne charge aucune ressource externe. Il conserve
l'auteur, la date, le texte et l'extrait du corps lorsque disponible.
Le premier tag #0 à #9 est interprété comme priorité suivant la macro.
La projection ne calcule pas la pagination réelle de Word : la position
textuelle est indiquée si connue ; aucune page n'est inventée.
Les commentaires non enregistrés ne sont pas lus. En cas d'échec de lecture,
bloquer l'export plutôt que produire une fiche incomplète. Les exports
de campagne lisent toutes les projections avant de commencer l'écriture.

L'onglet Detail et ses dix colonnes restent inchangés. La correspondance
exacte des pages et des commentaires modernes (notamment réponses et
commentaires hors du corps) avec l'automatisation Word historique reste à
qualifier sur Windows. Aucun changement de schéma SQLite.
