# ADR-0008 — Campagnes et persistance SQLite locale

- Statut : accepté le 2 décembre 2026.
- Contexte : le lot 2 ajoute un historique de campagnes, des références documentaires et la reprise après fermeture sur le poste professionnel.

## Décision

Adopter SQLite via la bibliothèque standard, dans `QStandardPaths.AppLocalDataLocation`, hors dépôt et dossiers de synchronisation. Les contextes `review_campaign` et `review_workspace` possèdent chacun leur adaptateur, leurs tables et une table de version de migration dédiée dans le même fichier. Les migrations sont additives et les écritures sont transactionnelles. SQLite n’est pas chiffré par défaut.

Le contexte campagnes conserve les identifiants produit/version/campagne/DAL, l’état de relecture, le chemin du fichier, son empreinte SHA-256, sa taille, sa date de modification, l’historique des empreintes observées et la dernière campagne/DAL sélectionnée. Au lancement, la liste des DAL de la dernière campagne est affichée, avec le dernier DAL sélectionné s’il s’y trouve. Le fichier et ses références ne sont ouverts que sur demande explicite. Les octets des documents ne sont jamais copiés dans la base. L’identité de campagne, la version produit, la version déclarée du DAL et la révision du contenu restent distinctes. Un changement de contenu déclenche une nouvelle révision et replace la relecture en cours.

Le contexte espace de relecture conserve les URL métier HTTPS confirmées. La clé reste l’identifiant du DAL importé dans sa campagne et le référentiel. Un changement de révision du contenu conserve les références de ce DAL et marque sa relecture à vérifier. Les associations d’un même fichier importé dans d’autres campagnes restent indépendantes.

La page métier doit appartenir à l’adresse principale configurée, une origine ouverte explicitement pour le DAL courant ou une origine restaurée à partir d’une association. Une origine supplémentaire destinée au SSO ou aux ressources ne suffit pas pour autoriser une association. Les URL reconnues comme des étapes d’authentification, les identifiants intégrés et les paramètres de jeton connus sont refusés. Les paramètres ambigus nécessitent une confirmation locale. L’adresse affichée par le navigateur est enregistrée avec sa requête et son fragment, sans réécriture, et la confirmation vaut également pour les restaurations suivantes.

Les migrations additives du schéma de l’espace de relecture conservent les associations et ajoutent les sites HTTPS approuvés par référentiel. Elles distinguent l’hôte et le port de l’adresse principale de ceux des sites supplémentaires. Les sites déjà enregistrés restent des sites supplémentaires. Les migrations et les modifications des autorisations s’exécutent dans une transaction. À l’ouverture d’un DAL, chaque vue reçoit une nouvelle page WebEngine et conserve son profil de session. Ce cycle isole l’historique et les événements de chargement entre DAL. Un échec de navigation conserve l’association et permet de réessayer après vérification de l’accès ou reconnexion.

## Conséquences

- Les données survivent au redémarrage et restent dans le profil local du poste.
- Les documents originaux restent à leur emplacement et sont ouverts dans Word Desktop pour édition explicite (ADR-0011).
- La sauvegarde et la restauration se font application fermée en copiant le fichier SQLite depuis/vers un emplacement professionnel autorisé.
- Le remplacement d’un document déplacé conserve l’identité du DAL et exige une réassociation locale.
- Les remarques restent dans `review_findings` ; le shell fournit le compteur issu du service au tableau sans accès aux tables d’un autre contexte. La valeur est indisponible si le service est absent ou si la lecture échoue.
- Les positions PDF et Texte sont des préférences locales par DAL et révision, sans contenu documentaire.
- Le chiffrement, la synchronisation, les copies vers un service externe et les preuves de conformité sont hors de cette décision.

## Vérification

Tests synthétiques couvrant persistance, compatibilité du schéma, refus des secrets, confirmation, échec de transaction, restauration et événements d’une page précédente. La recette de sauvegarde/restauration demeure à exécuter sur le poste autorisé.
