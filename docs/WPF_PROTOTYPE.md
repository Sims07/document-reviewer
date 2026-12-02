# Recette WPF — prototype 0.4.0

Sur le poste autorisé, télécharger le paquet **document-reviewer-wpf-0.4.0** depuis un run GitHub Actions validé du workflow WPF feasibility. Extraire entièrement dans un dossier professionnel local non synchronisé. Le paquet contient le script et les bibliothèques Microsoft vérifiées ; aucun exécutable applicatif. Ne pas modifier SmartScreen, App Control, la politique PowerShell ou les marques de provenance.

Dans Windows PowerShell 5.1 x64 (STA), se placer dans le dossier extrait puis exécuter :

```powershell
.\Start-DocumentReviewer.ps1 -CheckPrerequisites
.\Start-DocumentReviewer.ps1
```

Si le script ou les bibliothèques sont refusés, arrêter et consulter la DSI. Aucune exécution avec Bypass. Le runtime Edge WebView2 doit déjà être présent.

Tester d'abord avec des sources fictives autorisées, puis sur poste autorisé avec les deux référentiels (URL saisies localement). Ajouter uniquement les origines SSO autorisées si nécessaire. Vérifier les deux chargements, authentifications, redimensionnement et fermeture. Les vues ont des profils distincts et ne partagent pas les cookies du navigateur Edge. Les fenêtres secondaires sont refusées : un SSO qui en dépend peut ne pas fonctionner. Les URL restent en mémoire, mais WebView2 utilise des fichiers de profil sous LocalAppData/DocumentReviewer/Sessions ; la suppression à la fermeture est tentée, les résidus doivent être purgés après fermeture des processus conformément aux règles du poste.

Le panneau DAL est volontairement vide. Aucun import de document réel à ce stade. Ne partager que des statuts génériques, jamais les URL, captures, identifiants ou traces réels. La PWA demeure inchangée.
