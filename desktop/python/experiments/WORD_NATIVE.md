# POC B — Fenêtre Word native hébergée dans Qt

Indépendant du POC OLE (PR #22) : l'objet OLE affichait le texte et permettait
sa sélection, mais le ruban était absent et les commentaires non validés.
Ce test utilise l'association DOCX Windows, recherche une nouvelle fenêtre
Word de classe OpusApp avec le nom unique du document fictif et tente
QWindow.fromWinId / QWidget.createWindowContainer. Aucun changement de
dépendance, de registre, de sécurité Office ou de contrat métier.
Le POC autonome utilise les widgets Qt standards : il ne dépend pas du Design
System ni de la version de Document Reviewer installée. Les écrans métier
restent soumis au Design System partagé.

## Recette sur le poste autorisé

1. Fermer normalement le POC A et toutes les fenêtres Word après avoir sauvegardé
   leur contenu. Les fenêtres techniques masquées de Word ne bloquent pas le
   lancement, mais tous les handles préexistants restent exclus du rattachement.
   Ne pas tuer WINWORD.EXE. Ne pas utiliser de DAL réel.
2. Copier Test-Word-Native.cmd et word_native.py à côté de Start.cmd de
   Document Reviewer. Double-cliquer sur Test-Word-Native.cmd.
3. Cliquer sur Ouvrir Word et intégrer. La recherche est bornée à 60 secondes ;
   si une boîte de dialogue apparaît, la traiter normalement sans modifier
   les politiques du poste. Si le DOCX est associé à un autre programme,
   le test ne peut pas capturer Word.
4. Le contrôle de rattachement vérifie aussi la racine native Windows, avec
   un délai borné de cinq secondes. Si la parenté n'est pas confirmée, le POC
   affiche un avertissement, sans présumer du résultat visuel.
   Vérifier visuellement que le ruban Word, le document et les commandes de
   révision sont dans le panneau. Sélectionner une phrase, Ctrl+Alt+M,
   saisir puis publier un commentaire fictif. Ctrl+S pour enregistrer.
5. Cliquer sur Vérifier les commentaires enregistrés. Si le fichier est
   verrouillé, détacher Word, enregistrer et fermer dans Word puis revérifier.
6. Tester le séparateur, la maximisation, les menus contextuels, les dialogues
   Word et les allers-retours clavier/souris avec le panneau fictif.
7. Cliquer sur Détacher Word. Vérifier que la fenêtre Word indépendante est
   à nouveau utilisable et que le commentaire est conservé. Fermer Word
   normalement, puis le POC. Supprimer le dossier temporaire fictif indiqué.

Si le rattachement échoue, Word reste ouvert et le test n'essaie pas de
contourner une protection. Si le détachement échoue, le POC refuse sa fermeture
normale pour éviter de détruire une fenêtre encore rattachée. Ne pas forcer
l'arrêt de Word ; demander une assistance locale si nécessaire. Une fermeture
brutale peut perturber le processus Word. Ne pas ouvrir d'autres documents
dans Word pendant cette expérience.

Retour attendu : ruban, sélection, commentaire publié, enregistrement sur disque,
redimensionnement, focus, détachement et fermeture. Ne partager que des
résultats génériques sans document ni données professionnelles.

Les tests automatisés portent sur le filtrage des fenêtres et le fichier
synthétique et le démarrage du script copié hors du dépôt sous Windows,
pas sur l'intégration inter-processus réelle. Qt et Windows
documentent des limites de focus, géométrie et DPI ; la compatibilité n'est
pas présumée. Le POC ne ferme ni ne tue Word, ne touche pas aux DAL, campagnes,
SQLite ou référentiels et ne modifie pas le lecteur actuel.

Références : [Qt foreign windows](https://doc.qt.io/qt-6/mixing-qt-with-other-ui-toolkits.html),
[QWidget](https://doc.qt.io/qt-6/qwidget.html),
[Win32 SetParent](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setparent).
