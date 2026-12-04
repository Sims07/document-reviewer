# ADR-0013 — Mémoriser une connexion Confluence dans le coffre Windows

- Statut : adopté le 4 décembre 2026.
- Liens : [sécurité](../SECURITY_AND_OBSERVABILITY.md), [guide Windows](../../desktop/python/WINDOWS.md).

## Décision

Le profil WebEngine reste éphémère. Le relecteur peut choisir de saisir une fois
son identifiant et son mot de passe dans une fenêtre locale du panneau Confluence.
Le port de stockage est indépendant de Qt ; son adaptateur Windows utilise une
entrée générique du Gestionnaire d’identification, persistante sur ce poste pour
le compte Windows courant. Aucun stockage de secours en clair, aucune
synchronisation ni inclusion dans un export ou une sauvegarde applicative.

Le préremplissage se limite à une page principale sécurisée, de même origine
HTTPS et de même chemin que la page confirmée. Sur une même instance Confluence,
`login.action` et `dologin.action` peuvent représenter le même formulaire :
la réutilisation exige le même préfixe et les champs Confluence natifs,
avec une soumission prévue vers l’une de ces mêmes routes. Aucun alias pour
les autres chemins ou origines. L’origine doit déjà être autorisée par les
règles de navigation. Un enregistrement est confirmé après relecture du coffre.
Voir les [routes documentées par Atlassian](https://support.atlassian.com/confluence/kb/confluence-url-list/)
et le [formulaire natif](https://support.atlassian.com/confluence/kb/authentication-in-confluence-with-duo-as-mfa-triggers-an-endless-loop-for-new-users/). Un formulaire POST sur la même origine,
ambiguïté exclue, est reconnu dans un monde de script isolé. Ne jamais écraser
un mot de passe ou un autre identifiant déjà saisi. Aucun clic, soumission,
événement synthétique ni journalisation des champs. Les changements de page,
les erreurs TLS, les formulaires non reconnus et les demandes de désactivation du
préremplissage sont traités sans injecter de données. Le compte Windows et le
site autorisé doivent rester de confiance ; il ne s’agit pas d’un mécanisme pour
contourner une politique de sécurité ou un facteur supplémentaire.

## Alternatives

Le stockage en clair, la capture des champs de la page, et la conservation des
cookies de manière permanente ne sont pas retenus. Un format SSO incompatible
reste manuel ou s’ouvre dans le navigateur professionnel approuvé.

## Recette

Avec un formulaire fictif, vérifier refus du mauvais hôte, du mauvais chemin,
des destinations inter-origines et des champs ambigus. Vérifier la saisie
manuelle d’un autre identifiant et l’absence de soumission automatique. Sur poste
Windows autorisé, vérifier la mémorisation, la réouverture et l’oubli, sans
publier de véritables adresses ou identifiants.
