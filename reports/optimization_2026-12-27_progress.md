# 2026-12-27 optimization continuation checkpoint

## Work completed in this checkpoint

Branch: `fix/require-market-provenance`  
PR: https://github.com/sky2rmyth/sports-prediction-v1/pull/15  
Base: `fix/market-direction-and-review-integrity` (stacked on PR #14; neither PR is merged to main).

### Handicap provenance is now enforced on the actual request runner

The production GitHub Actions path executes `SHARED.run_prediction_request.run_request`, not the standalone `NBA/CBA/FOOTBALL.predict.main` CLI functions. The previous gate changes in the CLI therefore did not protect the real request workflow. This was found during integration review and corrected here.

For any supplied NBA/CBA/football handicap, the request runner now requires:
- selected home-perspective line;
- raw source line;
- explicit source sign convention (`home_signed` or `favorite_signed`);
- at least three bookmaker lines already normalized to the canonical home-team perspective.

It also checks the request line against the page's current line when present, blocks sign/consensus conflicts, and persists the validation evidence (including the normalized bookmaker lines) in the forecast result.

The request schema examples now include the mandatory fields. The CBA request-runner regression fixture was updated to use explicit provenance.

### Test result

GitHub Actions run: https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/52067701643  
Result: **success — 173 tests passed**.

The preceding run failed on one legacy CBA request fixture that did not provide the newly mandatory provenance fields. The fixture was corrected and the subsequent full test run passed. The initial failure is retained here as an integration finding, not hidden.

## Existing historical model evidence reviewed

These are previously committed backtest reports reviewed in this checkpoint, not newly executed backtests.

| Model | Chronological out-of-sample sample | Existing result | Market-data limitation |
|---|---:|---|---|
| NBA | 12,155 games | Winner accuracy 64.39%; per-team score MAE 9.46 | No verified historical spread/total lines joined to every game |
| CBA clean rebuild | 1,312 games | Selected candidate winner accuracy 74.39%; per-team score MAE 9.55 | Historical spread/total markets remain unvalidated |
| Football | 27,070 games | 1X2 accuracy 48.93%; per-team goal MAE 0.906 | No verified historical AH/total lines joined to every match |

### CBA candidate caution

The clean-rebuild report shows that the broader selected-score candidate was worse than the production baseline on the untouched holdout (winner accuracy 71.11% vs 74.85%; log loss 0.5524 vs 0.5191). It must not be promoted.

A separate residual-uncertainty-only candidate kept the production mean parameters fixed. It left total-score MAE unchanged, improved joint margin/total distribution NLL by about 0.0379 on the 1,312-game holdout, with paired-bootstrap 95% interval [-0.0542, -0.0220]. The winner log-loss difference was small and its interval crossed zero. This supports further review of uncertainty calibration, not a claim of better winner/handicap/total hit rate.

## Remaining work — not claimed complete

1. Build page-source parsers for the actual supported match-page formats and populate the new provenance fields automatically. The request contract is now strict, but generic automatic extraction from all third-party pages is not implemented.
2. Expand the prospective verified market ledger. The 2026-12-24 audit found only 8 explicitly matched legacy research pairs, zero production-training-eligible and zero production-calibration-eligible rows. Existing historical score backtests cannot substitute for spread/total backtests.
3. Add independent date-grouped walk-forward evaluation for handicap and totals only after verified pregame market lines and settlements exist.
4. Continue sport-isolated score-model research. Do not promote the CBA score candidate that degraded the untouched holdout; evaluate the residual-only candidate separately.
5. Re-run the full historical validation workflows on the candidate branch and compare against the frozen baseline before proposing any artifact promotion.

## Release status

All model artifacts remain candidates. PR #15 is open and draft; PR #14 is also open and draft. Nothing from these PRs is merged into `main` or deployed.
