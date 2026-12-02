# Recette PWA — Document Reviewer 0.2.0

## Utilisation

Le prototype Electron est remplacé par une PWA suite au blocage SmartScreen. Aucun exécutable ni installation Node.js pour l'utilisateur. Ouvrir l'URL HTTPS du déploiement statique validé dans Edge, si le site est autorisé. L'installation PWA via le menu Applications d'Edge est facultative et dépend des politiques du poste. Ne pas modifier ces politiques.

- Choisir un DOCX fictif depuis le disque (20 Mio maximum). Il est lu en mémoire ; aucune copie persistante. L'original reste accessible dans l'Explorateur Windows.
- Saisir les URL uniquement sur le poste autorisé. Ouvrir chaque source dans le navigateur ; positionner les fenêtres avec les fonctions Windows/Edge approuvées.
- Essayer le mode intégré si nécessaire. Certains sites bloquent les iframes ou exigent une session inaccessible à un iframe sandboxé. Le message signifie seulement qu'une ouverture est demandée ; aucune vérification automatique du succès.
- Tester l'affichage, les connexions, le redimensionnement, le retrait du document et la réouverture hors ligne de l'interface (les sources web exigent le réseau).
- Ne partager que des résultats génériques, jamais les liens, documents, captures ou identifiants professionnels. Utilisation de données réelles uniquement après autorisation de l'organisation, y compris autorisation du code hébergé.

## Développement

```sh
npm ci
npm run build
npm run preview
```

Le build inclut le manifeste, les icônes et le service worker. Seuls les assets statiques sont mis en cache. Fermer tous les onglets de l'application puis rouvrir pour activer une nouvelle version du service worker. Aucun stockage du DAL ou des liens à ce stade. La commande dev est réservée au développement ; tester la PWA via preview.

## Publication

Le workflow de validation construit le site générique et publie un artefact statique. GitHub Pages doit être configuré avec GitHub Actions comme source dans Settings > Pages pour permettre le déploiement depuis main. Pas de document, URL privée, configuration locale ou traces dans l'artefact. Vérifier l'URL effective et l'accès après déploiement. Aucun déploiement de données professionnelles.

## Installation dans Edge

L'identifiant de manifeste est explicitement `/document-reviewer/` (relatif à l'origine), distinct des autres applications hébergées sur la même origine. Le démarrage et le scope restent relatifs au dossier du manifeste. La CI vérifie l'identité, les icônes et les erreurs d'installabilité Chromium en plus des tests existants. Sur Edge, ouvrir l'URL avec le slash final, puis utiliser le menu Applications ou l'icône d'installation si proposée. En cas d'absence, consulter les erreurs du manifeste dans DevTools > Application > Manifest ; ne pas effacer globalement les données de l'origine partagée, ni désinstaller les autres PWA. La disponibilité du bouton dans le profil Edge réel reste à vérifier.
