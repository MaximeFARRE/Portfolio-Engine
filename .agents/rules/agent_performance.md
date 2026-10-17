# Agent Performance & Development Guidelines

1. **Targeted Testing First**:
   - Run only the test file you are editing (e.g. `uv run pytest tests/test_regional_equity.py`) during development cycles (takes ~2-4s).
   - Reserve the full test suite (`uv run pytest`) for final task validation before reporting done.

2. **No Blind Full-File Ingestions**:
   - Avoid reading giant files in their entirety (e.g., `services.py` has 4,600+ lines).
   - Use `grep_search` to pinpoint the specific function or class line numbers, then `view_file` on that specific slice.

3. **Mock External Networks in Tests**:
   - Tests must never rely on live network responses from Finnhub, Yahoo, or FRED.
   - Always patch `urllib.request.urlopen` or `yfinance.Ticker` with deterministic payloads.

4. **Point-in-Time & Financial Integrity**:
   - Never backfill future data or synthesize unverified analyst consensus forecasts.
   - If an economic forecast or metric is missing, retain `None`.

5. **No Automatic Vercel Deployments**:
   - Never run `vercel --prod` or trigger cloud deployments automatically after each modification.
   - The agent must state when a deployment is ready and recommended, and wait for explicit confirmation from the user before deploying.
