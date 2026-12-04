# ADR-0011 — Word natif et DAL original

- Statut : adopté, décision révisée le 4 décembre 2026 à la demande du relecteur.
- Liens : [ADR-0006](0006-document-reader.md), [ADR-0008](0008-local-campaign-storage.md), [ADR-0012](0012-word-comments.md), [POC B](https://github.com/Sims07/document-reviewer/pull/23).

## Décision

Ouvrir le DAL original via l'association DOCX Windows dans le panneau Document.
Ne créer aucune copie de relecture et ne pas appliquer le filtre de champs du
lecteur passif. Word et Windows conservent leurs protections et dialogues
habituels. Le relecteur peut enregistrer directement ses modifications et
commentaires dans le DAL. Les anciennes copies ne sont ni effacées ni fusionnées.

Reprendre le rattachement du POC B : refuser les autres fenêtres Word visibles,
capturer les fenêtres préexistantes, rechercher une nouvelle fenêtre OpusApp
correspondant au nom du fichier, puis intégrer le HWND avec Qt et vérifier
son rattachement. Le nom original n'est plus un identifiant unique généré :
refuser les correspondances ambiguës et ne pas ouvrir simultanément un autre
document Word. La recherche est bornée à 60 secondes.

Fermer normalement Word ou le détacher avant de changer de DAL. Actualiser
l'empreinte après la fermeture ou le détachement et avant de terminer le DAL.
Une modification du contenu reste une nouvelle révision ; les ancrages locaux
anciens restent soumis à vérification. Les commentaires Word sont lus depuis
le fichier original enregistré.

Une réduction avec Word intégré détache la fenêtre native sans fermer ni
enregistrer le document. Le bouton système Windows est traité avant que Qt
masque son conteneur natif ; une transition de fenêtre donne un filet de sécurité
aux autres chemins de réduction. En cas d’échec, Document Reviewer reste visible.
Une ouverture différée attend le retour de la fenêtre. La réintégration est
explicite et ne réutilise que la fenêtre détachée de ce DAL et du même processus,
sans recherche approximative ni enregistrement du handle sur disque.

## Recette

Sur Windows autorisé, ouvrir un DOCX synthétique avec des champs usuels puis
un DAL autorisé. Vérifier ouverture, ruban, redimensionnement, focus, commentaire,
Ctrl+S, réouverture du fichier original, FDL, détachement et changement de DAL.
Vérifier l'absence de nouvelle copie. Ne pas publier de documents réels.

Pour un départ explicite (changer de DAL, revenir à la liste, fermer ou
redémarrer), l’adaptateur Word réutilise le modèle objet de la fenêtre intégrée
ou détachée connue. Il vérifie l’identité native et le chemin complet, demande à
Word d’enregistrer le document puis vérifie sa fermeture avant de poursuivre.
Il ne quitte jamais Word et ne ferme aucun autre document. Les appels Word se
font hors du thread d’interface ; un refus ou une fermeture non confirmée bloque
la transition. La réduction de l’application reste un détachement sans sauvegarde.
