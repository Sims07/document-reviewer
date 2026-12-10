# Sécurité, confidentialité, résilience et observabilité

## Frontières desktop

Word Desktop ouvre le DAL original à son emplacement, à la demande du relecteur.
Les politiques Office et Windows du poste continuent de s’appliquer, sans
modification des métadonnées de sécurité, sans validation passive du contenu
et sans copie. Les enregistrements explicites modifient le DAL original.
Voir [ADR-0011](adr/0011-native-word-review.md).

Chaque profil WebEngine de référentiel en mémoire limite ses requêtes et navigations à des origines HTTPS approuvées. Les réglages avancés enregistrent localement par référentiel l’adresse du site principal et celle des sites supplémentaires explicitement approuvés. Dans SQLite, les autorisations contiennent uniquement les noms de référentiel et les hôtes et ports approuvés, avec un indicateur pour le site principal. Une adresse de page explicitement autorisée pendant la consultation et une référence métier restaurée peuvent ouvrir leur site pour le DAL courant. Les origines supplémentaires bloquées sont présentées dans le panneau sous forme d’adresse de site. Leur examen et leur approbation restent des actions explicites, distinctes d’une actualisation. Retirer un site des paramètres révoque son autorisation persistante. Un lien métier confirmé ou une autorisation temporaire en cours garde sa portée propre. Les permissions, certificats TLS invalides, certificats client, téléchargements, sélecteurs de fichiers et fenêtres secondaires sont refusés. Aucun pont WebChannel n’est installé. Les politiques système et web restent actives. L’examen d’un blocage affiche localement l’origine seule. Les journaux et diagnostics partageables excluent les chemins, adresses et jetons.

## Sécurité by design
Classer les données, documenter flux, frontières de confiance, menaces et rétention. Minimisation et local-first lorsque justifié ; cloud et télémétrie seulement après décision explicite et transparente. Un navigateur ne peut pas protéger un secret serveur : ne pas embarquer de clé dans un bundle ni considérer IndexedDB comme coffre-fort. CORS n'est pas une authentification ; HTTPS, origines explicites, moindre privilège. Valider schémas/tailles/types aux entrées (fichiers, réseau, stockage, IA), encoder les sorties, traiter HTML/Markdown non fiable sans exécution. Dépendances auditées, secrets scannés, licences vérifiées, corrections tracées. Pas de vraies données utilisateur dans tests, issues, artefacts ou Storybook.

Pour GitHub Actions : permissions minimales (lecture par défaut pour PR), séparation des workflows de déploiement, secrets non exposés au code non fiable, actions tierces contrôlées et idéalement épinglées au SHA, pas de `pull_request_target` exécutant une branche non fiable. Examiner alertes de dépendances, documenter les exceptions temporaires avec responsable et échéance. Ne pas confondre absence d'alerte et audit de sécurité complet.

## Confidentialité spécifique à Document Reviewer

Le dépôt est destiné au code et à la documentation génériques, jamais aux données professionnelles. Considérer tout DAL, ADR, contenu des référentiels, URL interne, identifiant métier, chemin de fichier réel et résultat de relecture comme confidentiel par défaut, en attendant la classification officielle.

- Aucune donnée réelle dans GitHub, même sur une branche privée ou temporaire : commits, PR, commentaires, issues, captures, rapports, fixtures, logs, artefacts et releases. Utiliser des exemples synthétiques et des domaines réservés (`example.invalid`). Ne pas transmettre de données réelles aux agents de développement.
- Saisir les URL internes à l'exécution ; ne pas les coder en dur ni les versionner. Stockage local hors du répertoire Git et de tout dossier synchronisé sans autorisation. Exclure les données locales du packaging. Contrôler les fichiers suivis et le contenu des diagnostics avant partage ; un gitignore seul ne suffit pas.
- L’import ne modifie pas le DAL. La relecture dans Word autorise les modifications et leur enregistrement explicite dans le DAL original. Pas de transfert cloud, télémétrie, crash reporting distant, synchronisation ou IA distante sans décision explicite et autorisation professionnelle. Les seules communications métier du MVP sont celles nécessaires à la navigation vers les sources autorisées et leur authentification.
- Ne pas stocker les mots de passe dans le modèle métier. Confier l'authentification au mécanisme approuvé ; profils de navigation dédiés et protégés par le compte OS, politique de rétention et effacement des données de session. Ne pas exporter cookies, jetons ni URL sensibles. Documenter les limites du chiffrement et la protection du poste ; aucun secret dans les journaux.
- Sur Windows uniquement, le relecteur peut explicitement enregistrer une connexion Confluence dans le Gestionnaire d’identification local. Rien n’est placé dans SQLite, les préférences, les sauvegardes ou les diagnostics ; la session WebEngine reste en mémoire. Le préremplissage est limité à la page HTTPS exacte, déjà autorisée, et au formulaire reconnu ; la validation automatique exige un accord distinct, le formulaire natif et la même instance HTTPS, sans relance automatique après refus ni contournement du SSO ou du MFA. Utiliser uniquement si la politique du poste l’autorise. Voir [ADR-0013](adr/0013-confluence-credentials.md).
- Les sauvegardes éventuelles restent sur des supports ou emplacements professionnels autorisés. Prévoir purge et suppression des données locales. Aucun envoi automatique de documents ou de rapports.
- Le lot 2 stocke dans SQLite locale les noms de produits/campagnes, les chemins locaux des DAL, leurs empreintes SHA-256, statuts, dates et références HTTPS métier explicitement confirmées. La base est sous `QStandardPaths.AppLocalDataLocation`, hors dépôt ; elle n’est pas chiffrée par défaut. Aucune copie de relecture n’est créée. Les copies historiques éventuelles ne sont pas effacées automatiquement. Sauvegardes et restaurations se font application fermée, dans un emplacement professionnel autorisé, selon le [guide Windows](../desktop/python/WINDOWS.md).
- Le contexte `review_findings` conserve dans la même base ses remarques, extraits, identités de relecteur et ancrages. Les fichiers FDL sont produits localement à l’emplacement choisi ; aucun texte de DAL ou commentaire n’est envoyé à GitHub, à une IA ou à un service distant.
- Avant toute association, les URL de connexion et les secrets d’authentification reconnaissables sont refusés. Les paramètres ambigus demandent l’accord de l’utilisateur. L’adresse complète confirmée reste dans SQLite, hors journaux, diagnostics partageables et données d’export FDL. La détection repose sur le protocole, l’origine, les routes et les paramètres reconnaissables. Un secret opaque placé dans un champ métier peut échapper à ces règles. Associer uniquement une page métier après connexion.
- Tests CI uniquement avec documents et serveurs fictifs ; tests d'intégration réels sur poste autorisé, sans capture ni export réel vers GitHub. Vérifier l'absence de fuite dans logs, rapports de test et artefacts ; limiter les diagnostics à des catégories et identifiants techniques non sensibles.
- En cas d'exposition accidentelle : interrompre la diffusion et appliquer le processus de sécurité de l'organisation ; ne pas considérer la suppression du dernier commit comme suffisante.

### Prototype Desktop Electron — exigences historiques

Electron a été écarté pour ce projet, voir [ADR-0002](adr/0002-pwa-platform.md). Pour mémoire : Utiliser des vues distantes isolées (WebContentsView), avec `nodeIntegration: false`, `contextIsolation: true`, `sandbox: true`, `webSecurity: true` et sans preload privilégié ni API IPC exposée aux pages distantes. Séparer le renderer local des vues web ; valider les appels IPC et leurs émetteurs. Refuser les permissions par défaut, limiter les navigations et fenêtres aux origines autorisées configurées localement (y compris les redirections SSO nécessaires), interdire les protocoles dangereux et conserver la validation des certificats TLS. Aucun contournement des politiques d'entreprise, de l'authentification ou des protections de framing. En cas de blocage, ouvrir la source dans le navigateur professionnel approuvé. Ne pas extraire automatiquement le contenu des sites sans autorisation. Choisir une version Electron maintenue et épinglée ; tester les frontières de sécurité sur des pages synthétiques.

Référence : [Guide de sécurité Electron](https://www.electronjs.org/docs/latest/tutorial/security).

### PWA — frontières de confiance

Aucun document ou URL de source en stockage persistant pour le prototype. L'aperçu DOCX est isolé dans un iframe sans scripts ni accès à l'origine ; aucune ressource externe ne doit être chargée par le document. Les pages sources sont ouvertes uniquement dans des fenêtres ou onglets de premier niveau avec noopener/noreferrer, sans permission d'accès aux données de l'application ; leur authentification et leurs protections restent sous contrôle du navigateur et des sites. Ne pas déduire le succès d'une ouverture de la valeur renvoyée par window.open avec noopener. Aucun handle de source n'est conservé ; pas de pilotage après navigation. Les dimensions demandées restent indicatives. Le service worker met en cache exclusivement la liste versionnée des assets statiques publics, avec un scope dédié. Pas de proxy ni de capture des pages. L'hébergement statique ne reçoit pas les documents, mais son code peut évoluer ; utilisation réelle seulement après autorisation professionnelle. Sur une origine partagée, aucune persistance métier à ce stade.

## Résilience
Timeout et annulation explicites, retries bornés avec backoff/jitter seulement si opération sûre/idempotente ; distinguer erreur réseau, statut HTTP, contrat invalide, erreur métier et annulation. Aucun retry infini ni succès fictif. Préserver résultats partiels valides et isoler les erreurs. Versionner formats et migrations ; sauvegarde, vérification restauration et procédure de récupération pour stockage persistant. Tester échec, reprise, incompatibilité et limite de taille.

## Observabilité utile
Logs structurés avec intention lisible, identifiant de corrélation, étape, résultat, durée et catégorie d'erreur. Métriques adaptées au besoin : latence, taux d'échec, volume, ressources. Valeur absente distincte de zéro. Ne pas inventer métriques non exposées. Diagnostic local/export expurgé lorsque utile ; accès explicite, rétention bornée, purge, aucun secret, payload/image brute ou donnée personnelle par défaut. Les traces sensibles éventuelles sont une option documentée, pas de collecte systématique. UI utilisateur : erreur claire et action ; détails techniques séparés.

## Extension IA (optionnelle)
Port fournisseur ; implémentations locales/distantes interchangeables. Versionner prompts et contrats, valider sorties structurées, ne pas confondre HTTP 200 et résultat valide. Traiter documents et réponses comme données non fiables (injection de prompt) ; limiter outils et autorisations. Timeout, cancellation, budget, fallback explicite, résultats partiels et validation humaine pour décision à enjeu. Tests CI sur fixtures synthétiques et doubles déterministes, tests réels séparés et explicitement autorisés ; comparer qualité, latence, coût et configuration sans inventer les mesures.

### Diagnostics desktop locaux

Le journal rotatif (3 fichiers de 256 Kio au maximum environ) conserve les événements
techniques autorisés : ouverture/fermeture de session, marqueur d’arrêt précédent
suspect, réduction/restauration de la fenêtre et demande de fermeture acceptée,
origine Qt de la demande et étape de sortie de l’interface (code numérique seulement),
état de Word limité à des catégories fixes (intégré, en ouverture, inactif, mode séparé réglé)
et résultat du détachement avant réduction,
exception Python sans contenu, sévérité JavaScript par page et terminaison
WebEngine avec codes numériques. Les messages, URL, piles et contenus bruts ne sont
pas enregistrés. Le marqueur d’arrêt est indicatif, pas une preuve de crash natif.
L’export explicite via la barre d’état revalide les catégories autorisées et reste local.
Le démarrage smoke n’écrit pas de diagnostics dans le profil réel. Aucun envoi réseau.
Le journal ne remplace pas un dump natif ni une mesure mémoire du poste.

Le fichier distinct `python-errors.log`, rotatif et borné comme le journal d’événements,
conserve une pile Python structurée pour les exceptions inattendues de l’application et
de ses threads, y compris au chargement Qt. L’export dédié valide les champs et retient
seulement les types, modules de code reconnus, fonctions, lignes et codes d’erreur
numériques. Jamais de valeurs locales, de lignes source, de chemins ni de texte
d’exception. Pas de capture stdout/stderr, de collecte distante ni de dump natif.

Les mêmes piles expurgées sont affichées directement sur la sortie d’erreur du
processus Python, même si le journal local est indisponible. Les chemins
interceptant des échecs Word ou de mise à jour pertinents les rapportent avec une
catégorie fixe. Aucun texte brut ni flux console général n’est copié dans un
export. Un diagnostic natif avec `PYTHONFAULTHANDLER` est volontaire, local et
n’est jamais exporté automatiquement.
