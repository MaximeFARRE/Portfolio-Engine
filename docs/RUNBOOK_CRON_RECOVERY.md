# Runbook d'Ordonnancement, Surveillance et Reprise (Lot 6)

Ce guide détaille l'architecture du déclenchement automatique des portefeuilles modèles simulés, les limites techniques des offres gratuites et la procédure opérationnelle de reprise manuelle en cas d'incident.

---

## 1. Architecture d'Ordonnancement Hybride

```
┌─────────────────────────────────────────────────────────────┐
│                    PLANIFICATEURS ACTIFS                    │
│                                                             │
│  Option A (Défaut Vercel) :       Option B (Supabase Cron) : │
│  Vercel Cron (Hobby)             pg_cron + pg_net           │
│  Schedule: 21:15 UTC (22:15 CET) Schedule: 21:15 UTC        │
└──────────────┬──────────────────────────────┬───────────────┘
               │                              │
               │ HTTPS POST + Bearer Secret   │
               ▼                              ▼
┌─────────────────────────────────────────────────────────────┐
│               VERCEL SERVERLESS LIGHT API                   │
│         Route: POST /api/cron/daily-runner                  │
│                                                             │
│  1. Validation du header `Authorization: Bearer <SECRET>`   │
│  2. Vérification idempotente (table `live_runs`)            │
│  3. Détection jours non ouvrés (SKIPPED_MARKET_CLOSED)      │
│  4. Surveillance mandat UCITS (cap 20% ETF_CIS)             │
│  5. Modélisation des coûts (1.00 € broker + 10 bps spread)  │
│  6. Fixing mark-to-market NAV + logs décisionnels           │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               │ Transaction ACID (psycopg 3)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│             SUPABASE POSTGRESQL (CLOUD TRUTH)               │
│                                                             │
│  - public.live_runs (Idempotence & statut COMPLETED/FAILED) │
│  - public.live_run_errors (Audit détaillé des rejets)       │
│  - public.managed_portfolio_nav_history (Fixings NAV EOD)   │
│  - public.managed_portfolio_orders (Ordres exécutés)        │
│  - public.managed_portfolio_positions (Positions à jour)    │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. Limites des Offres Cloud Gratuites (Free / Hobby)

| Composant | Fournisseur | Limite Offre Gratuite | Impact & Mitigation |
| :--- | :--- | :--- | :--- |
| **Vercel Cron** | Vercel Hobby | **1 seul run par jour** par projet, fenêtre d'exécution tolérante (~1h de marge possible). | Programmé à **21h15 UTC** (22h15 CET) du lundi au vendredi. Suffisant pour un fixing EOD unique après clôture US/Europe. |
| **Serverless Execution** | Vercel Hobby | **10 secondes** de timeout par requête HTTP. | Le runner est ultra-léger (< 500 ms par portefeuille), sans calculs scientifiques lourds. Les optimisations Markowitz et backtests restent sur le Mac local. |
| **Supabase DB** | Supabase Free | 500 Mo de stockage PostgreSQL, mise en pause après 7 jours d'inactivité. | Les crons quotidiens maintiennent le projet actif sans interruption. |
| **Rattrapage automatique** | Vercel Cron | **Aucun rattrapage** si le run échoue ou si le service est indisponible. | Nécessite le point de contrôle `/api/cron/check-missing-runs` et la procédure manuelle ci-dessous. |

---

## 3. Configuration des Variables d'Environnement

Dans le tableau de bord Vercel (**Settings > Environment Variables**) :

| Variable | Description | Exemple |
| :--- | :--- | :--- |
| `CRON_SECRET` | Secret aléatoire partagé (au moins 32 caractères hexadécimaux). Vercel l'injecte automatiquement dans l'en-tête `Authorization: Bearer <CRON_SECRET>`. | `a9f3b7c2d8e4...` |
| `DATABASE_URL` | URL de connexion PostgreSQL Pooler Supabase (port 6543 en Transaction mode). | `postgresql://postgres.[ref]:[pass]@aws-0-eu-west-1.pooler.supabase.com:6543/postgres` |
| `SUPABASE_SERVICE_ROLE_KEY` | Clé secrète de service pour les accès backend d'administration. | `eyJhbGciOi...` |

---

## 4. Procédure de Diagnostic Quotidien (Check Missing Runs)

Pour vérifier l'état opérationnel et détecter tout run manquant ou en échec :

```bash
# Diagnostic pour la date du jour (ou le dernier jour ouvré)
curl -s -X GET "https://portfolio-engine.vercel.app/api/cron/check-missing-runs" \
  -H "Authorization: Bearer <VOTRE_CRON_SECRET>" | jq .
```

### Exemple de réponse nominale (`healthy: true`) :
```json
{
  "status": "SUCCESS",
  "market_date": "2026-10-16",
  "is_weekend": false,
  "healthy": true,
  "active_count": 1,
  "completed_count": 1,
  "failed_count": 0,
  "missing_count": 0,
  "skipped_count": 0,
  "completed": ["profil_equilibre_ucits"],
  "failed": [],
  "missing": [],
  "skipped": []
}
```

### Exemple d'incident détecté (`healthy: false`) :
```json
{
  "status": "SUCCESS",
  "market_date": "2026-10-16",
  "healthy": false,
  "active_count": 1,
  "completed_count": 0,
  "failed_count": 1,
  "failed": [
    {
      "portfolio_id": "profil_equilibre_ucits",
      "run_id": "run_profil_equilibre_ucits_2026-10-16_a1b2c3d4",
      "errors": ["Missing or invalid closing price for instrument 'GLDV.DE' on 2026-10-16"]
    }
  ]
}
```

---

## 5. Procédure de Reprise Manuelle (Manual Recovery Runbook)

### Cas A : Run manquant ou non déclenché
Si le cron Vercel n'a pas tourné ou a été manqué :

```bash
curl -s -X POST "https://portfolio-engine.vercel.app/api/cron/daily-runner" \
  -H "Authorization: Bearer <VOTRE_CRON_SECRET>" \
  -H "Content-Type: application/json" \
  -d '{
    "portfolio_id": "profil_equilibre_ucits",
    "market_date": "2026-10-16",
    "force_retry": false,
    "auto_rebalance": true
  }' | jq .
```

> **Note :** Si le run était déjà `COMPLETED`, cette commande retournera immédiatement `ALREADY_COMPLETED` sans dupliquer aucun ordre ni aucune ligne de NAV.

---

### Cas B : Relance après résolution d'un incident (`FAILED`)
Si un run a échoué (ex: fournisseur de données temporairement indisponible, prix manquant corrigé) :

1. Consulter les erreurs dans `live_run_errors` via l'API ou le dashboard Supabase.
2. Corriger la cause (ex: actualiser les barres de marché manquantes).
3. Déclencher la relance avec `force_retry: true` :

```bash
curl -s -X POST "https://portfolio-engine.vercel.app/api/cron/daily-runner" \
  -H "Authorization: Bearer <VOTRE_CRON_SECRET>" \
  -H "Content-Type: application/json" \
  -d '{
    "portfolio_id": "profil_equilibre_ucits",
    "market_date": "2026-10-16",
    "force_retry": true,
    "auto_rebalance": true
  }' | jq .
```

> [!IMPORTANT]
> **Règle d'inviolabilité du track record :**
> L'API rejettera systématiquement avec HTTP `409 Conflict` toute tentative de `force_retry` sur un run déjà en statut `COMPLETED`. Un historique de valorisation officiel ne peut jamais être réécrit silencieusement.

---

## 6. Déclencheur Secondaire Optionnel (Supabase pg_cron)

Si une précision horaire exacte à la minute près est requise sans dépendre de la file d'attente Vercel Hobby, activer le cron Supabase dans le SQL Editor :

```sql
-- Activer les extensions requises
CREATE EXTENSION IF NOT EXISTS pg_cron;
CREATE EXTENSION IF NOT EXISTS pg_net;

-- Programmer le déclenchement chaque jour ouvré à 21h15 UTC
SELECT cron.schedule(
    'portfolio-eod-runner',
    '15 21 * * 1-5',
    $$
    SELECT net.http_post(
        url := 'https://portfolio-engine.vercel.app/api/cron/daily-runner',
        headers := jsonb_build_object(
            'Content-Type', 'application/json',
            'Authorization', 'Bearer <VOTRE_CRON_SECRET>'
        ),
        body := '{}'::jsonb
    );
    $$
);
```
