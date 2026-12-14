# ADR-0014 — Associer les ADR Confluence à une version

- Statut : adopté en 0.2.35 ; ouverture externe à partir de 0.2.37.
- Liens : [architecture](../ARCHITECTURE.md), [guide Windows](../../desktop/python/WINDOWS.md).

Les liens ADR sont des associations explicites, nommées, indépendantes de la
référence Confluence d’un DAL. Ils appartiennent à la version du produit et non
à la campagne, à la révision du fichier Word ou à son nom de version affiché.
Le shell transmet l’identifiant public de version. Le catalogue des référentiels
ajoute une table à la base locale, sans escalade des anciens liens de DAL vers une version.

La consultation intégrée ne restitue pas certaines pages Confluence du poste.
Les onglets sélectionnent uniquement un lien local. Le bouton d’ouverture
transmet au navigateur par défaut l’adresse HTTPS validée ; ni la sélection
du DAL, ni l’ajout ou la modification d’un lien ne déclenchent de navigation.
Le navigateur gère sa session et son authentification. Aucun cookie ni mot de
passe de l’ancienne intégration n’est transféré. MegaOPEX reste intégré.

Aucune migration de données : les liens de DAL et de version sont conservés.
Retirer une association ne modifie pas Confluence. L’objet extrait du DAL reste
un texte local en lecture seule. La recette vérifie la séparation des versions,
la persistance et l’absence d’ouverture avant le clic, avec des URL synthétiques.
