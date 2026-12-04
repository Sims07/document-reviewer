# ADR-0010 — Mise à jour intégrée du desktop

- Statut : accepté.

Le ZIP portable et Python 3.11 restent la distribution. Les releases publiques validées
sur main fournissent un numéro de build monotone et le digest SHA-256 de leur unique ZIP.
Le module technique updates est distinct des contextes métier. Le shell affiche l'état
de recherche, téléchargement, annulation et réessai via le Design System.
La barre d’état affiche la version du ZIP actif et le numéro de build. Les notes de
la version proposée s’affichent en texte brut avant confirmation du téléchargement.
Les échecs de recherche affichent un diagnostic prédéfini sans détail réseau brut.

Le lanceur initial reste stable et possède le contrat build.json, .pending-update et
.active-build. Il empêche les instances concurrentes de la même installation, conserve
les versions précédentes et n'active un candidat qu'après installation éventuelle de
dépendances verrouillées et smoke test avec une base temporaire. Les adaptateurs SQLite
ferment leurs connexions après chaque transaction pour permettre son nettoyage sous
Windows. Pas d'élévation de
privilèges, pas de réécriture du code en cours d'exécution. Le profil de données métier
reste indépendant. La restauration après migrations réelles relève de la procédure
de sauvegarde ; aucune rétrogradation automatique de la base.

Les requêtes HTTPS concernent exclusivement le dépôt public et les hôtes GitHub de
distribution. Aucun jeton ni donnée métier. Le manifeste statique `update.json` est joint au ZIP avant publication de la release.
Le client lit uniquement `/releases/latest/download/update.json`, sans API REST ni token.
Le digest est une vérification d'intégrité
calculée sur le ZIP validé par la CI et ne protège pas contre une compromission du compte de publication.
Le contrôle des chemins, tailles et types d'entrées ZIP précède l'extraction. Le
mécanisme ne doit pas être utilisé si le poste ou l'organisation interdit le canal.

Le raccourci Bureau est créé explicitement par l’adaptateur Windows du lanceur graphique.
Il pointe vers `Start.cmd` du dossier initial, jamais vers une version dans `.versions`.
Son icône est générée à partir du Design System dans le dossier initial, sans modifier
le format des archives ni le stockage métier.
