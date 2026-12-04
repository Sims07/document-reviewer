# ADR-0011 — Word natif expérimental et copies de relecture

- Statut : proposé (POC B validé manuellement, intégration à recetter).
- Date : 2026-12-04
- Liens : [ADR-0006](0006-document-reader.md), [ADR-0008](0008-local-campaign-storage.md), [ADR-0009](0009-review-findings-storage-and-export.md), [POC B](https://github.com/Sims07/document-reviewer/pull/23)

## Décision proposée

Activer explicitement le mode Word natif dans le menu Document. Lors du chargement
d'un DAL et si ce mode reste actif dans la session, préparer une copie locale
par campagne, DAL et révision, puis rattacher uniquement la nouvelle fenêtre
Word correspondant à son nom unique. L'original reste en lecture seule.
La copie est réutilisée sans écrasement et ne change pas la révision source.
Le stockage reste dans le profil applicatif, hors du dépôt.

Conserver l'aperçu passif comme repli et les onglets PDF et Texte. La préparation
est faite hors du thread UI ; recherche de fenêtre bornée à 60 secondes.
Ne pas fermer ni tuer Word par programmation. Avant un changement de DAL ou
la fermeture de l'application, enregistrer puis fermer Word, ou détacher
explicitement la fenêtre. Un détachement laisse Word ouvert et peut empêcher
l'ouverture du DAL suivant tant que Word n'est pas fermé.

La copie est créée par CopyFile Windows pour conserver les flux de sécurité,
et le marqueur Zone.Identifier est vérifié lorsqu'il est présent. La
publication ne remplace jamais une copie existante. Le validateur DOCX passif
existant s'applique à la source et à la copie : les champs, objets actifs et
relations externes empêchent ce premier mode natif ; l'aperçu reste disponible.
Aucune modification de politique Office ou Windows. Aucune synchronisation.

## Vérification

Recetter sur le poste autorisé avec un DOCX synthétique puis un DAL autorisé :
ouverture, ruban, commentaires, sauvegarde, changement de DAL, réouverture
d'une copie, refus d'un document actif, détachement, fermeture et repli.
Vérifier que l'empreinte de l'original ne change pas. Sauvegarder localement
le répertoire word-review-copies avec la base, application et Word fermés.
Les limites de focus, DPI et boîtes de dialogue inter-processus restent
à qualifier ; ne pas assimiler le POC isolé à une validation du produit.
