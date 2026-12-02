# ADR-0006 — Lecture locale du DAL et provenance de la pagination

- Statut : accepté pour expérimentation le 2 décembre 2026.

L’ancrage des futures remarques doit survivre à la navigation et rester rattaché à une révision. Un rendu HTML d’un DOCX ne garantit pas les sauts de page Word. Une conversion distante transmettrait le DAL.

Préférer un export PDF local via Word Desktop COM, sur action explicite et sous réserve d’autorisation, puis un rendu via Qt PDF. Les ports de conversion et de présentation restent indépendants de COM et Qt. La page est numérotée à partir de 1. L’onglet Texte expose le texte sélectionnable de la page, lorsque disponible. Un PDF importé conserve sa propre pagination. Le lecteur DOCX alternatif affiche le texte du corps sans pagination.

L’export Word est limité aux fichiers passifs validés. La correspondance avec Word dépend de l’environnement local, notamment des polices et paramètres. Voir [recette](../../desktop/python/WINDOWS.md).
