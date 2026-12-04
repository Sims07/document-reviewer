# POC Word natif OLE — recette Windows

Expérience isolée, pas de modification du lecteur, du stockage ni des DAL. Elle
utilise QtAxContainer du PySide6 déjà installé (6.12.1 dans le verrou actuel).
Aucune installation supplémentaire et aucune modification de politique Office/Windows.
Ne pas utiliser de document professionnel. Le POC génère son propre DOCX sans macro,
relation externe ni champ. Word reste soumis aux politiques du poste.

## Exécution

Sur le poste autorisé, fermer ou enregistrer les autres documents Word avant le test.
Copier Test-Word-OLE.cmd et word_ole.py à côté de Start.cmd de Document Reviewer,
puis double-cliquer sur Test-Word-OLE.cmd. Dans le dépôt, ils peuvent aussi être lancés
depuis le dossier experiments si le venv est dans desktop/python.

1. Cliquer sur Ouvrir Word intégré. Vérifier visuellement que le document est réellement
   dans le panneau, et non dans une fenêtre Word externe.
2. Sélectionner une phrase puis Ctrl+Alt+M ; saisir et publier un commentaire fictif.
   Noter si le ruban, le menu contextuel et les commentaires modernes sont accessibles.
3. Déplacer le séparateur, cliquer dans le panneau fictif puis revenir dans Word.
4. Essayer Ctrl+S puis Vérifier les fichiers enregistrés ; essayer également
   Enregistrer une copie, qui tente SaveAs2 via OLE. Un résultat None est un échec
   de lecture ou un fichier absent, pas une preuve d'enregistrement.
5. Fermer le POC normalement. Ouvrir la copie ou le fichier fictif dans Word
   indépendamment et vérifier la présence du commentaire et son ancrage.
   Vérifier qu'aucun autre document Word n'a été fermé.
6. Supprimer le dossier temporaire indiqué après fermeture de Word.

Retour attendu : intégré oui/non, commentaire oui/non, enregistrement et réouverture
oui/non, focus/redimensionnement et stabilité. Ne partager que ces catégories,
sans chemin local, identité, document ou capture réelle.

Limites : setControl peut réussir sans interface utilisable ; SaveAs2 peut être
indisponible dans le contexte OLE. Les tests automatiques vérifient uniquement le
DOCX synthétique et le comptage sur disque, pas Word ni les commentaires modernes.
L'appel OLE synchrone peut bloquer le POC ; il est volontairement séparé du processus
principal. Ne pas forcer l'arrêt de WINWORD.EXE. Aucune intégration métier ni
modification du contrat de lecture seule des DAL à ce stade.

Références : [Qt setControl](https://doc.qt.io/qt-6/qaxbasewidget.html),
[exemple Qt for Python](https://doc.qt.io/qtforpython-6/examples/example_axcontainer_axviewer.html),
[activation OLE](https://learn.microsoft.com/windows/win32/com/implementing-in-place-activation).
