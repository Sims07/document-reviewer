# ADR-0004 — Évaluer WPF et WebView2 via PowerShell

- Statut : expérimental, adoption non décidée
- Date : 2026-12-02

La PWA multifenêtre ouvre les référentiels, mais le placement de la fenêtre principale ne satisfait pas le besoin. Sur le poste cible, PowerShell 5.1, WPF et le dossier du runtime WebView2 ont été constatés. Cela ne prouve pas l'autorisation de charger les DLL ou d'utiliser le navigateur embarqué.

Décision : prototype séparé Windows PowerShell 5.1 x64 STA, WPF et SDK WebView2 1.0.4370.26, fourni avec le script depuis un paquet CI. Aucun nouvel exécutable applicatif, aucune installation du runtime par le script, aucune modification des politiques. Deux contrôles WebView2 de premier niveau avec séparateurs natifs ; emplacement DAL vide pour cette recette. La PWA reste disponible et inchangée.

Les sites conservent leurs protections, TLS et politiques de poste. Navigation de premier niveau limitée aux origines HTTPS explicitement saisies, y compris origines SSO ; pas d'objets hôtes, messages web, téléchargements, permissions ou fenêtres secondaires. Aucun accès aux profils Edge. Profils distincts en mode privé dans le dossier local de session, purge à la fermeture au mieux ; résidus éventuels à purger selon les règles de l'organisation. Aucun lien réel dans le dépôt. Aucun contournement en cas de refus. Le chargement de code depuis GitHub requiert l'autorisation professionnelle.

La CI vérifie syntaxe, politique de navigation, signature NuGet, packaging, chargement SDK/runtime sur Windows. La fenêtre, l'authentification et les politiques réelles nécessitent une recette manuelle. Si le test échoue, demander une distribution native approuvée ; ne pas relâcher les protections. Voir [recette WPF](../WPF_PROTOTYPE.md).
