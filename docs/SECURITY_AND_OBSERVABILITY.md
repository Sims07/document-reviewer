# Sécurité, confidentialité, résilience et observabilité

## Sécurité by design
Classer les données, documenter flux, frontières de confiance, menaces et rétention. Minimisation et local-first lorsque justifié ; cloud et télémétrie seulement après décision explicite et transparente. Un navigateur ne peut pas protéger un secret serveur : ne pas embarquer de clé dans un bundle ni considérer IndexedDB comme coffre-fort. CORS n'est pas une authentification ; HTTPS, origines explicites, moindre privilège. Valider schémas/tailles/types aux entrées (fichiers, réseau, stockage, IA), encoder les sorties, traiter HTML/Markdown non fiable sans exécution. Dépendances auditées, secrets scannés, licences vérifiées, corrections tracées. Pas de vraies données utilisateur dans tests, issues, artefacts ou Storybook.

Pour GitHub Actions : permissions minimales (lecture par défaut pour PR), séparation des workflows de déploiement, secrets non exposés au code non fiable, actions tierces contrôlées et idéalement épinglées au SHA, pas de `pull_request_target` exécutant une branche non fiable. Examiner alertes de dépendances, documenter les exceptions temporaires avec responsable et échéance. Ne pas confondre absence d'alerte et audit de sécurité complet.

## Confidentialité spécifique à Document Reviewer

Le dépôt est destiné au code et à la documentation génériques, jamais aux données professionnelles. Considérer tout DAL, ADR, contenu des référentiels, URL interne, identifiant métier, chemin de fichier réel et résultat de relecture comme confidentiel par défaut, en attendant la classification officielle.

- Aucune donnée réelle dans GitHub, même sur une branche privée ou temporaire : commits, PR, commentaires, issues, captures, rapports, fixtures, logs, artefacts et releases. Utiliser des exemples synthétiques et des domaines réservés (`example.invalid`). Ne pas transmettre de données réelles aux agents de développement.
- Saisir les URL internes à l'exécution ; ne pas les coder en dur ni les versionner. Stockage local hors du répertoire Git et de tout dossier synchronisé sans autorisation. Exclure les données locales du packaging. Contrôler les fichiers suivis et le contenu des diagnostics avant partage ; un gitignore seul ne suffit pas.
- Ne pas modifier le DAL original ; import et consultation en lecture seule. Pas de transfert cloud, télémétrie, crash reporting distant, synchronisation ou IA distante sans décision explicite et autorisation professionnelle. Les seules communications métier du MVP sont celles nécessaires à la navigation vers les sources autorisées et leur authentification.
- Ne pas stocker les mots de passe dans le modèle métier. Confier l'authentification au mécanisme approuvé ; profils de navigation dédiés et protégés par le compte OS, politique de rétention et effacement des données de session. Ne pas exporter cookies, jetons ni URL sensibles. Documenter les limites du chiffrement et la protection du poste ; aucun secret dans les journaux.
- Les sauvegardes éventuelles restent sur des supports ou emplacements professionnels autorisés. Prévoir purge et suppression des données locales. Aucun envoi automatique de documents ou de rapports.
- Tests CI uniquement avec documents et serveurs fictifs ; tests d'intégration réels sur poste autorisé, sans capture ni export réel vers GitHub. Vérifier l'absence de fuite dans logs, rapports de test et artefacts ; limiter les diagnostics à des catégories et identifiants techniques non sensibles.
- En cas d'exposition accidentelle : interrompre la diffusion et appliquer le processus de sécurité de l'organisation ; ne pas considérer la suppression du dernier commit comme suffisante.

### Prototype Desktop Electron — exigences de sécurité

Electron est un candidat à évaluer, pas une stack définitivement adoptée. Utiliser des vues distantes isolées (WebContentsView), avec `nodeIntegration: false`, `contextIsolation: true`, `sandbox: true`, `webSecurity: true` et sans preload privilégié ni API IPC exposée aux pages distantes. Séparer le renderer local des vues web ; valider les appels IPC et leurs émetteurs. Refuser les permissions par défaut, limiter les navigations et fenêtres aux origines autorisées configurées localement (y compris les redirections SSO nécessaires), interdire les protocoles dangereux et conserver la validation des certificats TLS. Aucun contournement des politiques d'entreprise, de l'authentification ou des protections de framing. En cas de blocage, ouvrir la source dans le navigateur professionnel approuvé. Ne pas extraire automatiquement le contenu des sites sans autorisation. Choisir une version Electron maintenue et épinglée ; tester les frontières de sécurité sur des pages synthétiques.

Référence : [Guide de sécurité Electron](https://www.electronjs.org/docs/latest/tutorial/security).

## Résilience
Timeout et annulation explicites, retries bornés avec backoff/jitter seulement si opération sûre/idempotente ; distinguer erreur réseau, statut HTTP, contrat invalide, erreur métier et annulation. Aucun retry infini ni succès fictif. Préserver résultats partiels valides et isoler les erreurs. Versionner formats et migrations ; sauvegarde, vérification restauration et procédure de récupération pour stockage persistant. Tester échec, reprise, incompatibilité et limite de taille.

## Observabilité utile
Logs structurés avec intention lisible, identifiant de corrélation, étape, résultat, durée et catégorie d'erreur. Métriques adaptées au besoin : latence, taux d'échec, volume, ressources. Valeur absente distincte de zéro. Ne pas inventer métriques non exposées. Diagnostic local/export expurgé lorsque utile ; accès explicite, rétention bornée, purge, aucun secret, payload/image brute ou donnée personnelle par défaut. Les traces sensibles éventuelles sont une option documentée, pas de collecte systématique. UI utilisateur : erreur claire et action ; détails techniques séparés.

## Extension IA (optionnelle)
Port fournisseur ; implémentations locales/distantes interchangeables. Versionner prompts et contrats, valider sorties structurées, ne pas confondre HTTP 200 et résultat valide. Traiter documents et réponses comme données non fiables (injection de prompt) ; limiter outils et autorisations. Timeout, cancellation, budget, fallback explicite, résultats partiels et validation humaine pour décision à enjeu. Tests CI sur fixtures synthétiques et doubles déterministes, tests réels séparés et explicitement autorisés ; comparer qualité, latence, coût et configuration sans inventer les mesures.
