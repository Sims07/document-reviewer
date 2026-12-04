# ADR-0006 — Lecture locale du DAL et provenance de la pagination

- Statut : remplacé pour le parcours de relecture par [ADR-0011](0011-native-word-review.md). Les règles de provenance restent applicables aux ancrages existants.

L’ancrage des futures remarques doit survivre à la navigation et rester rattaché à une révision. Un rendu HTML d’un DOCX ne garantit pas les sauts de page Word. Une conversion distante transmettrait le DAL.

Le lecteur par défaut réutilise le moteur docx-preview 0.3.6 de la PWA : il préserve la présentation, les tableaux et les images pris en charge sans dépendance à Word Desktop. Le moteur commun est construit avec le verrou npm et intégré au ZIP ; aucun serveur, CDN ou Node.js sur le poste. Le troisième profil WebEngine est en mémoire, sans réseau, sans accès aux fichiers ni pont natif, avec un schéma privé limité aux deux ressources nécessaires. Le rendu HTML reste dans un iframe sandbox sans scripts ; les liens sont neutralisés et les ressources externes bloquées. Le DOCX reste inchangé.

L’export PDF local via Word Desktop COM reste une action explicite facultative et soumise à autorisation, avec les restrictions existantes. Un PDF importé conserve sa propre pagination. La page est numérotée à partir de 1. L’onglet Texte reste disponible. La pagination HTML est indicative et ne doit pas être enregistrée comme pagination Word ou PDF dans les futures remarques.

La correspondance avec Word dépend de l’environnement local et des éléments pris en charge par le moteur. Voir [recette](../../desktop/python/WINDOWS.md).
