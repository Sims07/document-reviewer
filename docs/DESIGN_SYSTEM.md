# Design System et contrat UX

## Qt Widgets

Le module `design_system.py` installe le thème clair Fusion et les styles partagés (boutons, champs, statuts textuels, tableaux, progression et séparateurs). Les dialogues de fichiers sont natifs. Les panneaux composent ces primitives et les vues Qt PDF/WebEngine. Le clavier permet de saisir les URL, ouvrir un document, choisir une page, sélectionner le texte et ajuster les séparateurs. L’état d’ouverture de fichier est visible et bloque un second chargement. L’étoile et le menu « ⋯ » donnent accès à l’association, au remplacement, au retour et à la suppression. Le statut textuel reste visible et distingue une autre page consultée d’un échec de restauration. Les composants sont validés par pytest-qt et la recette Windows. Le contrat web ci-dessous est conservé pour le prototype.

L’icône du client Windows illustre un document et sa validation. Le maître vectoriel
est intégré dans [design_system.py](../desktop/python/document_reviewer/design_system.py)
afin de rester compatible avec les installateurs existants. L’icône doit rester lisible
à 16 px et ne redéfinit pas les icônes de commande.

### Tableau de bord des campagnes

Le tableau de bord sépare le choix de la campagne, les compteurs d’avancement et la liste filtrable. Les compteurs « À traiter », « En cours » et « Terminé » et la barre d’avancement portent sur la campagne entière, même si la liste est filtrée. Le texte d’état vide précise si la campagne ne contient aucun DAL ou si la recherche n’a aucun résultat.

Les badges du tableau associent pictogramme, couleur et libellé pour le statut du DAL, la présence du fichier et les références associées. La cellule conserve son texte pour le tri, le clavier et les technologies d’assistance. Le nom et le statut restent les premières colonnes ; quand la fenêtre rétrécit, le nom conserve une largeur utile et les colonnes secondaires défilent. Les noms complets sont accessibles par infobulle. Le menu de gestion regroupe les créations et opérations administratives. « Ouvrir le DAL » reste l’action principale, disponible aussi par activation clavier de la ligne.

### Barres compactes de relecture

`CompactToolbar` affiche des icônes sobres ou des libellés métier et le menu « ⋯ ». Les infobulles et les noms accessibles identifient chaque commande. Quand la largeur diminue, les actions passent dans le menu en conservant leur disponibilité et leur libellé. La préférence « Commandes dans les menus » utilise le même composant. Le titre et le contexte restent au-dessus du triptyque. Dans chaque panneau, les badges courts (par exemple « Original », « Associée ») évitent une seconde ligne d’information en situation normale ; les erreurs et étapes de chargement restent visibles dans un bandeau textuel. L’icône de lien ouvre la boîte d’adresse, sans exposer l’URL complète dans la barre ; historique, zoom et autorisations restent accessibles dans « ⋯ ». Les variantes sont exercées par les tests pytest-qt et la [recette Windows](../desktop/python/WINDOWS.md).

## Fondations
Définir palette, typographie, spacing, rayons, élévation, focus, motion, états sémantiques, thème initial et direction visuelle selon le produit. Tokens CSS sémantiques centralisés (`--ds-*`), composants partagés : Button, Field, TextInput, TextArea, Select, Checkbox, Switch, Alert, Progress, Dialog selon besoin. Le métier compose et gère le layout, ne redéfinit pas les contrôles. Pas de couleur brute hors fondations (sauf données métier documentées). Aucun thème sombre automatique ou nouveau thème sans demande et ADR/lot adapté. Ne pas recopier la palette Atelier de Companion.

## Accessibilité et ergonomie
Objectif WCAG 2.2 AA pour les interfaces web ; contraste texte normal >= 4,5:1, grand texte et composants non textuels concernés >= 3:1 ; focus visible, clavier, labels et erreurs associés, cibles adaptées (44 px visés pour contrôles usuels), zoom et responsive. Ne pas utiliser la couleur seule. Respecter reduced motion et forced colors. Préférer les contrôles natifs. Switch actif immédiatement reconnaissable par couleur, position et état accessible ; disabled distinct. Hiérarchie des actions, pas de lien discret pour action principale.

## Contrat pour toute action asynchrone
- Avant : action repérable, libellé précis, conditions et validation claires.
- Dès le clic : état en cours immédiat, empêcher doublons, désactiver seulement les actions incompatibles.
- Pendant : afficher étape connue, durée mesurée si utile, progression uniquement mesurée ; aucun pourcentage fictif. Statut annoncé via role=status ; erreurs via alert selon besoin.
- Interruption : proposer annulation quand possible, propager AbortSignal, ignorer réponse tardive, préserver données validées. Documenter si opération serveur non annulable.
- Fin : succès exploitable ; erreur compréhensible, réessai sûr, données conservées. Pour écriture, éviter doublons/idempotence.
- Navigation : état long dans service/store approprié, pas exclusivement dans composant démontable ; retour à la tâche identifiable. Ne pas promettre persistance après fermeture du navigateur sans preuve.
- Tests : lancement, double clic, réussite, erreur, annulation et navigation pour tâches longues ; vérifier clavier et statuts accessibles.

## Storybook et régression
Stories des composants et variantes significatives (actif, disabled, erreur, loading), vrais styles dans le même ordre de cascade que l'app. Données synthétiques, pas de réseau. Build Storybook en CI. Tests composants et E2E desktop/mobile des parcours critiques ; captures/trace sur échec. Captures seules = preuves, pas comparaison visuelle automatique ; si snapshots retenus, baselines versionnées, environnement stable et revue des changements. Un changement UI inclut les stories et tests concernés. Vérifier le rendu réel, pas seulement la présence de CSS.

### Navigation métier du DAL

L’en-tête distingue le document courant, sa campagne et la position dans le lot. Retour aux DAL, remarques et clôture ont des libellés ; les dispositions se choisissent directement. La disposition Lecture du DAL réserve davantage de largeur au document et conserve les vues existantes. Un référentiel sans adresse propose une action explicite pour ouvrir sa page. Le zoom du document est piloté par sa barre commune, sans commande Word dupliquée. Lors d’un départ explicite avec un DAL ouvert dans Word, un écran d’attente propre à la fenêtre masque les transitions du panneau natif jusqu’à la navigation. Sa progression est indéterminée et son texte indique l’étape en cours. Les contrôles de la fenêtre sont inactifs pendant l’enregistrement, sans bloquer les autres applications. En cas de refus, l’écran est retiré, le message reste visible et la relecture n’est pas clôturée. L’ouverture de Word et les opérations réseau de mise à jour utilisent le même indicateur dans leur zone, sans masquer le reste ni retirer l’annulation de la mise à jour. Pour l’import de DAL et l’export Excel, les traitements de fichiers et de base locale s’exécutent en arrière-plan ; les sélections et confirmations restent interactives et l’écran d’attente se retire avant d’afficher le résultat ou une nouvelle boîte de dialogue.

### Remarques et reprise

Le compteur des remarques provient du service métier, sans jointure SQLite inter-contexte. Une liste de lecture présente le commentaire en entier sur plusieurs lignes, même dans un panneau étroit, avec une ligne de contexte (priorité, origine, emplacement). La recherche et les priorités filtrent la liste sans changer le nombre réel de remarques. La barre compacte donne accès à l’ajout et à l’actualisation des commentaires Word enregistrés. Le bouton « Exporter la fiche Excel… » reste visible dans Remarques, même si le panneau est étroit. À l’échelle de l’application, le menu « Aide » contient l’export des diagnostics techniques, distinct de la fiche de lecture. Le profil et les options BO / FO et version du DAL sont dans le menu « ⋯ ». Les actions d’une remarque ne s’affichent qu’à sa sélection ; les commentaires Word sont consultables mais restent modifiables dans Word uniquement. Le détail est accessible à la souris ou avec Entrée dans la liste. Le panneau conserve son ouverture lors d’un changement de DAL et permet de corriger une erreur de saisie sans perdre le texte. Les remarques validées sont enregistrées immédiatement ; les brouillons non validés ne sont pas persistés. La position PDF (page) ou Texte (défilement) est mémorisée par DAL et révision dans les préférences locales. Le défilement de l’aperçu Word isolé n’est pas repris : la sandbox reste inchangée.

### Historique enregistré du DAL

Sous la barre Word, une seule ligne indique la version, la date et le début de l’Objet, ellipsé si nécessaire. « Voir » ouvre une vue locale en lecture seule : version, date et texte de la cellule Objet, sans résumé ni réécriture. Les paragraphes et sauts de ligne de l’Objet restent distincts ; les puces de mise en forme automatique de Word ne sont pas un contenu textuel. Le raccourci apparaît sans bloquer Word lorsque l’en-tête « Historique » (ou « Historique des versions/modifications ») est suivi d’un seul tableau identifiable avec Version, Date et Objet. La date la plus récente l’emporte, et une version numérique explicite départage une égalité de date. Si le tableau est ambigu ou si la date et la version la plus élevée se contredisent, l’aperçu ne s’affiche pas. Il reflète le fichier Word enregistré à l’ouverture du DAL, pas les modifications encore ouvertes dans Word. La réouverture et l’actualisation des remarques après un nouvel enregistrement relisent le fichier. Aucun extrait n’est journalisé, transmis ou stocké dans les préférences.
