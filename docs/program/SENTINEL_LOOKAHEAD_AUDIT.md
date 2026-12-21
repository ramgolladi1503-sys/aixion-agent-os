# Wave 6 — Sentinel `LOOKAHEAD_SHIFT` Deep Audit

- **Target Workspace:** `/Users/madhuram/sentinel` (read-only; **zero trading or broker actions**)
- **Wave 5 Trigger:** `sentinel-research-evaluator-v1` flagged 2 `.shift(-1)` occurrences.

## Finding 1 — `options_trading_bot_starter.py:61`
```python
def define_target(df, threshold=0.005):
    df['Target'] = (df['Premium_Return'].shift(-1) > threshold).astype(int)
    df.dropna(inplace=True)
    return df
```
- **Classification:** **`FALSE_POSITIVE` for feature leakage** (standard supervised-learning next-bar target construction `y_t = 1{r_{t+1} > threshold}`).
- **Critical Secondary Bug Uncovered at Lines 114–117:**
  ```python
  if y_pred[i] == 1:
      position = capital * risk_per_trade / test['Close'].iloc[i]
  capital += position * (test['Close'].iloc[i] - test['Close'].shift(1).iloc[i])
  ```
  `y_pred[i]` predicts the **future** return (`t → t+1`), yet PnL multiplies `position` by the **same-bar backward** return (`t-1 → t`). That misaligns signals with realized returns and invalidates any backtest capital curve produced by this starter script.
- **Required Action:** Treat `options_trading_bot_starter.py` strictly as non-authoritative prototype code; never authorize paper/live execution from its outputs.

## Finding 2 — `tools/sentinel_g7_behavioural_discovery.py:289-290`
```python
jr_sorted["next_setup"] = jr_sorted.groupby("session_date")["setup"].shift(-1)
jr_sorted["next_status"] = jr_sorted.groupby("session_date")["status"].shift(-1)
```
- **Classification:** **`FALSE_POSITIVE` (descriptive historical Markov transition matrix)**
- **Trace:** Groups past journeys by `session_date`, computes historical `P(next_setup | setup, status)` across 533 completed sessions, and writes `05_STRUCTURAL_TRANSITION_MATRIX.csv`. Does **not** pass `next_setup`/`next_status` into a live bar-`t` decision rule.
- **Limitation:** Joining `05_STRUCTURAL_TRANSITION_MATRIX.csv` onto a walk-forward backtest without restricting counts to prior sessions *would* introduce future-session leakage.
