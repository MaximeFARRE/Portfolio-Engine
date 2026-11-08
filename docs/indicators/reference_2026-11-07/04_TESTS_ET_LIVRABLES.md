# Critères d'acceptation, plans de test et livrables attendus de Codex

## A. État des lieux : produire la preuve avant les modifications

Créer `docs/indicators/ETAT_DES_LIEUX.md` avec une ligne **pour chaque `id` de `indicators_registry.csv`** :

| ID | Déjà présent ? | Fichier / fonction / test existant | Provider / symbole | Historique accessible | Qualité / PIT | Statut | Action |
|---|---|---|---|---|---|---|---|

**Statuts autorisés :** `EXISTANT_VALIDE`, `EXISTANT_A_CORRIGER`, `MANQUANT_REALISABLE`, `INDISPONIBLE_DIFFERE` (plus `NON_APPLICABLE` motivé). Ne pas dire « existant » parce qu'une formule similaire est évoquée dans un commentaire ou une dépendance installée : identifier la fonction réellement exécutable, ses inputs et un test.

Ajouter : matrice de sources existantes, anomalie/risque, ordre des modifications, et le choix de réutiliser le service actuel ou la justification d'une extension.

## B. Validation des fournisseurs (un test par provider réellement exploité)

1. **Disponibilité réelle** : endpoint, auth, contraintes de quota, droit d'usage pour projet perso, test minimal, gestion 429/503 et délai.
2. **Couverture** : première/dernière date réelle, trous, fréquence, annonces de fin de série, reconstitutions, dates d'ETF.
3. **Contrôle des identifiants** : ISIN + share-class + ticker + place + devise, et indice suivi ; corriger la confusion sur ETF homonymes.
4. **Double source si possible** : sélectionner dates tests (périodes calmes + 2020/2022, si ETF existait) et vérifier le rendement ajusté contre émetteur/NAV ou autre fournisseur autorisé. Résultat chiffré et anomalies signalées.
5. **Date de connaissance** : point-in-time pour macro et fondamentaux ; série exclue des signaux si `available_at` introuvable.
6. **Régime de licence** : si l'accès à une page publique n'autorise pas l'export automatisé, ne pas contourner ; signaler et différer.

## C. Tests automatiques mathématiques et temporels

- **Rendements** : prix `[100, 110, 99]` → rendements simples `[+10 %, −10 %]` et performance cumulée `−1 %` ; jamais somme `0 %`.
- **Volatilité** : `std` échantillon `ddof=1` et annualisation `sqrt(252)` fixées ; série constante = 0 ; zéro/division invalide traité sans infini.
- **Drawdown** : `[100, 110, 99]` → `DD=−10 %` au dernier point, `high=110`.
- **RSI Wilder** : comparer à exemple de référence (en fixant initialisation), gérer 0 gain/0 perte, série insuffisante.
- **MM** : `SMA_20` indisponible avant 20 cours observés, pas de look-forward ni de min_periods implicite.
- **Percentile VIX** : rang calculé exclusivement sur la fenêtre se terminant à t, excluant t+1 et dates futures ; test par ajout de données futures qui **ne change pas le passé**.
- **FX** : avec `USD_per_EUR=1.20`, 120 USD = 100 EUR ; changement de devise de cotation ne doit pas générer un gain fictif.
- **Total Return** : ne pas ajouter dividendes à une série déjà ajustée ; vérifier split 2:1 sans drawdown fictif.
- **OHLC** : high et low ajustés de manière cohérente avec close pour ATR/ADX ; sinon indicateur indisponible.
- **Multi-calendar** : cours US à la clôture après place Europe ; ne pas utiliser une information non encore connue au moment de l'ordre simulé. Rejet des signaux horodatés après l'exécution.
- **Macro hebdomadaire** : observation NFCI datée vendredi n'est pas utilisable avant sa **publication** suivante (mercredi, selon calendrier réel) ; test sur une date concrète.
- **Macro mensuelle** : modification d'une révision publiée 6 mois plus tard ne doit pas modifier le signal antérieur dans une reconstruction PIT.
- **Price/provider** : trous non remplis abusivement ; données corrompues mises en quarantaine ; fallback explicite et étiqueté, pas de concaténation non traçable de sources.
- **Backtest existant** : aucun changement de résultat des stratégies existantes dû aux modifications du catalogue/collecte, sauf correction explicite et isolée d'une anomalie documentée.

**Tests réseau :** ne pas dépendre du réseau en CI. Captures/fixtures minimales licites, mocks stables, tests d'intégration réseau facultatifs désactivés par défaut. Aucun secret réel dans les fixtures.

## D. Contrat de sortie (adapter aux conventions du dépôt)

Chaque valeur dérivée doit pouvoir être interrogée avec au minimum :

```json
{
  "indicator_id": "RV_20",
  "instrument_id": "IE00B4L5Y983",
  "observation_date": "2026-11-06",
  "value": null,
  "unit": "fraction_annualized",
  "available_at": null,
  "source": "derived_from_validated_prices",
  "quality_status": "unavailable_example",
  "parameters": {"window": 20, "annualization_sessions": 252},
  "formula_version": "1.0",
  "is_proxy": false
}
```

Cet objet est un **exemple de schéma** ; `value=null` et dates indiquent qu'aucune valeur de marché n'est fournie par le cahier des charges. Ne pas transformer l'exemple en fixture de donnée réelle.

**Compatibilité obligatoire :** conserver les schémas exposés actuellement, avec adaptateur au besoin ; choisir le schéma exact après audit.

## E. Livrables concrets à laisser dans le dépôt

1. `docs/indicators/ETAT_DES_LIEUX.md` : audit initial par indicateur, chemins de code, fournisseurs réels, ce qui existe/défaut/manque.
2. `docs/indicators/SOURCES_ET_QUALITE.md` : couverture réelle, validations / échecs, limitations, conditions d'usage, date d'audit.
3. `docs/indicators/INDICATEURS_REALISES.md` : liste finale des formules calculables, fichiers, API/UI existantes exposées, tests associés, exemples non fictifs si collectés légalement.
4. `docs/indicators/BACKLOG_DONNEES.md` : indics différés + critères objectifs pour activer plus tard, à partir de `03_INDICATEURS_DIFFERES.md`.
5. `docs/indicators/RESUME_IMPLEMENTATION.md` : résumé des changements, fichiers touchés, commandes lancées, tests réussis/échoués, besoins de configuration utilisateur (ex. `FRED_API_KEY`), limites restantes.
6. **Code + tests** pour les connecteurs et indicateurs réellement manquants et qualifiés (P0 puis P1 puis P2 fiable uniquement) ; pas d'ajouts de stratégie.

**En fin d'exécution, Codex doit produire dans sa réponse** :

- `X indicateurs existants validés / Y corrigés / Z ajoutés / W différés` ;
- liste des fournisseurs réellement opérationnels (et de ceux seulement proposés) ;
- commandes de tests exécutées et résultat ;
- chemins des fichiers de sortie ;
- risques connus encore ouverts, sans présenter une couverture incomplète comme complète.

## F. Critères de blocage stricts

Ne pas marquer `GO` ni injecter dans un backtest si :

- origine ou devise de série incertaine ; données contradictoires sans arbitrage ;
- rendement total incorrect ou adjustment non vérifié ;
- calendrier de disponibilité inconnu pour macro/fundamentals ;
- données de composition actuelles utilisées rétroactivement ;
- indicateur calculé avec historique insuffisant ou discontinuités majeures ;
- licence douteuse ou provider non autorisé ;
- backtest qui change silencieusement pendant les travaux.

Si un indicateur ne satisfait pas ces conditions, **le documenter et passer au suivant**. Ne pas bloquer le projet entier.
