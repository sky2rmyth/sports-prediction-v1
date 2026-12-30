"""Conservative, sport-isolated calibration for winner, handicap and totals markets.

Calibration is fitted only from archived pregame probabilities and verified settlements.
Every sport/market needs at least 30 unique samples; otherwise temperature remains 1.0.
Football 1X2 calibration requires the full home/draw/away probability vector.
"""
from __future__ import annotations

import json
import math
import copy
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARTIFACT = ROOT / "artifacts" / "market_calibration.json"
RESEARCH_ARTIFACT = ROOT / "artifacts" / "research_market_calibration_2026-12-24.json"
MIN_FORWARD_VALIDATION_SAMPLES = 5
MARKETS = ("handicap", "total")
MIN_CALIBRATION_SAMPLES = 30


def _clamp(p: float) -> float:
    return min(1.0 - 1e-6, max(1e-6, float(p)))


def apply_temperature(probability: float, temperature: float) -> float:
    p = _clamp(probability)
    t = max(0.5, min(2.0, float(temperature)))
    # Preserve exact probabilities when calibration is an identity operation.
    # Besides avoiding needless floating-point drift, this makes the
    # insufficient-sample policy truly non-mutating.
    if math.isclose(t, 1.0, rel_tol=0.0, abs_tol=1e-12):
        return p
    logit = math.log(p / (1.0 - p)) / t
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, logit))))


def _fit_temperature(rows: list[tuple[float, float]], min_samples: int = MIN_CALIBRATION_SAMPLES) -> dict:
    if len(rows) < min_samples:
        return {"temperature": 1.0, "samples": len(rows), "status": "INSUFFICIENT_SAMPLES"}
    # Grid search over a narrow range plus a prior toward no adjustment.
    # This limits overreaction to a single day's small sample.
    candidates = [0.80 + i * 0.01 for i in range(41)]
    best_t, best_loss = 1.0, float("inf")
    for t in candidates:
        loss = 0.0
        for raw_p, target in rows:
            p = _clamp(apply_temperature(raw_p, t))
            loss -= target * math.log(p) + (1.0-target) * math.log(1.0-p)
        loss /= len(rows)
        loss += 0.08 * (math.log(t) ** 2) / (0.20 ** 2)
        if loss < best_loss:
            best_t, best_loss = t, loss
    return {"temperature": round(best_t, 4), "samples": len(rows),
            "status": "REGULARIZED_FIT", "objective": round(best_loss, 6)}




def _fit_multiclass_temperature(rows: list[tuple[dict, str]], min_samples: int = MIN_CALIBRATION_SAMPLES) -> dict:
    if len(rows) < min_samples:
        return {"temperature": 1.0, "samples": len(rows), "status": "INSUFFICIENT_SAMPLES"}
    candidates = [0.80 + i * 0.01 for i in range(41)]
    best_t, best_loss = 1.0, float("inf")
    for temperature in candidates:
        loss = 0.0
        for probabilities, target in rows:
            logits = {key: math.log(_clamp(value)) / temperature for key, value in probabilities.items()}
            peak = max(logits.values())
            denom = sum(math.exp(value - peak) for value in logits.values())
            loss -= math.log(max(1e-12, math.exp(logits[target] - peak) / denom))
        loss = loss / len(rows) + 0.08 * (math.log(temperature) ** 2) / (0.20 ** 2)
        if loss < best_loss:
            best_t, best_loss = temperature, loss
    return {"temperature": round(best_t, 4), "samples": len(rows), "status": "REGULARIZED_FIT", "objective": round(best_loss, 6)}


def _apply_multiclass_temperature(probabilities: dict, temperature: float) -> dict:
    if not probabilities:
        return probabilities
    temperature = max(0.5, min(2.0, float(temperature)))
    # An identity temperature must not renormalize or perturb stored values.
    if math.isclose(temperature, 1.0, rel_tol=0.0, abs_tol=1e-12):
        return dict(probabilities)
    logits = {key: math.log(_clamp(value)) / temperature for key, value in probabilities.items()}
    peak = max(logits.values())
    weights = {key: math.exp(value - peak) for key, value in logits.items()}
    denominator = sum(weights.values())
    return {key: value / denominator for key, value in weights.items()}


def _outcome(result: str | None) -> float | None:
    if result in ("full_win", "half_win"):
        return 1.0
    if result in ("full_loss", "half_loss"):
        return 0.0
    return None  # push is not a directional win/loss observation


def build_calibration(samples: Iterable[dict]) -> dict:
    rows: dict[str, dict[str, list[tuple[float, float]]]] = {
        sport: {market: [] for market in MARKETS + ("winner",)}
        for sport in ("NBA", "CBA", "FOOTBALL")
    }
    football_1x2: list[tuple[dict, str]] = []
    # Keep the latest reviewed version per canonical fixture. A later report
    # may carry a corrected eligibility audit; duplicate reviews never count
    # the same fixture twice.
    latest_by_id = {}
    for sample in samples:
        cid = sample.get("canonical_id")
        if cid:
            latest_by_id[cid] = sample

    seen = set(latest_by_id)
    excluded = 0
    eligible_ids = set()
    for cid, sample in latest_by_id.items():
        sport = sample.get("sport")
        if sport not in rows:
            excluded += 1
            continue
        # Fail closed: historical or recovered forecasts without an explicit
        # production eligibility flag and a timezone-verified pregame cutoff
        # remain useful for error analysis, but cannot fit live calibrators.
        if sample.get("production_calibration_eligible") is not True or sample.get("pregame_verified") is not True:
            excluded += 1
            continue
        eligibility = sample.get("market_calibration_eligibility", {})
        pred = sample.get("prediction", {})
        settled = sample.get("settlement", {})
        actual = sample.get("actual", {})
        sample_added = False

        if sport in ("NBA", "CBA") and eligibility.get("winner") is True:
            winner_probability = pred.get("winner_probability")
            winner_side = pred.get("winner")
            actual_winner = actual.get("winner")
            if winner_probability is not None and winner_side in ("HOME", "AWAY") and actual_winner in ("HOME", "AWAY"):
                p = float(winner_probability)
                if 0.0 < p < 1.0:
                    rows[sport]["winner"].append((p, float(winner_side == actual_winner)))
                    sample_added = True

        if sport == "FOOTBALL" and eligibility.get("football_1x2") is True:
            probabilities = pred.get("probabilities")
            actual_winner = actual.get("winner")
            target_map = {"HOME": "home_win", "HOME_WIN": "home_win",
                          "DRAW": "draw", "draw": "draw",
                          "AWAY": "away_win", "AWAY_WIN": "away_win"}
            target = target_map.get(actual_winner)
            if isinstance(probabilities, dict) and target in probabilities:
                vector = {key: float(probabilities[key])
                          for key in ("home_win", "draw", "away_win")
                          if key in probabilities}
                if len(vector) == 3 and all(0.0 < value < 1.0 for value in vector.values()):
                    total = sum(vector.values())
                    if 0.999 <= total <= 1.001:
                        football_1x2.append((vector, target))
                        sample_added = True

        for market, prob_key, result_key in (
            ("handicap", "handicap_probability", "handicap_result"),
            ("total", "total_probability", "total_result"),
        ):
            if eligibility.get(market) is not True:
                continue
            target = _outcome(settled.get(result_key))
            probability = pred.get(prob_key)
            if target is None or probability is None:
                continue
            p = float(probability)
            if 0.0 < p < 1.0:
                rows[sport][market].append((p, target))
                sample_added = True
        if sample_added:
            eligible_ids.add(cid)
        else:
            excluded += 1

    sports = {}
    for sport, markets in rows.items():
        sports[sport] = {market: _fit_temperature(data)
                          for market, data in markets.items()}
    eligible_counts = {
        sport: {market: len(data) for market, data in markets.items()}
        for sport, markets in rows.items()
    }
    eligible_counts["FOOTBALL"]["1x2"] = len(football_1x2)
    return {
        "schema_version": 3,
        "method": "regularized_temperature_scaling_with_multiclass_1x2",
        "source": "explicitly_eligible_timezone_verified_pregame_predictions_and_verified_settlements",
        "sample_count": len(seen),
        "eligible_fixture_count": len(eligible_ids),
        "excluded_or_ineligible_fixture_count": excluded,
        "eligible_samples_by_market": eligible_counts,
        "sports": sports,
        "football_1x2": _fit_multiclass_temperature(football_1x2),
        "guardrails": {
            "minimum_samples_per_market": MIN_CALIBRATION_SAMPLES,
            "temperature_range": [0.80, 1.20],
            "prior_center": 1.0,
            "pushes_excluded": True,
            "half_wins_count_as_positive": True,
            "applies_to_future_predictions_only": True,
            "incomplete_football_1x2_vectors_excluded": True,
            "explicit_production_eligibility_required": True,
            "timezone_verified_pregame_cutoff_required": True,
            "score_only_and_recovered_exploratory_samples_excluded": True,
            "not_a_claim_of_out_of_sample_performance_gain": True
        }
    }


def fit_from_reports(report_dir: Path, output: Path = DEFAULT_ARTIFACT) -> dict:
    samples = []
    for path in sorted(report_dir.glob("review_samples_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        samples.extend(payload.get("samples", []))
    artifact = build_calibration(samples)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    return artifact


def load_calibration(path: Path = DEFAULT_ARTIFACT) -> dict:
    if not path.is_file():
        return {"schema_version": 1, "sports": {}}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") not in (1, 2, 3):
        raise ValueError("unsupported market calibration schema")
    return payload


def _market_temperature(calibration: dict, sport: str, market: str) -> float:
    entry = calibration.get("sports", {}).get(sport, {}).get(market, {})
    if int(entry.get("samples", 0)) < MIN_CALIBRATION_SAMPLES:
        return 1.0
    return float(entry.get("temperature", 1.0))

def _forward_candidate_temperature(research: dict, sport: str, market: str,
                                   fallback: float = 1.0) -> tuple[float, str, int]:
    """Apply a conservative, sample-size-shrunk research fit prospectively.

    Small verified samples are useful for an interim correction, but their raw
    in-sample optimum is too noisy to apply at full strength. Shrink the logit
    temperature toward identity with weight n/(n+20). The 30-sample production
    gate remains unchanged; this is explicitly a provisional forward candidate.
    """
    if market == "1x2":
        entry = research.get("football_1x2", {})
    elif market == "winner":
        entry = research.get("winner", {}).get(sport, {})
    else:
        entry = research.get("markets", {}).get(sport, {}).get(market, {})
    samples = int(entry.get("samples", 0) or 0)
    validation_samples = int(entry.get("validation_samples", 0) or 0)
    temperature = float(entry.get("temperature", 1.0))
    # Old research artifacts were fitted and scored on the same observations.
    # They are not eligible for forward application; require a later, separate
    # holdout that improved both Brier and log loss.
    forward_validated = (
        entry.get("validation_status") == "PASSED"
        and validation_samples >= MIN_FORWARD_VALIDATION_SAMPLES
        and entry.get("candidate_brier") is not None
        and entry.get("baseline_brier") is not None
        and entry.get("candidate_log_loss") is not None
        and entry.get("baseline_log_loss") is not None
        and float(entry["candidate_brier"]) <= float(entry["baseline_brier"]) + 1e-12
        and float(entry["candidate_log_loss"]) <= float(entry["baseline_log_loss"]) + 1e-12
    )
    if (not forward_validated or samples < MIN_FORWARD_VALIDATION_SAMPLES
            or not math.isfinite(temperature) or not 0.90 <= temperature <= 1.10):
        return fallback, "PRODUCTION_OR_IDENTITY_FALLBACK", samples
    shrink_weight = samples / (samples + 20.0)
    effective_temperature = 1.0 + (temperature - 1.0) * shrink_weight
    return round(effective_temperature, 6), "PROVISIONAL_SHRUNK_FORWARD_VALIDATION", samples


def _calibrate_selected_binary(home_probability: float, selected_side: str,
                               temperature: float) -> float:
    selected_raw = home_probability if selected_side == "HOME" else 1.0-home_probability
    selected_cal = apply_temperature(selected_raw, temperature)
    return selected_cal if selected_side == "HOME" else 1.0-selected_cal


def _adjust_settlement_buckets(market: dict, selected_side: str,
                               temperature: float) -> None:
    win_keys = ("full_win", "half_win") if selected_side == "HOME" else ("full_loss", "half_loss")
    lose_keys = ("full_loss", "half_loss") if selected_side == "HOME" else ("full_win", "half_win")
    win_mass = sum(float(market.get(k, 0.0)) for k in win_keys)
    lose_mass = sum(float(market.get(k, 0.0)) for k in lose_keys)
    non_push = win_mass + lose_mass
    if non_push <= 0:
        return
    calibrated_win = apply_temperature(win_mass / non_push, temperature) * non_push
    calibrated_lose = non_push - calibrated_win
    for keys, old_mass, new_mass in ((win_keys, win_mass, calibrated_win),
                                     (lose_keys, lose_mass, calibrated_lose)):
        if old_mass > 0:
            for key in keys:
                market[key] = float(market.get(key, 0.0)) * new_mass / old_mass
        else:
            market[keys[0]] = new_mass
            market[keys[1]] = 0.0


def apply_market_calibration(result: dict, calibration_path: Path = DEFAULT_ARTIFACT) -> dict:
    sport = str(result.get("sport", "")).upper()
    calibration = load_calibration(calibration_path)
    research = (load_calibration(RESEARCH_ARTIFACT)
                if calibration_path == DEFAULT_ARTIFACT and RESEARCH_ARTIFACT.is_file() else {})
    markets = result.get("markets", {})
    result["baseline_probabilities"] = copy.deepcopy(result.get("probabilities", {}))
    result["baseline_markets"] = copy.deepcopy(markets)
    applied = {}
    candidate_sources = {}
    candidate_samples = {}
    if sport in ("NBA", "CBA"):
        probabilities = result.get("probabilities", {})
        if "home_win" in probabilities and "away_win" in probabilities:
            raw_home_win = float(probabilities["home_win"])
            selected_side = "HOME" if raw_home_win >= 0.5 else "AWAY"
            production_temp = _market_temperature(calibration, sport, "winner")
            winner_temp, source, n = _forward_candidate_temperature(research, sport, "winner", production_temp)
            candidate_sources["winner"], candidate_samples["winner"] = source, n
            result["probabilities_raw_market_calibration"] = dict(probabilities)
            probabilities["home_win"] = _calibrate_selected_binary(raw_home_win, selected_side, winner_temp)
            probabilities["away_win"] = 1.0 - probabilities["home_win"]
            applied["winner"] = winner_temp
        handicap = markets.get("home_handicap")
        if handicap is not None:
            raw = float(handicap["home_cover"])
            side = "HOME" if raw >= 0.5 else "AWAY"
            production_temp = _market_temperature(calibration, sport, "handicap")
            temp, source, n = _forward_candidate_temperature(research, sport, "handicap", production_temp)
            candidate_sources["handicap"], candidate_samples["handicap"] = source, n
            handicap["raw_home_cover"] = raw
            handicap["home_cover"] = _calibrate_selected_binary(raw, side, temp)
            handicap["away_cover"] = 1.0 - handicap["home_cover"]
            applied["handicap"] = temp
        total = markets.get("total")
        if total is not None:
            raw = float(total["over"])
            side = "OVER" if raw >= 0.5 else "UNDER"
            production_temp = _market_temperature(calibration, sport, "total")
            temp, source, n = _forward_candidate_temperature(research, sport, "total", production_temp)
            candidate_sources["total"], candidate_samples["total"] = source, n
            selected = raw if side == "OVER" else 1.0-raw
            calibrated = apply_temperature(selected, temp)
            total["raw_over"] = raw
            total["over"] = calibrated if side == "OVER" else 1.0-calibrated
            total["under"] = 1.0-total["over"]
            applied["total"] = temp
    elif sport == "FOOTBALL" and "score_matrix" not in result:
        # Legacy forecasts without a joint score matrix retain the historical
        # marginal calibrators. New forecasts must calibrate the joint matrix
        # upstream; independently adjusting 1X2/handicap/totals breaks coherence.
        probabilities = result.get("probabilities", {})
        one_x_two_entry = calibration.get("football_1x2", {})
        production_temp = (float(one_x_two_entry.get("temperature", 1.0))
                           if int(one_x_two_entry.get("samples", 0)) >= MIN_CALIBRATION_SAMPLES else 1.0)
        one_x_two_temp, source, n = _forward_candidate_temperature(research, sport, "1x2", production_temp)
        candidate_sources["1x2"], candidate_samples["1x2"] = source, n
        if all(key in probabilities for key in ("home_win", "draw", "away_win")):
            result["probabilities_raw_market_calibration"] = dict(probabilities)
            result["probabilities"] = _apply_multiclass_temperature(probabilities, one_x_two_temp)
            # Keep the public calibrated-probability alias synchronized with the
            # final distribution after shared market-level calibration.
            result["probabilities_calibrated"] = dict(result["probabilities"])
            applied["1x2"] = one_x_two_temp
        ah = markets.get("asian_handicap_home")
        if ah is not None:
            home_mass = ah.get("full_win", 0.0) + ah.get("half_win", 0.0)
            away_mass = ah.get("full_loss", 0.0) + ah.get("half_loss", 0.0)
            side = "HOME" if home_mass >= away_mass else "AWAY"
            production_temp = _market_temperature(calibration, sport, "handicap")
            temp, source, n = _forward_candidate_temperature(research, sport, "handicap", production_temp)
            candidate_sources["handicap"], candidate_samples["handicap"] = source, n
            _adjust_settlement_buckets(ah, side, temp)
            applied["handicap"] = temp
        total = markets.get("total")
        if total is not None:
            over_mass = total.get("full_win", 0.0) + total.get("half_win", 0.0)
            under_mass = total.get("full_loss", 0.0) + total.get("half_loss", 0.0)
            side = "OVER" if over_mass >= under_mass else "UNDER"
            production_temp = _market_temperature(calibration, sport, "total")
            temp, source, n = _forward_candidate_temperature(research, sport, "total", production_temp)
            candidate_sources["total"], candidate_samples["total"] = source, n
            _adjust_settlement_buckets(total, side, temp)
            applied["total"] = temp
    if sport == "FOOTBALL" and "score_matrix" in result:
        applied["joint_score_matrix"] = float(
            result.get("score_matrix_calibration", {}).get("temperature", 1.0)
        )
        candidate_sources["joint_distribution"] = "CALIBRATED_BEFORE_MARKET_MARGINALS"
        candidate_samples["joint_distribution"] = 0
    result["market_calibration"] = {
        "status": "APPLIED" if applied else "NO_MARKET_LINES",
        "artifact": str(calibration_path),
        "temperatures": applied,
        "sample_count": calibration.get("sample_count", 0),
        "minimum_samples_per_market": MIN_CALIBRATION_SAMPLES,
        "insufficient_sample_policy": "identity_temperature_no_adjustment",
        "method": calibration.get("method", "identity_fallback"),
        "forward_validation": True,
        "candidate_sources": candidate_sources,
        "candidate_fit_samples": candidate_samples,
        "research_artifact": str(RESEARCH_ARTIFACT),
        "baseline_preserved": True,
    }
    return result


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Fit sport-isolated winner, handicap and totals calibration")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--output", type=Path, default=DEFAULT_ARTIFACT)
    args = parser.parse_args()
    artifact = fit_from_reports(args.reports, args.output)
    print(json.dumps(artifact, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
