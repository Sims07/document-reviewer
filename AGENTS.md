# AGENTS.md — Contrat de contribution

Ces règles s'appliquent aux humains et agents IA. Les conventions détaillées sont versionnées dans `docs/`. Lire `docs/PROJECT.md` pour le besoin et les ADR pour les décisions. Ne pas copier un domaine métier d'un autre projet. Si une règle est inapplicable ou contradictoire, signaler le conflit et faire arbitrer avant de l'assouplir.

## Règles non négociables
- Toute évolution passe par une branche dédiée, une PR et une CI verte sur le dernier SHA. Relire le diff après le vert, corriger et relancer au besoin. Fusion autorisée pour le périmètre demandé après validation complète et respect des protections. Pas de push direct sur main ni contournement des checks.
- Ajouter les tests adaptés dans la même PR que le changement. Choisir le niveau le plus bas capable de prouver le comportement. Aucun test supprimé, ignoré ou affaibli pour masquer une régression. Documentation seule : vérifier liens, cohérence et contrôles doc disponibles.
- Préserver l'architecture hexagonale et les API publiques des contextes. Domaine indépendant de Qt, React, I/O, stockage et fournisseurs. Composition des adaptateurs au composition root. Pas de cycles ni de `shared` fourre-tout.
- Python 3.11 et mypy strict pour le desktop, TypeScript strict pour le prototype web historique ; éviter `any`, assertions non justifiées, erreurs avalées, duplications et complexité non nécessaire. Valider les entrées externes. Préférer des dépendances maîtrisées et des builds reproductibles.
- Toute UI utilise le Design System ; pas de style de contrôle redéfini dans un écran métier, ni de thème nouveau non demandé. États accessibles, responsive et asynchrones explicites. Exemples de composants et tests à jour.
- Aucun secret, donnée privée, fixture réelle ou transfert cloud non autorisé. Les logs et exports sont minimisés et expurgés. Les workflows PR ne disposent que des permissions nécessaires.
- Ne pas introduire de fonctionnalité non demandée. Mettre à jour architecture, ADR, README et contrats touchés. Les risques, hypothèses et points non testés sont visibles dans la PR.

## Confidentialité spécifique à Document Reviewer
- Interdiction de publier des DAL, ADR, captures, exports, URL internes, identifiants, cookies, jetons ou chemins professionnels réels dans GitHub, y compris commits, branches, PR, issues, CI et releases. Utiliser uniquement des fixtures synthétiques et des URL réservées telles que `https://example.invalid`.
- Stockage des documents, liens et relectures uniquement sur le poste professionnel autorisé, hors du dépôt et des dossiers synchronisés non autorisés. Aucun transfert vers un service externe, IA cloud ou télémétrie sans validation explicite et autorisation professionnelle.
- Respecter les protections des sites et du poste ; ne jamais désactiver TLS, isolation, sandbox ou sécurité web pour faire fonctionner une intégration. Tests réels exclusivement sur le poste autorisé, sans publication de traces sensibles.
- Appliquer les exigences détaillées dans [Sécurité et observabilité](docs/SECURITY_AND_OBSERVABILITY.md).

## Références
- [Cadrage du projet](docs/PROJECT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Stack et reproductibilité](docs/TECH_STACK.md)
- [Qualité et tests](docs/QUALITY_AND_TESTING.md)
- [Design System et UX](docs/DESIGN_SYSTEM.md)
- [Sécurité et observabilité](docs/SECURITY_AND_OBSERVABILITY.md)
- [Livraison et CI/CD](docs/DELIVERY.md)
- [Décisions d'architecture](docs/adr/0000-template.md)

## Definition of Done
Critères d'acceptation prouvés ; tests et documents adaptés ; contrôles requis verts sur le SHA courant ; relecture complète après le vert ; aucune régression connue bloquante ; fusion confirmée ; déploiement vérifié uniquement si demandé. Si un contrôle manque, le signaler, ne pas annoncer un succès. Le rapport final contient liens, SHA, preuves et risques.
