-- Migration: Live Market Bars and Real-Time EOD Pricing
-- Lot 7/EOD Ingestion: Store official market closing bars and quotes for point-in-time valuation.

CREATE TABLE IF NOT EXISTS public.live_market_bars (
    symbol VARCHAR(32) NOT NULL,
    market_date DATE NOT NULL,
    close NUMERIC(18, 4) NOT NULL,
    open NUMERIC(18, 4),
    high NUMERIC(18, 4),
    low NUMERIC(18, 4),
    volume NUMERIC(18, 2),
    provider VARCHAR(32) NOT NULL DEFAULT 'finnhub',
    captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, market_date)
);

CREATE INDEX IF NOT EXISTS idx_live_market_bars_lookup 
ON public.live_market_bars(symbol, market_date DESC);

-- Enable RLS
ALTER TABLE public.live_market_bars ENABLE ROW LEVEL SECURITY;

-- Read policy: Public and authenticated read
CREATE POLICY "Public read live_market_bars" 
ON public.live_market_bars FOR SELECT USING (true);

-- Write policy: Authenticated and service_role write
CREATE POLICY "Authenticated write live_market_bars" 
ON public.live_market_bars FOR ALL TO authenticated USING (true) WITH CHECK (true);
