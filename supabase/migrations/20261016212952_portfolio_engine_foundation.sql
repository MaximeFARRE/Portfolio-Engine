-- Migration: Portfolio Engine Live Cloud Operations Foundation
-- Lot 1: Socle Supabase, tables opérationnelles, RLS et stockage des factsheets.

-- ============================================================================
-- 1. Stratégies et Versions Publiées Immuables
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.portfolio_strategies (
    strategy_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    lifecycle_status VARCHAR(32) NOT NULL DEFAULT 'draft',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_strategy_lifecycle CHECK (
        lifecycle_status IN ('draft', 'tested', 'validated', 'published', 'active', 'suspended', 'retired')
    )
);

CREATE TABLE IF NOT EXISTS public.portfolio_strategy_versions (
    version_id VARCHAR(64) PRIMARY KEY,
    strategy_id VARCHAR(64) NOT NULL REFERENCES public.portfolio_strategies(strategy_id) ON DELETE RESTRICT,
    version_tag VARCHAR(32) NOT NULL,
    git_commit_sha VARCHAR(40) NOT NULL,
    universe JSONB NOT NULL,
    benchmark_spec JSONB NOT NULL,
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    cost_assumptions JSONB NOT NULL DEFAULT '{}'::jsonb,
    execution_rules JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_by VARCHAR(128) NOT NULL DEFAULT 'system',
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_strategy_version_tag UNIQUE (strategy_id, version_tag)
);

-- Trigger pour garantir l'immuabilité stricte des versions publiées
CREATE OR REPLACE FUNCTION public.prevent_strategy_version_modification()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Une version de stratégie publiée est immuable (version_id: %). Toute modification est interdite.', OLD.version_id;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_immutable_strategy_version ON public.portfolio_strategy_versions;
CREATE TRIGGER trg_immutable_strategy_version
BEFORE UPDATE OR DELETE ON public.portfolio_strategy_versions
FOR EACH ROW EXECUTE FUNCTION public.prevent_strategy_version_modification();


-- ============================================================================
-- 2. Portefeuilles Gérés, Mandats et Positions Live
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.managed_portfolios (
    portfolio_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    strategy_type VARCHAR(64) NOT NULL,
    base_currency VARCHAR(3) NOT NULL DEFAULT 'EUR',
    initial_cash NUMERIC(18, 4) NOT NULL,
    current_cash NUMERIC(18, 4) NOT NULL,
    benchmark_spec JSONB NOT NULL,
    mandate_rules JSONB NOT NULL,
    target_weights JSONB NOT NULL,
    strategy_version_id VARCHAR(64) REFERENCES public.portfolio_strategy_versions(version_id) ON DELETE SET NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_portfolio_status CHECK (
        status IN ('ACTIVE', 'SUSPENDED', 'CLOSED')
    )
);

CREATE TABLE IF NOT EXISTS public.managed_portfolio_positions (
    portfolio_id VARCHAR(64) NOT NULL REFERENCES public.managed_portfolios(portfolio_id) ON DELETE CASCADE,
    symbol VARCHAR(32) NOT NULL,
    quantity NUMERIC(18, 6) NOT NULL DEFAULT 0,
    average_cost NUMERIC(18, 4) NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (portfolio_id, symbol)
);

CREATE TABLE IF NOT EXISTS public.managed_portfolio_nav_history (
    portfolio_id VARCHAR(64) NOT NULL REFERENCES public.managed_portfolios(portfolio_id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL,
    nav NUMERIC(18, 4) NOT NULL,
    cash NUMERIC(18, 4) NOT NULL,
    invested_value NUMERIC(18, 4) NOT NULL,
    daily_return NUMERIC(10, 6) NOT NULL DEFAULT 0.0,
    PRIMARY KEY (portfolio_id, timestamp)
);


-- ============================================================================
-- 3. Décisions d'Audit et Ordres Virtuels
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.managed_portfolio_decision_logs (
    log_id VARCHAR(64) PRIMARY KEY,
    portfolio_id VARCHAR(64) NOT NULL REFERENCES public.managed_portfolios(portfolio_id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    author VARCHAR(128) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    trigger_type VARCHAR(64) NOT NULL DEFAULT 'ai_discretionary',
    summary TEXT NOT NULL,
    rationale TEXT NOT NULL,
    macro_context JSONB,
    trigger_details JSONB
);

CREATE TABLE IF NOT EXISTS public.managed_portfolio_orders (
    order_id VARCHAR(64) PRIMARY KEY,
    portfolio_id VARCHAR(64) NOT NULL REFERENCES public.managed_portfolios(portfolio_id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    symbol VARCHAR(32) NOT NULL,
    side VARCHAR(4) NOT NULL,
    quantity NUMERIC(18, 6) NOT NULL,
    price NUMERIC(18, 4) NOT NULL,
    fees NUMERIC(18, 4) NOT NULL DEFAULT 0.0,
    rationale TEXT,
    trigger_type VARCHAR(64) DEFAULT 'ai_discretionary',
    log_id VARCHAR(64) REFERENCES public.managed_portfolio_decision_logs(log_id) ON DELETE SET NULL,
    CONSTRAINT chk_order_side CHECK (side IN ('BUY', 'SELL'))
);


-- ============================================================================
-- 4. Exécutions Cloud Quotidiennes (Live Runs) et Audit d'Idempotence
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.live_runs (
    run_id VARCHAR(64) PRIMARY KEY,
    strategy_version_id VARCHAR(64) REFERENCES public.portfolio_strategy_versions(version_id) ON DELETE SET NULL,
    portfolio_id VARCHAR(64) NOT NULL REFERENCES public.managed_portfolios(portfolio_id) ON DELETE CASCADE,
    market_date DATE NOT NULL,
    run_kind VARCHAR(32) NOT NULL DEFAULT 'daily_eod',
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    metrics JSONB DEFAULT '{}'::jsonb,
    CONSTRAINT chk_run_status CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
    CONSTRAINT uq_portfolio_market_run UNIQUE (portfolio_id, market_date, run_kind)
);

CREATE TABLE IF NOT EXISTS public.live_run_errors (
    error_id BIGSERIAL PRIMARY KEY,
    run_id VARCHAR(64) REFERENCES public.live_runs(run_id) ON DELETE CASCADE,
    portfolio_id VARCHAR(64) REFERENCES public.managed_portfolios(portfolio_id) ON DELETE CASCADE,
    error_type VARCHAR(64) NOT NULL,
    message TEXT NOT NULL,
    details JSONB DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.factsheet_reports (
    report_id VARCHAR(64) PRIMARY KEY,
    portfolio_id VARCHAR(64) NOT NULL REFERENCES public.managed_portfolios(portfolio_id) ON DELETE CASCADE,
    as_of_date DATE NOT NULL,
    storage_path VARCHAR(512),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_factsheet_portfolio_date UNIQUE (portfolio_id, as_of_date)
);


-- ============================================================================
-- 5. Index de Performance & Recherche
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_nav_history_lookup ON public.managed_portfolio_nav_history(portfolio_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_positions_lookup ON public.managed_portfolio_positions(portfolio_id);
CREATE INDEX IF NOT EXISTS idx_orders_lookup ON public.managed_portfolio_orders(portfolio_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_decisions_lookup ON public.managed_portfolio_decision_logs(portfolio_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_live_runs_lookup ON public.live_runs(portfolio_id, market_date DESC);
CREATE INDEX IF NOT EXISTS idx_strategy_versions ON public.portfolio_strategy_versions(strategy_id);


-- ============================================================================
-- 6. Row Level Security (RLS) et Politiques d'Accès
-- ============================================================================

ALTER TABLE public.portfolio_strategies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.portfolio_strategy_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.managed_portfolios ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.managed_portfolio_positions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.managed_portfolio_nav_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.managed_portfolio_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.managed_portfolio_decision_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.live_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.live_run_errors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.factsheet_reports ENABLE ROW LEVEL SECURITY;

-- Lecture : Accessible aux utilisateurs authentifiés et consultation publique autorisée
CREATE POLICY "Public read portfolio_strategies" ON public.portfolio_strategies FOR SELECT USING (true);
CREATE POLICY "Public read portfolio_strategy_versions" ON public.portfolio_strategy_versions FOR SELECT USING (true);
CREATE POLICY "Public read managed_portfolios" ON public.managed_portfolios FOR SELECT USING (true);
CREATE POLICY "Public read managed_portfolio_positions" ON public.managed_portfolio_positions FOR SELECT USING (true);
CREATE POLICY "Public read managed_portfolio_nav_history" ON public.managed_portfolio_nav_history FOR SELECT USING (true);
CREATE POLICY "Public read managed_portfolio_decision_logs" ON public.managed_portfolio_decision_logs FOR SELECT USING (true);
CREATE POLICY "Public read managed_portfolio_orders" ON public.managed_portfolio_orders FOR SELECT USING (true);
CREATE POLICY "Public read live_runs" ON public.live_runs FOR SELECT USING (true);
CREATE POLICY "Public read factsheet_reports" ON public.factsheet_reports FOR SELECT USING (true);

-- Écritures : STRICTEMENT INTERDITES aux utilisateurs non authentifiés / anonymes
-- Seuls les utilisateurs authentifiés (ou le service_role backend qui outrepasse RLS) peuvent écrire
CREATE POLICY "Authenticated write portfolio_strategies" ON public.portfolio_strategies FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated insert portfolio_strategy_versions" ON public.portfolio_strategy_versions FOR INSERT TO authenticated WITH CHECK (true);
CREATE POLICY "Authenticated write managed_portfolios" ON public.managed_portfolios FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated write managed_portfolio_positions" ON public.managed_portfolio_positions FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated write managed_portfolio_nav_history" ON public.managed_portfolio_nav_history FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated write managed_portfolio_decision_logs" ON public.managed_portfolio_decision_logs FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated write managed_portfolio_orders" ON public.managed_portfolio_orders FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated write live_runs" ON public.live_runs FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated write live_run_errors" ON public.live_run_errors FOR ALL TO authenticated USING (true) WITH CHECK (true);
CREATE POLICY "Authenticated write factsheet_reports" ON public.factsheet_reports FOR ALL TO authenticated USING (true) WITH CHECK (true);


-- ============================================================================
-- 7. Supabase Storage : Bucket Factsheets Privé par Défaut
-- ============================================================================

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'factsheets',
    'factsheets',
    false,
    10485760, -- 10 Mo max par factsheet
    ARRAY['text/html', 'application/pdf', 'application/json']
)
ON CONFLICT (id) DO UPDATE SET
    public = false,
    file_size_limit = 10485760,
    allowed_mime_types = ARRAY['text/html', 'application/pdf', 'application/json'];

-- Politiques Storage pour les factsheets
CREATE POLICY "Authenticated read factsheets"
ON storage.objects FOR SELECT TO authenticated
USING (bucket_id = 'factsheets');

CREATE POLICY "Authenticated upload factsheets"
ON storage.objects FOR INSERT TO authenticated
WITH CHECK (bucket_id = 'factsheets');
