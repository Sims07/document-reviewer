# Prompt Work — Initialisation d'un nouveau projet

Dépôt cible : URL à renseigner dans le projet ChatGPT.
Besoin métier : lire `docs/PROJECT.md` et la demande utilisateur.

Tu dois initialiser un nouveau produit en appliquant les standards du Software Engineering Starter Kit. Le projet est indépendant de Companion Correcteur : ne pas copier ses fonctionnalités, son modèle métier, ses écrans, sa palette ou ses données. Lire AGENTS.md et tous les docs pertinents. Vérifier l'état réel du dépôt ; si non vide, préserver les fichiers existants, adapter et faire valider les choix incompatibles. Les lots ci-dessous sont une proposition de réalisation, pas des travaux déjà effectués.

## Lot 1 — Socle technique et qualité (priorité haute)
Prérequis : dépôt GitHub cible accessible, cadrage et profil technique retenus. Créer une branche et une PR. Si le référentiel documentaire est absent, l'ajouter dans cette PR à partir du kit.

- Pour le profil web : initialiser TypeScript strict, React, Vite et npm avec versions compatibles vérifiées, Node déclaré, lockfile, `.gitignore`, README, scripts de lint/format/typecheck/build/test.
- Installer et configurer Vitest, couverture globale et cœur, Playwright Chromium/WebKit, contrôle de découverte des suites, contrôles d'architecture exhaustifs (imports et cycles, tests de cas permis/interdits). Définir les seuils dans un ADR et la configuration effective. Ne pas afficher un taux de couverture fictif : établir les métriques dès le premier code métier testé.
- Structure hexagonale minimale et composition root. Une tranche verticale de démonstration neutre et utile au métier si le besoin est connu ; sinon un smoke test d'application et des fixtures de test de l'architecture. Ne pas créer de faux domaines pour remplir l'arborescence.
- GitHub Actions : installer avec npm ci, exécuter tous les checks applicables, publier rapports et preuves ; moindre privilège. Configurer protections si autorisé, documenter toute opération manuelle. Vérifier un pipeline qui échoue réellement quand un test/check échoue (contrôles négatifs isolés sans laisser main rouge).
- ADR initiaux : stack, frontières et contraintes ; README de démarrage, commandes et procédures.

Acceptation : installation reproductible, scripts effectivement présents, tests découverts, frontières gardées, PR verte sur HEAD, relecture puis fusion. Si impossible, rapport de blocage. Aucun pipeline fictif ni check requis désactivé.

## Lot 2 — Design System et shell applicatif
Prérequis : lot 1 fusionné. Uniquement pour projet UI.

- Définir direction visuelle adaptée au produit, tokens sémantiques, thème initial, composants natifs mutualisés et états. Shell léger, responsive, clavier, focus, contrastes et erreurs.
- Storybook avec styles réels, stories des états, addon a11y ; build en CI. Tests composants et parcours E2E critiques, captures sur échec. Contrat asynchrone partagé, testé (double lancement, erreur, annulation et reprise lorsque pertinent).
- Vérifier aucune redéfinition des contrôles dans feuilles métier, aucun thème nouveau non demandé.

Acceptation : composants réutilisables, stories et tests pertinents, CI verte, relecture, fusion.

## Lot 3 — Profil opérationnel et première fonctionnalité verticale
Prérequis : lot 1 fusionné ; lot 2 également si UI et si la fonctionnalité utilise ses composants. La configuration technique de déploiement peut avancer en parallèle du lot 2 sur des fichiers distincts, avec coordination CI. Ne pas lancer deux PR concurrentes sur les mêmes contrats.

- Implémenter une première fonctionnalité du cadrage, traversant UI/cas d'usage/domaine/port/adaptateur seulement selon besoin. Tests invariants, contrats et parcours. Diagnostic et erreurs exploitables.
- Activer stockage/PWA/IA uniquement si requis, derrière ports avec migrations, sauvegardes et contraintes de sécurité adaptées. Ne pas introduire cloud/télémétrie sans validation.
- Déploiement cible si validé (Pages ou autre), version visible, smoke test et rollback documenté. Aucun déploiement public de données ou services privés.

Acceptation : valeur métier concrète, critères prouvés, tests adaptés, CI verte, relecture, fusion, déploiement vérifié si demandé.

## Instructions de livraison pour chaque lot
Suivre AGENTS.md : branche dédiée, PR, vérification des checks requis sur le SHA le plus récent, correction des échecs, relecture après vert puis fusion autorisée dans le périmètre. Refaire CI/relecture après tout changement. Ne jamais annoncer terminé si les contrôles ne sont pas prouvés. Si un blocage subsiste, fournir le lien de la PR, le SHA, les logs utiles et l'action restante. Ne pas promettre un traitement en arrière-plan.
