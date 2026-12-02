# ADR-0002 — Basculer vers une PWA

- Statut : accepté pour la poursuite du prototype
- Date : 2026-12-02
- Remplace : [ADR-0001](0001-electron-feasibility.md)

## Contexte

Le prototype Electron 0.1.0, validé en CI Windows, ne démarre pas sur le poste professionnel : SmartScreen affiche un éditeur inconnu et ne propose pas de poursuite. L'utilisateur demande de passer en PWA. La cause administrative exacte n'est pas confirmée.

## Décision

React, TypeScript, Vite, navigateur professionnel Edge en priorité ; aucune installation native. Application statique, sans backend, données en mémoire uniquement pour cette recette. Le DOCX est lu localement et affiché dans un iframe sans scripts, sans accès à l'origine de l'application et sans requêtes externes. Les liens du document sont neutralisés dans l'aperçu. Les deux sources HTTPS saisies à l'exécution sont ouvertes par défaut dans des fenêtres du navigateur avec noopener/noreferrer. Un mode iframe optionnel, sandboxé sans accès à l'origine, respecte les protections des sites ; SSO, cookies et framing peuvent l'empêcher de fonctionner. Ne pas détecter un succès de chargement à partir du seul événement load. Aucun proxy, aucune extension ni contournement. Le placement et le réemploi des fenêtres dépendent du navigateur/OS.

Service worker : cache versionné limité aux assets publics de l'application, jamais de DAL, URL saisies ni réponses des référentiels ; scope propre au projet. Hébergement statique GitHub Pages envisagé pour le prototype générique public, sans données professionnelles. Utilisation réelle soumise à autorisation de l'organisation ; un code téléchargé depuis un hébergeur externe peut évoluer et ne constitue pas un environnement homologué. Pas de persistance sur l'origine partagée de GitHub Pages.

## Vérification

CI navigateur Chromium et WebKit ; lecture du DOCX synthétique, refus des URL dangereuses, deux panneaux isolés, ouverture externe sans opener/referrer, cache hors ligne Chromium. Recette réelle : SSO, framing, politique navigateur, affichage Word, possibilité de fenêtres côte à côte. La gestion des DAL et l'IA sont hors périmètre. Voir [recette PWA](../PWA_PROTOTYPE.md).

## Précision sur l'identité d'installation

L'identifiant stable est `/document-reviewer/` : un identifiant `./` se résout à la racine de l'origine et peut entrer en collision avec une autre PWA. Voir [référence MDN](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/id). Tester ce contrat et les erreurs d'installabilité Chromium. Ne pas modifier le scope ni les données des autres applications.
