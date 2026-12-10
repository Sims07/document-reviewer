# Document Reviewer sur Windows

Sur le poste professionnel autorisé, décompresser l’archive dans un dossier local hors dépôt Git et hors synchronisation. Python 3.11 x64 doit être disponible. Préférer un dossier local court, visible et autorisé (par exemple `Documents\DR`, hors synchronisation) pour éviter les limites de chemins Windows. La CI utilise Python 3.11.9. Double-cliquer sur `Install.cmd`, puis sur `Start.cmd` après le message « Installation verifiee ». Aucune commande manuelle ni variable d’environnement n’est nécessaire si Python 3.11 x64 est accessible. Pour les diagnostics en terminal :

```bat
Install.cmd
Start.cmd --diagnostic
Start.cmd
```

L’installation crée `.venv` et télécharge les roues épinglées depuis l’index Python configuré. Elle ne demande pas de droits administrateur. Si le téléchargement ou le lancement est bloqué, utiliser le canal approuvé par l’organisation. Le diagnostic indique uniquement Python, Qt et la plateforme. `Start.cmd --smoke` ouvre puis ferme la fenêtre pour vérifier le chargement effectif de Qt WebEngine.

Word Desktop doit être installé et associé aux DOCX. Node.js est utilisé uniquement pour construire le ZIP en CI, pas sur le poste. L’installateur vérifie d’abord `python`, puis `py -3.11`, y compris quand ces commandes sont des scripts batch fournis par le poste. Une variable `DOCUMENT_REVIEWER_PYTHON` explicitement définie reste prioritaire. Les erreurs sont affichées et la fenêtre reste ouverte en cas d’échec ; `--non-interactive` désactive cette pause pour la CI. Aucun déplacement de l’application ni changement de politique Windows n’est effectué.

## Raccourci sur le Bureau

Après avoir démarré avec le `Start.cmd` du dossier initial, choisissez
**Aide → Créer un raccourci sur le Bureau**. Windows place le raccourci dans le
Bureau du compte courant, avec la même icône bleue que la barre des tâches.
Le raccourci utilise le lanceur du dossier initial et continue à ouvrir la
version active après une mise à jour. Il ne contient ni DAL ni donnée de relecture.
Si un raccourci homonyme vise une autre installation, il n’est pas écrasé.

## Campagnes et base locale

Au premier lancement, créez un produit, une version, une campagne, puis importez plusieurs DAL ou choisissez un dossier. Les fichiers d’origine ne sont ni copiés ni modifiés. La première ouverture passe le DAL en « En cours » ; sa clôture reste volontaire. Le tableau de bord permet de rechercher, trier et filtrer les statuts. La version documentaire est une information distincte de la version du produit.

L’application conserve ses données dans `reviews.sqlite3` sous l’emplacement local renvoyé par Qt `QStandardPaths.AppLocalDataLocation` (profil applicatif Document Reviewer, sur le disque local). La base contient les noms et chemins des DAL, empreintes de révision, statuts, liens métier confirmés et sites approuvés pour chaque référentiel. Elle n’est pas chiffrée par défaut. Ne copiez pas les données dans Git, un dossier synchronisé ou un stockage non autorisé.

Pour sauvegarder ou restaurer, fermez d’abord l’application et vérifiez qu’aucune instance ne tourne. Copiez le fichier `reviews.sqlite3` depuis l’emplacement local vers une destination professionnelle autorisée. Pour restaurer, conservez une copie de secours de la base présente, puis remplacez le fichier par la sauvegarde lorsque l’application est fermée. Rouvrez l’application et vérifiez le tableau de bord avant de supprimer la copie de secours. La sauvegarde ne contient pas les documents : leurs fichiers originaux doivent rester disponibles aux chemins enregistrés. Une restauration sur un autre poste peut nécessiter de réassocier les fichiers déplacés. La procédure ne chiffre ni ne synchronise la base.

## Associer et restaurer une référence

Sur une page métier chargée, utilisez l’étoile ou le menu « ⋯ » du panneau MegaOPEX ou Confluence. « Associer cette page au DAL » enregistre la page pour ce DAL. Une fois la transaction enregistrée, le statut affiche « Associé ». Une adresse avec des paramètres ambigus demande un accord avant sauvegarde. Lorsque vous consultez une autre page, « Revenir à la page associée » retrouve le lien enregistré et « Remplacer la référence par cette page » demande une confirmation avant de le remplacer.

**Changer de DAL, fermer l’application ou installer une mise à jour.** Document Reviewer
enregistre et ferme dans Word uniquement le DAL qu’il a ouvert. « Retour aux DAL »
ne marque pas la relecture comme terminée. « Terminer et suivant » ne le fait que si
Word confirme la fermeture et si la dernière version enregistrée est lisible.
Si Word affiche un dialogue ou refuse l’enregistrement, traitez le message dans Word.
Les autres documents restent intacts et une mise à jour préparée reste disponible.
Réduire la fenêtre, en revanche, ne déclenche aucun enregistrement automatique.

Vérifier que l’écran d’attente couvre le panneau Word jusqu’au changement de vue,
qu’il disparaît en cas de refus et qu’un DAL déjà fermé ne déclenche pas d’écran d’attente.

Le DAL ouvre ses deux références lors de la reprise de la relecture. L’icône de lien dans chaque panneau ouvre l’adresse ; les commandes précédentes, suivantes et de zoom sont dans le menu « ⋯ ». Les badges reflètent l’état du lien enregistré. Le menu « ⋯ », puis « Paramètres avancés · Accès au référentiel », permet de revoir les sites approuvés. En cas de session expirée, terminez la connexion puis utilisez « Revenir à la page associée ». En cas d’échec de restauration, vérifiez l’accès et réessayez. La référence enregistrée reste disponible.

**Word dans une fenêtre séparée.** Si l’application se ferme ou devient instable avec Word intégré,
activez **Word séparé** dans la barre du bas avant d’ouvrir un DAL. Le choix est mémorisé ;
cliquez de nouveau pour remettre l’intégration. Le DAL original s’ouvre dans Word sans être intégré
à l’application. Si un DAL est déjà intégré au moment du changement, choisissez **Détacher Word**
dans le menu de son panneau ; le nouveau réglage s’applique aux prochaines ouvertures.

Dans ce mode, le volet Word disparaît. **Disposition** permet de choisir **MegaOPEX et
Confluence** ou **Confluence seul**, sans recharger les pages ni modifier la disposition
de Word intégré. Le choix reste mémorisé. L’aperçu de la dernière révision reste dans
l’en-tête du DAL et le menu **⋯** de relecture permet de rouvrir Word.

Dans **Confluence**, utilisez **Associer un ADR** pour saisir un intitulé et une adresse
HTTPS. Les onglets sont partagés entre les DAL de la même version du produit.
**Page du DAL** conserve l’ancienne association. Les actions de gestion du bandeau
ADR permettent de modifier ou retirer un lien, sans modifier la page Confluence.
Seule la page de l’onglet sélectionné se charge ; changer d’onglet rouvre sa page
associée dans la même session Confluence. L’objet de la dernière révision apparaît
dans l’en-tête en mode Word séparé ; les objets longs se déplient sur place.

Word reste ouvert lorsque vous changez de DAL ou quittez Document Reviewer.
Enregistrez le DAL dans Word avant **Actualiser les remarques** ou **Terminer et suivant**.
Les remarques enregistrées sont toujours lisibles et exportables ; le saut automatique vers un
passage est réservé à Word intégré.

**Réduire Document Reviewer avec Word ouvert.** Word est détaché avant la réduction et reste ouvert sur le DAL original. Rien n’est fermé ni enregistré à votre place. Au retour, choisissez **Rouvrir dans Word** dans les actions du panneau Word pour réintégrer la fenêtre si elle correspond toujours au même document. Si le détachement est refusé, la réduction est annulée : détachez Word avant de réessayer.

**Connexion Confluence facultative.** Si votre entreprise autorise la mémorisation, ouvrez la page de connexion dans le panneau Confluence, puis **⋯ → Mémoriser la connexion Confluence…**. Vérifiez l’adresse, saisissez l’identifiant et le mot de passe dans la fenêtre locale, puis cliquez sur « Enregistrer dans le coffre Windows ». Un message confirme la mémorisation. La même page de connexion, y compris les deux variantes natives de la même instance Confluence, est ensuite préremplie quand son formulaire est reconnu ; cliquez vous-même sur le bouton de connexion. Si le formulaire apparaît tardivement, utilisez **⋯ → Préremplir la connexion Confluence**.

**Validation automatique facultative.** Après avoir mémorisé la connexion, ouvrez **⋯ → Connexion automatique Confluence…**, confirmez, puis actualisez la page si elle est déjà ouverte. Document Reviewer valide le formulaire natif après l’avoir rempli. Si la connexion échoue, l’application ne réessaie pas en boucle : terminez la connexion à la main. Le même menu permet de désactiver la validation et de conserver le préremplissage. Les connexions déjà mémorisées ne sont pas validées automatiquement avant votre accord.

Le coffre enregistre une seule connexion par compte Windows sur ce poste, hors base et hors sauvegarde de Document Reviewer. **⋯ → Oublier la connexion Confluence…** la supprime sans déconnecter la session déjà ouverte. Les sessions restent uniquement en mémoire. Les fenêtres SSO séparées, connexions sans mot de passe et formulaires non compatibles restent manuels. Les sites, certificats et politiques du poste ne sont pas modifiés. Voir [ADR-0013](../../docs/adr/0013-confluence-credentials.md).


## Recette sur le poste professionnel

1. Ouvrir les trois panneaux sur les tailles d’écran disponibles. À 100 %, 125 % et 150 % de mise à l’échelle Windows, vérifier la hauteur des barres, le focus, les infobulles, le menu de débordement et les séparateurs à la souris puis au clavier.
2. Dans chaque panneau, utiliser « Afficher ou modifier l’adresse ». Dans « ⋯ » puis « Paramètres avancés · Accès au référentiel », l’adresse principale désigne le site du référentiel. Les sites supplémentaires sont ceux dont il a besoin pour ouvrir la page de connexion professionnelle ou afficher certaines ressources. Ajouter uniquement les sites connus et approuvés, une adresse HTTPS par ligne. Tester la connexion et la déconnexion séparément, puis précédent, suivant, copie de l’adresse, actualisation et zoom. Depuis une page qui demande un site inconnu, ouvrir « Examiner un site bloqué », vérifier l’adresse, refuser puis réessayer. Après approbation explicite, actualiser la page et vérifier la reprise. Vérifier le refus d’une erreur TLS, d’un téléchargement et d’une demande de permission. Si le SSO exige une fenêtre secondaire ou un certificat client, utiliser le navigateur professionnel approuvé et consigner le résultat localement.
3. Fermer les autres fenêtres Word et ouvrir un DOCX synthétique depuis une campagne. Vérifier que le ruban et le document se trouvent dans le panneau Document, puis redimensionner ce panneau et passer le focus d'un panneau à l'autre.
4. Commenter dans Word, enregistrer avec Ctrl+S, puis actualiser les remarques. Vérifier le commentaire dans la fiche Excel et dans le DAL original après réouverture.
5. Vérifier le détachement et la fermeture normale de Word. En cas d'échec, lire le message dans le panneau Document, résoudre la cause et utiliser « Rouvrir dans Word ».
6. Associer deux références synthétiques à deux DAL, dont un lien avec des paramètres et un fragment. Alterner entre les DAL, consulter une autre page et revenir à la référence. Vérifier la reprise après un échec réseau.
7. Fermer puis relancer l’application : la campagne et le DAL précédemment sélectionnés doivent être restaurés avec leurs deux références. Les profils WebEngine sont éphémères ; il peut être nécessaire de s’authentifier de nouveau. En cas d’arrêt brutal, faire traiter les éventuels résidus `document-reviewer-*` du dossier temporaire local selon les règles de purge du poste.

Consigner seulement les catégories de résultat partageables. Exclure les URL, captures, documents, chemins et identifiants réels de GitHub. Les essais synthétiques en CI ne valident ni les connexions réelles ni la fidélité de la pagination Word sur ce poste.

### Vérifier les dispositions et les réglages locaux

- Avec un DAL et ses deux références ouverts, choisir successivement « Triptyque », « Comparer DAL et MegaOPEX » et « Comparer DAL et Confluence » dans le menu des actions de relecture. Maximiser chaque panneau puis restaurer avec son bouton ou Échap. Vérifier que les vues gardent leur session, leur historique, leur zoom et leur passage affiché. Vérifier aussi la sélection dans le lecteur et une remarque en cours.
- Déplacer les deux séparateurs, modifier les zooms des référentiels, puis activer « Commandes dans les menus ». Fermer et relancer : contrôler la reprise de la disposition de base, des proportions, des zooms, des barres et des sites approuvés. Une reconnexion aux référentiels peut être nécessaire au démarrage, car les sessions sont en mémoire.
- Réinitialiser les préférences d’affichage. Vérifier le retour au triptyque, aux zooms par défaut et aux barres standard. Vérifier que les références et les sites autorisés subsistent.
- Vérifier les actions de relecture dans la barre et son menu : liste, DAL précédent et suivant, prochain DAL non terminé, clôture et réouverture, remarques, export des FDL et recherche de mises à jour dans la barre d’état.
- Les préférences d’affichage sont dans `review-workspace.ini`. Les sites approuvés sont dans `reviews.sqlite3` et suivent sa procédure de sauvegarde.

## Mise à jour intégrée

Une dernière installation du ZIP compatible est nécessaire. Démarrez ensuite toujours avec le
`Start.cmd` du dossier initial. Le bouton de mise à jour est visible dans la barre d'état.
La recherche contacte uniquement les releases publiques de Document Reviewer ; le téléchargement
est explicite, vérifié par taille et SHA-256, et peut être annulé. Aucun DAL, URL métier,
cookie ou diagnostic n'est envoyé. Respectez les autorisations réseau de votre organisation.

Après fermeture normale, le lanceur conserve les versions dans `.versions` et réutilise
l'environnement Python si le verrou est inchangé ; sinon il installe les dépendances épinglées
dans un nouvel environnement. Le test de démarrage utilise une base synthétique temporaire.
Le pointeur de version est remplacé seulement après succès ; en cas d'échec, la version
précédente redémarre. Le stockage SQLite métier reste dans le profil Qt, hors dossier de
distribution. Ne supprimez pas le dossier initial ni son environnement virtuel. Une sauvegarde
locale avant changement de version reste recommandée : le retour après utilisation d'une
nouvelle version dépend de la compatibilité des migrations. La mise à jour ne contourne
aucune politique Windows.

## Interruption du rendu d’un référentiel

Si MegaOPEX ou Confluence indique « Rendu interrompu », utilisez le bouton ↻
(Recharger le référentiel). Seul le panneau concerné est recréé ; le profil
SSO et les références enregistrées sont conservés. Si aucune référence n’a
été associée, le dialogue d’adresse permet une nouvelle navigation explicite.
Aucun rechargement automatique en boucle n’est effectué. Cette récupération
ne couvre pas un arrêt natif du processus principal.

## Relire un DAL dans Word Desktop

Ouvrir un DAL DOCX dans une campagne lance Word dans le panneau Document. Fermez
les autres documents Word avant l’ouverture si le panneau le demande. Vous pouvez
enregistrer avec Ctrl+S pendant la relecture. Lorsque vous quittez le DAL via
l’application, Word enregistre le fichier d’origine, puis ferme ce document.
En cas de blocage, résolvez la demande affichée avant de réessayer.

Le fichier original est ouvert à son emplacement. Ctrl+S modifie le DAL
lui-même ; aucune copie de relecture n’est créée. Les anciennes copies locales
éventuelles sont laissées intactes et ne sont pas importées automatiquement.
Voir [ADR-0011](../../docs/adr/0011-native-word-review.md).

### Remarques Word et FDL

Enregistrer les commentaires dans Word (Ctrl+S), puis actualiser les remarques.
Les lignes Word sont en lecture seule dans Document Reviewer ; les modifier dans Word.
L’export FDL relit le DAL original enregistré et les remarques locales.
En cas de lecture impossible, fermer Word
et réessayer. La position textuelle ne constitue pas un numéro de page Word réel.
Voir [ADR-0012](../../docs/adr/0012-word-comments.md).

## Consulter une exception Python

Utilisez **Aide → Exporter le journal des exceptions Python…** après avoir relancé
l’application. Le fichier d’export contient les types d’exception, modules, fonctions,
numéros de ligne et éventuels codes numériques. Il ne contient pas les textes d’erreur,
chemins ni données de relecture. Le journal local `python-errors.log` se trouve sous
`%LOCALAPPDATA%\DocumentReviewer\diagnostics` et garde au plus deux rotations.
La commande d’export ne crée pas de fichier si aucune exception n’a été enregistrée.
Un arrêt natif ou une erreur du lanceur initial peut ne laisser aucune trace Python :
vérifiez alors le Moniteur de fiabilité Windows (`perfmon /rel`) pour le module
défaillant et le code d’exception, ou le message du terminal qui lance `Start.cmd`.

Sans outil Windows supplémentaire, ouvrez une **Invite de commandes** (`cmd.exe`)
qui reste ouverte. Lancez `Start.cmd` depuis le dossier d’installation (ou faites
glisser le fichier dans l’invite puis validez). Après la fermeture, tapez
`echo %ERRORLEVEL%` **sur une nouvelle ligne**. Notez l’heure et le nombre affiché,
sans transmettre de chemins, documents ou autres lignes du terminal.

L’export des diagnostics techniques distingue la demande de fermeture, la sortie
normale de la boucle Qt et la présence du marqueur d’interruption au prochain démarrage.
Le mode `separate_mode` décrit le réglage sans garantir l’état de Word ; un événement
`qt_spontaneous` indique l’origine signalée par Qt, pas qui a demandé la fermeture.
Une session interrompue sans exception Python ni sortie de boucle peut correspondre
à un arrêt natif ou externe : le journal ne permet pas de trancher seul.


La console qui exécute `Start.cmd` affiche également ces piles expurgées, même
si le journal local ne peut être ouvert. Les erreurs anticipées et interceptées
ne sont pas toutes des plantages ; comparez l’heure avec la fermeture constatée.
Pour tenter un diagnostic d’un arrêt natif, ouvrez d’abord `cmd.exe`, puis tapez
`set "PYTHONFAULTHANDLER=1"` et lancez `Start.cmd` dans cette même fenêtre.
Ce mode volontaire peut afficher les chemins de fichiers Python : relisez et masquez
les informations locales avant tout partage. Il ne couvre pas tous les arrêts brutaux
et sa sortie n’est pas incluse dans l’export.

### Retrouver un passage depuis les remarques

Dans le panneau **Remarques**, cliquez sur un commentaire Word enregistré ou utilisez l’action
**Passage** au clavier. Lorsque le DAL est ouvert dans Word intégré et le commentaire est
identifié sans ambiguïté, Word sélectionne et affiche le passage annoté, sans modifier le
document. Après une modification dans Word, utilisez **Ctrl+S** puis **Actualiser les
commentaires Word**. Les remarques locales sans lien Word, commentaires sans extrait et
correspondances ambiguës ne provoquent aucun déplacement.

Les commentaires Word enregistrés restent lisibles si Word n’a pas renseigné leur date.
La fiche Excel laisse alors la date vide. Si le DOCX ne peut pas être lu entièrement, le
panneau indique le type d’échec et un code `DOCX-…` que vous pouvez transmettre seul.
L’export ne reprend pas une liste de commentaires incomplète.

En cas de lecture partielle, les commentaires lisibles restent consultables. Leur accès
au passage Word reste possible si le lien peut être vérifié. Pour un DAL, **Exporter
la fiche partielle…** confirme le nombre d’entrées exclues et ajoute une feuille
« Informations » au classeur, sans modifier la feuille Detail. Un fichier inaccessible
ou une campagne incomplète ne sont pas exportés de cette manière.
