# Prototype Electron — essai sur Windows

Statut : historique, prototype remplacé par la [PWA](PWA_PROTOTYPE.md) après blocage SmartScreen. Ne pas utiliser sur le poste bloqué. Un paquet est disponible uniquement si le workflow Electron prototype a réussi et publié son artefact Windows. Le choix définitif de plateforme dépend du test sur poste autorisé.

## Mode utilisateur recommandé

Produire un paquet Windows portable (ZIP contenant l'application et ses dépendances), à partir d'une version maintenue et épinglée d'Electron. Distribuer uniquement les binaires génériques et leurs sommes de contrôle ; vérifier provenance et intégrité. La signature et les exigences du poste sont à valider avant diffusion. Aucun document, lien professionnel, profil ni donnée locale dans le paquet.

Après publication et autorisation professionnelle : ouvrir le workflow Electron prototype dans l’onglet Actions, télécharger l’artefact document-reviewer-windows-x64 d’un run validé, extraire l’archive d’artefact puis le ZIP qu’elle contient, vérifier son SHA-256 avec Get-FileHash, décompresser dans un dossier autorisé, lancer Document Reviewer.exe, sélectionner un DOCX synthétique, saisir les deux URL uniquement dans l'application. Les origines SSO supplémentaires sont saisies localement, sans chemin ni identifiants. Le prototype refuse les popups et les origines non autorisées ; les sessions sont temporaires. Aucun Node.js ni Git requis pour l'exécutable empaqueté. Ne jamais désactiver les protections Windows, proxy, antivirus ou certificats pour exécuter le prototype ; demander un canal approuvé si bloqué.

## Mode développeur

Préinstaller Git et la version Node.js LTS retenue dans le futur fichier de version du dépôt, via les canaux autorisés. Vérifier `node --version`, `npm --version`, `git --version` dans PowerShell Windows. Après livraison du prototype et de son lockfile :

```powershell
git clone https://github.com/Sims07/document-reviewer.git
cd document-reviewer
npm ci
npm run dev
```

Le script `dev` construit puis lance le prototype ; Electron est une dépendance locale épinglée. Pas d’installation globale. Les téléchargements npm et Electron doivent respecter le proxy et les règles de l'organisation.

## Recette de faisabilité

Commencer avec DOCX et pages synthétiques, puis, uniquement si autorisé, tester les sites professionnels et un document autorisé localement. Vérifier :

- affichage du DOCX, tableaux, images, en-têtes et historique ; limites de fidélité et ouverture native de secours ;
- deux vues web indépendantes, navigation, redimensionnement, ouverture dans le navigateur approuvé ;
- SSO, redirections, MFA, proxy, certificats et reconnexion après redémarrage, sans affaiblir les protections ;
- isolation du contenu web, refus des permissions par défaut, impossibilité d'accès aux fichiers locaux et aux API privilégiées depuis les pages distantes ;
- saisie des URL à l'exécution, effacement des données locales et absence de données réelles dans les logs, captures, exports, commits et artefacts.

Consigner uniquement les résultats génériques (réussi, bloqué, non testé et catégorie de blocage expurgée). Si un site refuse le navigateur embarqué, utiliser le navigateur professionnel approuvé. Si l'exécution d'Electron est interdite, réévaluer les options autorisées. Le prototype n'extrait pas le contenu des sites et ne comporte ni IA ni télémétrie.

## Références

- [Installation Electron](https://www.electronjs.org/docs/latest/tutorial/installation)
- [Prérequis](https://www.electronjs.org/docs/latest/tutorial/tutorial-prerequisites)
- [Packaging](https://www.electronjs.org/docs/latest/tutorial/tutorial-packaging)
- [Sécurité Electron](https://www.electronjs.org/docs/latest/tutorial/security)
- [Règles de confidentialité du projet](SECURITY_AND_OBSERVABILITY.md)
