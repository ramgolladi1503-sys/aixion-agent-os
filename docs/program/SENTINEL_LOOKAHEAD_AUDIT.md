# Wave 7 — Sentinel P&L Integrity & Legacy Prototype Audit

- **Target:** `/Users/madhuram/sentinel/options_trading_bot_starter.py` (read-only; **zero trading, broker writes, or edits**)
- **Repository Reference Scan:** `grep -rn "options_trading_bot_starter" /Users/madhuram/sentinel --exclude-dir=.git --exclude-dir=__pycache__ --exclude-dir=.venv` → **`NO_REFERENCES_FOUND`**

## Classification & Scope Impact
- **Header warning (lines 1–2):** `# WARNING: Standalone prototype script. Not connected to the live tradebot orchestrator, review queue, or execution pipeline. Experimental use only.`
- **Impact on active Sentinel research:** **NONE (0 dependent files or active research metrics).**
- **Decision:** Leave `/Users/madhuram/sentinel` unmodified; do **not** run or fix a disconnected starter script unless explicitly requested. Never authorize trading or paper execution from it.

## Exact Defects Confirmed Inside `options_trading_bot_starter.py`
1. **Lines 112–117 — Prediction-to-return misalignment (CRITICAL backtest bug):**
   - `define_target()` (line 61) labels `Target[i] = 1{Premium_Return[i+1] > threshold}` (predicting next bar `i → i+1`).
   - `backtest()` (lines 113–117) multiplies `position` (sized from `y_pred[i]`) by `test['Close'].iloc[i] - test['Close'].shift(1).iloc[i]` (the **same-bar backward** return `i-1 → i`).
   - Also mixes **option premium** target (`Premium_Return`) with `test['Close']` position sizing.
2. **Line 91 — Early-stopping leakage:** `model.fit(X_train, y_train, eval_set=[(X_test, y_test)], early_stopping_rounds=20)` uses the **test set** directly for early stopping.
3. **Lines 108–123 — Missing execution friction:** Zero brokerage, STT, stamp duty, bid-ask spread, or slippage modeled.
