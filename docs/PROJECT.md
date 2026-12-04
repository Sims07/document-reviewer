# Cadrage de Document Reviewer

Document Reviewer aide un architecte à relire un DAL (Document d’Architecture Logicielle) en consultant simultanément le document et les référentiels MegaOPEX et Confluence. L’architecte reste responsable de la validation des ADR et des remarques.

Le socle adopte Python/PySide6 sur Windows avec trois panneaux redimensionnables, Word Desktop intégré et deux sessions web isolées. Le lot 2 ajoute des campagnes de relecture, l’association explicite de références et le suivi local des révisions. Les documents originaux restent à leur emplacement. Les liens métier confirmés et le suivi sont conservés dans une base SQLite locale sous le profil applicatif Windows, hors dépôt.

Le contexte `review_findings` conserve les remarques localement, les ancre à la révision ouverte et produit une fiche de lecture XLSX individuelle par DAL, ou une série de fiches individuelles par campagne, selon le format historique de la macro Word.

Les données professionnelles sont confidentielles par défaut. Les essais réels sont réservés au poste autorisé. Le démarrage Qt et l’affichage des pages de connexion ont été observés lors de l’expérimentation. L’authentification complète et la fidélité Word restent à valider selon la [recette Windows](../desktop/python/WINDOWS.md). Voir [sécurité](SECURITY_AND_OBSERVABILITY.md) et [ADR plateforme](adr/0005-python-desktop.md).

Le panneau Document ouvre le DAL original dans Word natif. Les modifications et commentaires enregistrés dans Word modifient ce fichier. Voir [ADR-0011](adr/0011-native-word-review.md).
