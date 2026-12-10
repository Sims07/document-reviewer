# ADR-0014 — Associer les ADR Confluence à une version

- Statut : adopté pour la version 0.2.35.
- Liens : [architecture](../ARCHITECTURE.md), [guide Windows](../../desktop/python/WINDOWS.md).

Les liens ADR sont des associations explicites, nommées, indépendantes de la
référence Confluence d’un DAL. Ils appartiennent à la version du produit et non
à la campagne, à la révision du fichier Word ou à son nom de version affiché.
Le shell transmet l’identifiant public de version. Le catalogue des référentiels
ajoute une table à la base locale, sans escalade des anciens liens de DAL vers une version.

Les onglets utilisent une seule vue Confluence avec la session existante. Seul
le lien actif se charge ; le changement d’onglet réouvre la page associée en
isolant l’historique de navigation. On évite plusieurs moteurs de rendu actifs.
Les adresses sont validées par les règles HTTPS et de référence métier en vigueur ;
la saisie n’autorise pas d’origine SSO supplémentaire et aucun identifiant de
connexion n’est copié. Retirer un onglet ne modifie pas Confluence. L’objet extrait
du DAL reste un texte local en lecture seule, sans recherche automatique dans Confluence.
