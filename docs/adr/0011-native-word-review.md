# ADR-0011 — Word natif et copies de relecture

- Statut : adopté. Le POC d’hébergement a été validé manuellement et le parcours intégré reste à vérifier sur le poste autorisé.
- Date : 2026-12-04
- Liens : [ADR-0006](0006-document-reader.md), [ADR-0008](0008-local-campaign-storage.md), [ADR-0009](0009-review-findings-storage-and-export.md), [POC B](https://github.com/Sims07/document-reviewer/pull/23)

## Décision

Le panneau Document accueille directement Word Desktop lorsque le relecteur ouvre
un DAL depuis la campagne. La fenêtre Word contient les commandes de lecture et
d’édition. Le panneau affiche les erreurs et permet de réessayer. Les remarques
saisies dans Document Reviewer conservent leur révision et peuvent être situées
manuellement par page ou par extrait.

Lancer l’ouverture par l’association DOCX Windows et reprendre la séquence
du POC B. Capturer les fenêtres préexistantes, repérer la nouvelle fenêtre
Word d’après le nom unique de la copie, l’intégrer avec le conteneur Qt puis
vérifier le rattachement de façon bornée. Fermer Word normalement ou le détacher
avant de changer de DAL. La recherche de fenêtre est bornée à 60 secondes.

Préparer la copie hors du thread UI et la conserver localement par campagne,
DAL et révision. Comparer l’empreinte au document source et utiliser CopyFile
pour préserver les flux de sécurité, dont Zone.Identifier. Réutiliser la copie
annotée sans écraser sa version existante. Le validateur DOCX refuse les objets
actifs, les ressources externes automatiques et les champs hors de la liste des
champs admis. Les hyperliens et les champs documentaires usuels tels que TOC,
PAGE et REF sont acceptés. Word s’ouvre sous les politiques Office et Windows
du poste.

## Vérification

Sur le poste autorisé, ouvrir un DOCX synthétique avec une table des matières.
Vérifier le ruban, le focus, le redimensionnement, l’ajout de commentaires,
la sauvegarde, le détachement et la réouverture de la copie. Contrôler que
l’empreinte de l’original est identique et que l’export contient les commentaires
enregistrés.
