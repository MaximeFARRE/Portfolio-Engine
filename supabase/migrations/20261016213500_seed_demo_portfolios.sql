-- Migration: Demo Portfolios Seed Data (Données de démonstration importables)
-- Lot 2: Données de démonstration distinctes des portefeuilles officiels.

-- 1. Profil Équilibré International (UCITS)
INSERT INTO public.managed_portfolios (
    portfolio_id, name, strategy_type, base_currency, initial_cash, current_cash,
    benchmark_spec, mandate_rules, target_weights, created_at, status
) VALUES (
    'profil_equilibre_ucits',
    'Profil Équilibré International (UCITS)',
    'semi_active',
    'EUR',
    100000.0000,
    20000.0000,
    '{
        "name": "Composite Monde & Or (60/25/15)",
        "components": {"SPY": 0.60, "EZU": 0.25, "GLD": 0.15},
        "rebalance_frequency": "none"
    }'::jsonb,
    '{
        "ucits_mode": "etf_cis",
        "max_single_weight": 0.20,
        "min_cash_pct": 0.02,
        "max_cash_pct": 0.40,
        "drift_tolerance_pct": 0.05
    }'::jsonb,
    '{
        "SPY": 0.20,
        "QQQ": 0.15,
        "EZU": 0.20,
        "EWJ": 0.15,
        "GLD": 0.10,
        "CASH": 0.20
    }'::jsonb,
    NOW() - INTERVAL '30 days',
    'ACTIVE'
) ON CONFLICT (portfolio_id) DO NOTHING;

-- Positions initiales du Profil Équilibré (prix fictifs de référence 100 EUR)
INSERT INTO public.managed_portfolio_positions (portfolio_id, symbol, quantity, average_cost, updated_at)
VALUES
    ('profil_equilibre_ucits', 'SPY', 200.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_equilibre_ucits', 'QQQ', 150.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_equilibre_ucits', 'EZU', 200.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_equilibre_ucits', 'EWJ', 150.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_equilibre_ucits', 'GLD', 100.000000, 100.0000, NOW() - INTERVAL '30 days')
ON CONFLICT (portfolio_id, symbol) DO NOTHING;

-- NAV initiale du Profil Équilibré
INSERT INTO public.managed_portfolio_nav_history (portfolio_id, timestamp, nav, cash, invested_value, daily_return)
VALUES
    ('profil_equilibre_ucits', NOW() - INTERVAL '30 days', 100000.0000, 20000.0000, 80000.0000, 0.000000),
    ('profil_equilibre_ucits', NOW() - INTERVAL '1 day',  101250.0000, 20000.0000, 81250.0000, 0.002500),
    ('profil_equilibre_ucits', NOW(),                     101680.0000, 20000.0000, 81680.0000, 0.004247)
ON CONFLICT (portfolio_id, timestamp) DO NOTHING;

-- Journal de décision initial du Profil Équilibré
INSERT INTO public.managed_portfolio_decision_logs (
    log_id, portfolio_id, timestamp, author, event_type, trigger_type, summary, rationale, macro_context, trigger_details
) VALUES (
    'log_seed_equilibre_init',
    'profil_equilibre_ucits',
    NOW() - INTERVAL '30 days',
    'system',
    'creation',
    'ai_discretionary',
    'Création et allocation initiale du portefeuille Profil Équilibré International (UCITS).',
    'Lancement du portefeuille modèle équilibré avec 60% d''exposition actions réparties entre US, Europe et Japon, 10% d''or physique et 20% de trésorerie.',
    '{"regime": "growth_with_disinflation", "vix": 14.5}'::jsonb,
    '{"initial_cash": 100000.0}'::jsonb
) ON CONFLICT (log_id) DO NOTHING;


-- 2. Profil Offensif Actions Monde (UCITS)
INSERT INTO public.managed_portfolios (
    portfolio_id, name, strategy_type, base_currency, initial_cash, current_cash,
    benchmark_spec, mandate_rules, target_weights, created_at, status
) VALUES (
    'profil_offensif_ucits',
    'Profil Offensif Actions Monde (UCITS)',
    'active',
    'EUR',
    100000.0000,
    5000.0000,
    '{
        "name": "Composite Actions Monde (70/30)",
        "components": {"SPY": 0.70, "EZU": 0.30},
        "rebalance_frequency": "none"
    }'::jsonb,
    '{
        "ucits_mode": "etf_cis",
        "max_single_weight": 0.20,
        "min_cash_pct": 0.02,
        "max_cash_pct": 0.20,
        "drift_tolerance_pct": 0.05
    }'::jsonb,
    '{
        "SPY": 0.20,
        "QQQ": 0.20,
        "EZU": 0.20,
        "EEM": 0.15,
        "EWJ": 0.15,
        "GLD": 0.05,
        "CASH": 0.05
    }'::jsonb,
    NOW() - INTERVAL '30 days',
    'ACTIVE'
) ON CONFLICT (portfolio_id) DO NOTHING;

-- Positions initiales du Profil Offensif
INSERT INTO public.managed_portfolio_positions (portfolio_id, symbol, quantity, average_cost, updated_at)
VALUES
    ('profil_offensif_ucits', 'SPY', 200.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_offensif_ucits', 'QQQ', 200.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_offensif_ucits', 'EZU', 200.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_offensif_ucits', 'EEM', 150.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_offensif_ucits', 'EWJ', 150.000000, 100.0000, NOW() - INTERVAL '30 days'),
    ('profil_offensif_ucits', 'GLD',  50.000000, 100.0000, NOW() - INTERVAL '30 days')
ON CONFLICT (portfolio_id, symbol) DO NOTHING;

-- NAV initiale du Profil Offensif
INSERT INTO public.managed_portfolio_nav_history (portfolio_id, timestamp, nav, cash, invested_value, daily_return)
VALUES
    ('profil_offensif_ucits', NOW() - INTERVAL '30 days', 100000.0000, 5000.0000, 95000.0000, 0.000000),
    ('profil_offensif_ucits', NOW() - INTERVAL '1 day',  102100.0000, 5000.0000, 97100.0000, 0.003500),
    ('profil_offensif_ucits', NOW(),                     102850.0000, 5000.0000, 97850.0000, 0.007346)
ON CONFLICT (portfolio_id, timestamp) DO NOTHING;

-- Journal de décision initial du Profil Offensif
INSERT INTO public.managed_portfolio_decision_logs (
    log_id, portfolio_id, timestamp, author, event_type, trigger_type, summary, rationale, macro_context, trigger_details
) VALUES (
    'log_seed_offensif_init',
    'profil_offensif_ucits',
    NOW() - INTERVAL '30 days',
    'system',
    'creation',
    'ai_discretionary',
    'Création et allocation initiale du portefeuille Profil Offensif Actions Monde (UCITS).',
    'Lancement du portefeuille offensif à 90% d''exposition actions mondiales incluant marchés émergents, 5% d''or et 5% de réserve de liquidité.',
    '{"regime": "growth_with_disinflation", "vix": 14.5}'::jsonb,
    '{"initial_cash": 100000.0}'::jsonb
) ON CONFLICT (log_id) DO NOTHING;
