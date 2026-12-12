# Feuille de route

Portfolio Engine réunit trois modules locaux partageant le même moteur Python, la CLI (`pe`) et l’API HTTP typée (`/api/v1`) :

- **Terminal Macro & Marchés** : vues `Overview`, `Markets` et `Economics`, catalogue d’indicateurs, inspecteur et rafraîchissement local de Financial Data Engine.
- **Strategy Lab** : simulation, analyse de performance, optimisation de portefeuille (Skfolio) et de stratégie (grille / Optuna), validation chronologique (walk-forward, bootstrap, DSR/PBO, test final scellé) et registre SQLite.
- **Portefeuilles Live** : suivi quotidien DAG (fonds FDE et poches internes), rattrapage J-1/J-2, look-through récursif, comparateur multi-portefeuilles, signaux et workflow de propositions validées par l’humain.

Prochaines priorités : serveur MCP natif sur le moteur Python pour le pilotage par agents IA, pont Strategy Lab → Live (`promote_to_live`), méthodes Skfolio avancées (Black-Litterman, NCO, CDaR) et export factsheet PDF.

Les limites de disponibilité historique, de révisions et de couverture du fournisseur restent décrites dans le [contrat de données](data-contract.md). Elles s’appliquent aux résultats de cette version.
