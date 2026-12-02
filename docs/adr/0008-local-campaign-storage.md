# ADR-0008 — Campagnes et persistance SQLite locale

- Statut : accepté le 2 décembre 2026.
- Contexte : le lot 2 ajoute un historique de campagnes, des références documentaires et la reprise après fermeture sur le poste professionnel.

## Décision

Adopter SQLite via la bibliothèque standard, dans `QStandardPaths.AppLocalDataLocation`, hors dépôt et dossiers de synchronisation. Les contextes `review_campaign` et `review_workspace` possèdent chacun leur adaptateur, leurs tables et une table de version de migration dédiée dans le même fichier. Les migrations sont additives et les écritures sont transactionnelles. SQLite n’est pas chiffré par défaut.

Le contexte campagnes conserve les identifiants produit/version/campagne/DAL, l’état de relecture, le chemin du fichier, son empreinte SHA-256, sa taille, sa date de modification, l’historique des empreintes observées et la dernière campagne/DAL sélectionnée. Au lancement, un DAL courant disponible est restauré avec ses références. Les octets des documents ne sont jamais copiés dans la base. L’identité de campagne, la version produit, la version déclarée du DAL et la révision du contenu restent distinctes. Un changement de contenu déclenche une nouvelle révision et replace la relecture en cours.

Le contexte espace de relecture conserve uniquement les liens HTTPS stables confirmés explicitement par l’utilisateur. Les URL de connexion, paramètres d’authentification connus et fragments sont refusés ou supprimés avant écriture ; leur valeur n’est jamais journalisée. Les références ne sont pas un contrôle de conformité documentaire.

## Conséquences

- Les données survivent au redémarrage et restent dans le profil local du poste.
- Les documents originaux restent à leur emplacement et sont ouverts en lecture seule par le lecteur.
- La sauvegarde et la restauration se font application fermée en copiant le fichier SQLite depuis/vers un emplacement professionnel autorisé.
- Le remplacement d’un document déplacé conserve l’identité du DAL et exige une réassociation locale.
- Les remarques restent dans `review_findings`; le tableau affiche une valeur non disponible tant que l’API publique de comptage n’existe pas.
- Le chiffrement, la synchronisation, les copies vers un service externe et les preuves de conformité sont hors de cette décision.

## Vérification

Tests synthétiques couvrant persistance après réouverture, migrations, doublons, révisions, statuts, références et refus d’URL sensibles. La recette de sauvegarde/restauration demeure à exécuter sur le poste autorisé.
