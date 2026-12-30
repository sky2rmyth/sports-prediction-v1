"""Build an auditable review dataset from immutable forecasts plus verified results.

The resulting samples support evaluation, error analysis and later time-ordered
calibration. A one-day sample must never be used both to tune and score a model.
"""
from __future__ import annotations
import argparse, json, math
from statistics import median
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path

from SHARED.market_movement import build_market_movement_diagnostics
from SHARED.market_validation import validate_archived_basketball_simulation

SPORTS = ("NBA", "CBA", "FOOTBALL")


def split_quarter_line(line: float) -> list[float]:
    q = round(float(line) * 4)
    if abs(q) % 2:
        low = (q // 2) / 2
        return [low, low + 0.5]
    return [round(float(line) * 2) / 2]


def bucket(outcomes: list[int]) -> str:
    total = sum(outcomes)
    if total == len(outcomes): return "full_win"
    if total > 0: return "half_win"
    if total == 0: return "push"
    if total == -len(outcomes): return "full_loss"
    return "half_loss"


def asian_bucket(diff: float, line: float) -> str:
    vals = []
    for part in split_quarter_line(line):
        v = diff + part
        vals.append(1 if v > 1e-9 else -1 if v < -1e-9 else 0)
    return bucket(vals)


def total_bucket(total: float, line: float, side: str) -> str:
    vals = []
    for part in split_quarter_line(line):
        v = total - part if side == "OVER" else part - total
        vals.append(1 if v > 1e-9 else -1 if v < -1e-9 else 0)
    return bucket(vals)


def inverse_bucket(value: str) -> str:
    return {"full_win":"full_loss", "half_win":"half_loss", "push":"push",
            "half_loss":"half_win", "full_loss":"full_win"}[value]


def _revision_handicap_validation_reason(record: dict, forecast: dict) -> str | None:
    """Fail closed on basketball revisions whose signed home handicap contradicts its source page."""
    sport = str(record.get("sport", "")).upper()
    if sport not in ("NBA", "CBA"):
        return None
    model_markets = forecast.get("markets", {})
    handicap = model_markets.get("home_handicap") or model_markets.get("spread") or {}
    model_line = handicap.get("home_line", handicap.get("line_home"))
    page_markets = forecast.get("page_markets")
    if not isinstance(page_markets, dict):
        page_markets = record.get("markets", {}).get("page", {})
    current = page_markets.get("current", {}) if isinstance(page_markets, dict) else {}
    page_line = current.get("home_spread", current.get("current_spread_home", current.get("current_spread")))
    try:
        model_line = float(model_line) if model_line is not None else None
        page_line = float(page_line) if page_line is not None else None
    except (TypeError, ValueError):
        return "non_numeric_signed_home_handicap"
    if model_line is not None and page_line is not None and abs(model_line - page_line) > 0.25:
        return f"model_line_{model_line}_does_not_match_page_home_line_{page_line}"

    snapshot = forecast.get("page_snapshot")
    if not isinstance(snapshot, dict):
        snapshot = record.get("page_snapshot")
    if not isinstance(snapshot, dict):
        snapshot = record.get("page_extraction", {}).get("page_snapshot", {})
    if not isinstance(snapshot, dict):
        return None
    note = str(snapshot.get("line_direction_note", ""))
    rows = snapshot.get("odds_rows", [])
    if not isinstance(rows, list) or page_line is None or len(rows) < 3:
        return None
    raw_lines = []
    for row in rows:
        current_row = row.get("current", {}) if isinstance(row, dict) else {}
        raw = current_row.get("home_spread")
        try:
            raw = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(raw):
            raw_lines.append(raw)
    if len(raw_lines) < 3:
        return None
    # Some older page adapters store raw bookmaker signs opposite to the
    # canonical home-team convention. Only invert when the archived note
    # explicitly documents that conversion; otherwise require same-sign rows.
    inverse_raw_sign = (
        "负数原始值转换为主队正" in note
        or "负数raw_line转换为主队正" in note
        or "negative raw line" in note.lower() and "positive home" in note.lower()
    )
    adjusted_median = float(median(raw_lines)) * (-1.0 if inverse_raw_sign else 1.0)
    if (adjusted_median * page_line < 0
            and abs(adjusted_median) >= 1.0 and abs(page_line) >= 1.0):
        return (
            f"raw_bookmaker_home_line_sign_conflict: adjusted_median={adjusted_median}, "
            f"page_home_line={page_line}; note={note}"
        )
    if abs(adjusted_median - page_line) > 1.0:
        return (
            f"raw_bookmaker_home_line_median_mismatch: adjusted_median={adjusted_median}, "
            f"page_home_line={page_line}; note={note}"
        )
    return None


def latest_forecast_view(record: dict) -> dict:
    """Project the newest immutable forecast revision for review, without altering the archive."""
    revisions = record.get("revisions", [])
    if not isinstance(revisions, list):
        return record
    valid = [item for item in revisions
             if isinstance(item, dict) and isinstance(item.get("forecast"), dict)
             and item.get("created_at")]
    if not valid:
        return record
    ordered = sorted(valid, key=lambda item: str(item.get("created_at", "")), reverse=True)
    rejected = []
    revision = None
    for candidate in ordered:
        reason = _revision_handicap_validation_reason(record, candidate["forecast"])
        if reason is None:
            revision = candidate
            break
        rejected.append({
            "revision_id": candidate.get("revision_id"),
            "created_at": candidate.get("created_at"),
            "reason": reason,
        })
    if revision is None:
        # Preserve the immutable original forecast when every later revision
        # contradicts its own archived signed-line evidence.
        view = dict(record)
        view["_revision_validation"] = {
            "status": "ALL_REVISIONS_REJECTED_FALLBACK_TO_ORIGINAL",
            "rejected_revisions": rejected,
        }
        return view
    forecast = revision["forecast"]
    view = dict(record)
    # Mark the projected view so legacy extraction cannot prefer stale top-level fields.
    view["_latest_revision_applied"] = True
    view["_revision_validation"] = {
        "status": "LATEST_VALID_REVISION_APPLIED",
        "rejected_newer_revisions": rejected,
        "selected_revision_id": revision.get("revision_id"),
    }
    recommendations = forecast.get("recommendations") or forecast.get("decision")
    if isinstance(recommendations, dict):
        view["decision"] = recommendations
    if isinstance(forecast.get("markets"), dict):
        view["markets"] = {
            "model": forecast["markets"],
            "page": forecast.get("page_markets", record.get("markets", {}).get("page", {})),
        }
    if isinstance(forecast.get("page_snapshot"), dict):
        view["page_snapshot"] = forecast["page_snapshot"]
    if isinstance(forecast.get("simulation"), dict):
        view["simulation"] = forecast["simulation"]
    probabilities = forecast.get("probabilities")
    if isinstance(probabilities, dict):
        prior_model = record.get("model", {})
        view["model"] = {
            **(prior_model if isinstance(prior_model, dict) else {}),
            "probabilities": probabilities,
            "projected_home_score": (
                forecast.get("projected_home_score")
                if forecast.get("projected_home_score") is not None
                else forecast.get("expected_home_goals")
            ),
            "projected_away_score": (
                forecast.get("projected_away_score")
                if forecast.get("projected_away_score") is not None
                else forecast.get("expected_away_goals")
            ),
            "projected_total": forecast.get("projected_total"),
            "projected_home_margin": forecast.get("projected_home_margin"),
            "expected_total_goals": forecast.get("expected_total_goals"),
            "model_name": forecast.get("model"),
        }
    decision_at = revision["created_at"]
    view["decision_at"] = decision_at
    archive = dict(record.get("archive", {}))
    archive["decision_at"] = decision_at
    if revision.get("source_url"):
        archive["source_url"] = revision["source_url"]
    view["archive"] = archive
    return view


def load_record(root: Path, canonical_id: str) -> dict:
    sport = canonical_id.split("-", 1)[0]
    if sport not in SPORTS:
        raise ValueError(f"unknown sport in ID: {sport}")
    path = root / sport / "records" / f"{canonical_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing canonical forecast: {path}")
    record = json.loads(path.read_text(encoding="utf-8"))
    record_sport = record.get("sport") or record.get("identity", {}).get("sport")
    if record.get("canonical_id") != canonical_id or record_sport != sport:
        raise ValueError(f"canonical identity mismatch: {canonical_id}")
    # Early CBA archives store sport under identity and decision time under archive.
    if not record.get("sport") and record_sport:
        record["sport"] = record_sport
    if not record.get("decision_at") and record.get("archive", {}).get("created_at"):
        record["decision_at"] = record["archive"]["created_at"]
    return latest_forecast_view(record)

def extract_decision(record: dict, sport: str) -> dict:
    # A revision-projected view is authoritative for every sport. CBA legacy
    # archives may retain stale analysis.recommendations at the top level.
    if record.get("_latest_revision_applied") is True:
        decision = record.get("decision")
        return decision if isinstance(decision, dict) else {}
    if sport == "CBA":
        return (record.get("analysis", {}).get("recommendations")
                or record.get("prediction") or record.get("decision") or {})
    return record.get("decision", {})


def extract_model_markets(record: dict, sport: str) -> dict:
    all_markets = record.get("markets", {})
    markets = all_markets.get("model", {})
    if sport == "FOOTBALL":
        page = all_markets.get("page", {})
        current = page.get("current", {})
        ah = markets.get("asian_handicap_home", {})
        total = markets.get("total", {})
        ah_line = ah.get("home_line")
        if ah_line is None:
            ah_line = current.get("actual_asian_handicap_home_consensus",
                                  current.get("asian_handicap_home_consensus"))
        total_line = total.get("line")
        if total_line is None:
            total_line = current.get("main_total", current.get("total_goals"))
        return {
            "asian_handicap_home": {"home_line": ah_line},
            "total": {"line": total_line}
        }
    if not markets and isinstance(all_markets.get("model_input"), dict):
        # Early CBA archives retained the selected model-input line separately
        # from the normalized markets.model object.
        model_input = all_markets["model_input"]
        return {
            "home_handicap": {"home_line": model_input.get("handicap_reference")},
            "total": {"line": model_input.get("total_reference")},
        }
    if not markets and isinstance(record.get("page_markets"), dict):
        # Early CBA archives kept market references outside markets.model.
        legacy_page = record["page_markets"]
        current = legacy_page.get("current", {}) if isinstance(legacy_page.get("current"), dict) else {}
        return {
            "home_handicap": {"home_line": current.get("home_spread")},
            "total": {"line": current.get("total_median", current.get("total"))},
        }
    if markets or all_markets.get("page"):
        # CBA archive versions used both home_handicap.home_line and
        # spread.line_home. If a model-line snapshot is absent, use the
        # contemporaneous page consensus rather than silently dropping a market.
        handicap = markets.get("home_handicap") or markets.get("spread") or {}
        home_line = handicap.get("home_line", handicap.get("line_home"))
        total = markets.get("total", {})
        page = all_markets.get("page", {})
        if home_line is None:
            home_line = page.get("current_spread_consensus_home",
                                page.get("current_consensus_home_spread"))
        if home_line is None:
            by_book = page.get("current_spread_by_book") or page.get("spread_home_signed_by_book") or {}
            vals = [float(v) for v in by_book.values() if v is not None]
            if vals:
                vals.sort()
                mid = len(vals) // 2
                home_line = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
        total_line = total.get("line")
        if total_line is None:
            total_line = page.get("current_total_consensus",
                                  page.get("current_total_median"))
        if total_line is None:
            selection = page.get("automatic_line_selection", {})
            selected_total = selection.get("total", {}) if isinstance(selection, dict) else {}
            total_line = selected_total.get("median_line")
        if total_line is None:
            total_line = page.get("current_total")
        if total_line is None:
            by_book = page.get("current_total_by_book") or page.get("total_by_book") or {}
            vals = [float(v) for v in by_book.values() if v is not None]
            if vals:
                vals.sort()
                mid = len(vals) // 2
                total_line = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
        return {
            "home_handicap": {"home_line": home_line},
            "total": {"line": total_line}
        }
    # Older CBA captures stored market consensus and model line in separate
    # top-level fields. Positive spread means the home team gives points.
    if sport == "CBA":
        pred = record.get("prediction", {})
        spread = pred.get("spread", {})
        total = pred.get("total", {})
        line = spread.get("reference_line")
        spread_text = str(spread.get("recommendation", ""))
        signed_line = (-abs(float(line)) if spread_text.startswith("让分")
                       else abs(float(line)) if spread_text.startswith("受让")
                       else None)
        legacy_market = record.get("market", {})
        consensus = legacy_market.get("market_consensus", {})
        if signed_line is None and consensus.get("current_spread_median") is not None:
            signed_line = -abs(float(consensus["current_spread_median"]))
        total_line = total.get("reference_line", consensus.get("current_total_median"))
        return {
            "home_handicap": {"home_line": signed_line},
            "total": {"line": total_line}
        }
    return {}


def direction_from_legacy_cba(value: object, market: str) -> str | None:
    text = str(value or "")
    if market == "winner":
        if text.startswith(("主胜", "HOME")): return "HOME"
        if text.startswith(("客胜", "AWAY")): return "AWAY"
    if market == "handicap":
        if text.startswith(("让分", "HOME")): return "HOME"
        if text.startswith(("受让", "AWAY")): return "AWAY"
    if market == "total":
        if text.startswith(("大分", "OVER")): return "OVER"
        if text.startswith(("小分", "UNDER")): return "UNDER"
    return None


def _verified_pregame_cutoff(decision_at, kickoff):
    if not decision_at or not kickoff:
        return False
    try:
        decision_dt = datetime.fromisoformat(str(decision_at).replace("Z", "+00:00"))
        kickoff_dt = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00"))
    except ValueError:
        return False
    if decision_dt.tzinfo is None or kickoff_dt.tzinfo is None:
        return False
    return decision_dt < kickoff_dt



def _historical_market_evidence(record: dict, sport: str, decision: dict,
                                decision_at, kickoff, handicap_pred,
                                handicap_prob, total_pred, total_prob,
                                winner_pred, winner_prob, model_probabilities) -> tuple[dict, str]:
    """Reconstruct legacy eligibility from immutable archive evidence, never from review flags alone."""
    flags = {"winner": False, "football_1x2": False, "handicap": False, "total": False}
    extraction = record.get("page_extraction", {}) or {}
    archive = record.get("archive", {}) or {}
    page = record.get("markets", {}).get("page", {}) or {}
    source_url = extraction.get("source_url") or archive.get("source_url")
    snapshot = extraction.get("page_snapshot")
    captured_at = record.get("source_captured_at")
    try:
        captured_dt = datetime.fromisoformat(str(captured_at).replace("Z", "+00:00"))
        decision_dt = datetime.fromisoformat(str(decision_at).replace("Z", "+00:00"))
        kickoff_dt = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return flags, "MISSING_OR_INVALID_TIMESTAMP"
    if any(dt.tzinfo is None for dt in (captured_dt, decision_dt, kickoff_dt)):
        return flags, "TIMEZONE_UNVERIFIED"
    if not (captured_dt <= decision_dt < kickoff_dt):
        return flags, "CAPTURE_DECISION_KICKOFF_ORDER_INVALID"
    if not source_url or not snapshot:
        return flags, "SOURCE_URL_OR_IMMUTABLE_SNAPSHOT_MISSING"
    if extraction.get("extraction_status") not in ("VERIFIED_PAGE_INPUT", "VERIFIED_SELECTED_BROWSER_TAB"):
        return flags, "PAGE_EXTRACTION_NOT_VERIFIED"
    if not (page.get("opening") and page.get("current")
            and (page.get("odds") or page.get("odds_by_bookmaker"))):
        return flags, "OPENING_CURRENT_OR_ODDS_EVIDENCE_MISSING"

    model_markets = record.get("markets", {}).get("model", {}) or {}
    if sport in ("NBA", "CBA"):
        flags["winner"] = (
            winner_pred in ("HOME", "AWAY") and winner_prob is not None
            and math.isfinite(float(winner_prob)) and 0.0 < float(winner_prob) < 1.0
        )
        handicap_market = model_markets.get("home_handicap") or model_markets.get("spread") or {}
        total_market = model_markets.get("total", {}) or {}
        flags["handicap"] = (
            handicap_pred in ("HOME", "AWAY")
            and handicap_market.get("home_line", handicap_market.get("line_home")) is not None
            and handicap_prob is not None and math.isfinite(float(handicap_prob))
            and 0.0 < float(handicap_prob) < 1.0
        )
        flags["total"] = (
            total_pred in ("OVER", "UNDER") and total_market.get("line") is not None
            and total_prob is not None and math.isfinite(float(total_prob))
            and 0.0 < float(total_prob) < 1.0
        )
    elif sport == "FOOTBALL":
        vector = [model_probabilities.get(key) for key in ("home_win", "draw", "away_win")]
        try:
            valid_vector = all(value is not None and math.isfinite(float(value))
                               and 0.0 < float(value) < 1.0 for value in vector)
            valid_vector = valid_vector and abs(sum(float(value) for value in vector) - 1.0) <= 1e-6
        except (TypeError, ValueError):
            valid_vector = False
        flags["football_1x2"] = valid_vector and winner_pred in ("HOME", "AWAY", "DRAW", "HOME_WIN", "AWAY_WIN")
        ah = model_markets.get("asian_handicap_home", {}) or {}
        total = model_markets.get("total", {}) or {}
        bucket_keys = ("full_win", "half_win", "push", "half_loss", "full_loss")
        flags["handicap"] = (
            handicap_pred in ("HOME", "AWAY")
            and ah.get("home_line") is not None
            and all(key in ah and math.isfinite(float(ah[key])) and 0.0 <= float(ah[key]) <= 1.0
                    for key in bucket_keys)
            and handicap_prob is not None and math.isfinite(float(handicap_prob))
            and 0.0 < float(handicap_prob) < 1.0
        )
        flags["total"] = (
            total_pred in ("OVER", "UNDER") and total.get("line") is not None
            and all(key in total and math.isfinite(float(total[key])) and 0.0 <= float(total[key]) <= 1.0
                    for key in bucket_keys)
            and total_prob is not None and math.isfinite(float(total_prob))
            and 0.0 < float(total_prob) < 1.0
        )
    return flags, "VERIFIED_ARCHIVE_EVIDENCE" if any(flags.values()) else "MARKET_OUTPUT_INCOMPLETE"

def parse_kickoff_datetime(value: str) -> datetime:
    """Parse ISO timestamps and legacy '<local time> <IANA zone>' archive values."""
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        parts = raw.rsplit(" ", 1)
        if len(parts) != 2:
            raise
        try:
            parsed = datetime.fromisoformat(parts[0]).replace(tzinfo=ZoneInfo(parts[1]))
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError(f"unsupported kickoff timestamp: {raw}")
    if parsed.tzinfo is None:
        raise ValueError(f"timezone missing in kickoff timestamp: {raw}")
    return parsed


def validate_review_ledger_date(record: dict, review_date: str, result: dict | None = None) -> None:
    """Validate that a fixture has a timezone-aware kickoff; never equate it with a batch date.

    A review ledger's review_date is a report/batch label, not the fixture date.
    Predictions may be created on any earlier date (including the day before
    kickoff), and results may be reviewed on a later date. The actual pregame
    cutoff is enforced by _verified_pregame_cutoff using decision_at < kickoff.
    """
    kickoff = record.get("identity", {}).get("kickoff") or record.get("scheduled_start")
    if not kickoff:
        raise ValueError(f"{record.get('canonical_id')}: missing kickoff")
    try:
        kickoff_dt = parse_kickoff_datetime(kickoff)
    except ValueError as exc:
        raise ValueError(f"{record.get('canonical_id')}: invalid kickoff timestamp") from exc
    if kickoff_dt.tzinfo is None:
        raise ValueError(f"{record.get('canonical_id')}: kickoff timezone is required")


def shadow_score_diagnostics(record: dict, home_score: float, away_score: float) -> dict | None:
    """Score archived shadow baselines/candidates against the verified final score."""
    for field in ("score_projection_shadow", "score_residual_shadow"):
        shadow = record.get(field)
        if not isinstance(shadow, dict):
            continue
        forecasts = shadow.get("forecasts")
        if not isinstance(forecasts, dict):
            continue
        metrics = {}
        for label in ("baseline", "candidate"):
            forecast = forecasts.get(label)
            if not isinstance(forecast, dict):
                continue
            projected_home = forecast.get("projected_home_score")
            projected_away = forecast.get("projected_away_score")
            if projected_home is None or projected_away is None:
                simulation = forecast.get("simulation", {}) or {}
                projected_home = projected_home if projected_home is not None else simulation.get("mean_home_score")
                projected_away = projected_away if projected_away is not None else simulation.get("mean_away_score")
            try:
                projected_home = float(projected_home)
                projected_away = float(projected_away)
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(projected_home) and math.isfinite(projected_away)):
                continue
            actual_total = float(home_score) + float(away_score)
            actual_margin = float(home_score) - float(away_score)
            projected_total = projected_home + projected_away
            projected_margin = projected_home - projected_away
            metrics[label] = {
                "projected_home_score": projected_home,
                "projected_away_score": projected_away,
                "projected_total": projected_total,
                "projected_margin": projected_margin,
                "home_error_actual_minus_predicted": float(home_score) - projected_home,
                "away_error_actual_minus_predicted": float(away_score) - projected_away,
                "total_error_actual_minus_predicted": actual_total - projected_total,
                "margin_error_actual_minus_predicted": actual_margin - projected_margin,
                "per_team_mae": (
                    abs(float(home_score) - projected_home)
                    + abs(float(away_score) - projected_away)
                ) / 2.0,
                "total_mae": abs(actual_total - projected_total),
                "margin_mae": abs(actual_margin - projected_margin),
            }
        if set(metrics) == {"baseline", "candidate"}:
            return {
                "source_field": field,
                "status": shadow.get("status"),
                "scope": shadow.get("scope", "score_residual_research"),
                "baseline": metrics["baseline"],
                "candidate": metrics["candidate"],
                "candidate_minus_baseline": {
                    key: metrics["candidate"][key] - metrics["baseline"][key]
                    for key in ("per_team_mae", "total_mae", "margin_mae")
                },
            }
    return None


def build_one(record: dict, result: dict) -> dict:
    sport = record.get("sport") or record.get("identity", {}).get("sport")
    if sport not in SPORTS:
        raise ValueError(f"missing or unsupported sport on {record.get('canonical_id')}")
    decision = extract_decision(record, sport)
    if not isinstance(decision, dict):
        decision = {}
    markets = extract_model_markets(record, sport)
    hs, aws = float(result["home_score"]), float(result["away_score"])
    margin, total = hs - aws, hs + aws
    actual_winner = "HOME" if margin > 0 else "AWAY" if margin < 0 else ("DRAW" if sport == "FOOTBALL" else "TIE")

    if sport == "FOOTBALL":
        winner_pred = decision.get("1X2")
        winner_map = {"HOME_WIN":"HOME", "AWAY_WIN":"AWAY", "DRAW":"DRAW"}
        winner_correct = (winner_map.get(winner_pred) == actual_winner) if winner_pred in winner_map else None
        ah = markets.get("asian_handicap_home", {})
        ah_line = ah.get("home_line")
        ah_pred = decision.get("asian_handicap")
        ah_result = asian_bucket(margin, float(ah_line)) if ah_line is not None else None
        if ah_pred == "AWAY" and ah_result is not None:
            ah_result = inverse_bucket(ah_result)
        elif ah_pred != "HOME":
            ah_result = None
        t_line = markets.get("total", {}).get("line")
        t_pred = decision.get("total_goals")
        t_result = total_bucket(total, float(t_line), t_pred) if t_line is not None and t_pred in ("OVER", "UNDER") else None
        winner_prob = decision.get("1X2_probability")
        # The archived "positive settlement probability" is unconditional and
        # includes push mass. Binary Brier/log-loss targets below exclude pushes,
        # so diagnostics/calibration must use the conditional probability among
        # decisive (win-or-loss) outcomes. Preserve the unconditional mass too.
        ah_dist = record.get("markets", {}).get("model", {}).get("asian_handicap_home", {})
        ah_home_positive = float(ah_dist.get("full_win", 0.0)) + float(ah_dist.get("half_win", 0.0))
        ah_home_negative = float(ah_dist.get("full_loss", 0.0)) + float(ah_dist.get("half_loss", 0.0))
        if ah_pred == "HOME":
            ah_positive, ah_negative = ah_home_positive, ah_home_negative
        else:
            ah_positive, ah_negative = ah_home_negative, ah_home_positive
        ah_decisive = ah_positive + ah_negative
        handicap_positive_raw = decision.get("asian_handicap_positive_settlement_probability")
        handicap_prob = ah_positive / ah_decisive if ah_decisive > 0 else handicap_positive_raw

        total_dist = record.get("markets", {}).get("model", {}).get("total", {})
        over_positive = float(total_dist.get("full_win", 0.0)) + float(total_dist.get("half_win", 0.0))
        over_negative = float(total_dist.get("full_loss", 0.0)) + float(total_dist.get("half_loss", 0.0))
        if t_pred == "OVER":
            total_positive, total_negative = over_positive, over_negative
        else:
            total_positive, total_negative = over_negative, over_positive
        total_decisive = total_positive + total_negative
        total_positive_raw = decision.get("total_positive_settlement_probability")
        total_prob = total_positive / total_decisive if total_decisive > 0 else total_positive_raw
        handicap_pred = ah_pred
    else:
        winner_pred = decision.get("winner")
        handicap_pred = decision.get("handicap") or decision.get("spread")
        total_pred = decision.get("total")
        # Current NBA/CBA forecast records separate the market lean from
        # price-evaluation status. Review the archived lean when the action
        # field is NO_PRICE_EVALUATION; otherwise market outcomes silently
        # disappear from post-match samples.
        if handicap_pred not in ("HOME", "AWAY") and decision.get("handicap_lean") in ("HOME", "AWAY"):
            handicap_pred = decision["handicap_lean"]
        if total_pred not in ("OVER", "UNDER") and decision.get("total_lean") in ("OVER", "UNDER"):
            total_pred = decision["total_lean"]
        if sport == "CBA":
            winner_pred = winner_pred if winner_pred in ("HOME", "AWAY") else direction_from_legacy_cba(winner_pred, "winner")
            if isinstance(handicap_pred, dict):
                handicap_pred = handicap_pred.get("recommendation")
            if isinstance(total_pred, dict):
                total_pred = total_pred.get("recommendation")
            if handicap_pred not in ("HOME", "AWAY"):
                legacy_handicap = str(handicap_pred or "")
                if legacy_handicap in ("HOME_GIVE_POINTS", "HOME_FAVORITE", "HOME_COVER"):
                    handicap_pred = "HOME"
                elif legacy_handicap in ("AWAY_RECEIVE_POINTS", "AWAY_UNDERDOG", "AWAY_COVER"):
                    handicap_pred = "AWAY"
                else:
                    handicap_pred = direction_from_legacy_cba(handicap_pred, "handicap")
            if handicap_pred is None:
                handicap_pred = direction_from_legacy_cba(decision.get("spread_label"), "handicap")
            if total_pred not in ("OVER", "UNDER"):
                total_pred = direction_from_legacy_cba(total_pred, "total")
            if total_pred is None:
                total_pred = direction_from_legacy_cba(decision.get("total_label"), "total")
            # CBA archive generations use several explicit probability names.
            # Normalize them before calibration so a valid prediction is not
            # silently dropped as a missing market sample.
            if decision.get("handicap_probability") is None:
                key = "home_cover_probability" if handicap_pred == "HOME" else "away_cover_probability"
                if decision.get(key) is not None:
                    decision["handicap_probability"] = decision[key]
            if decision.get("total_probability") is None:
                key = "over_probability" if total_pred == "OVER" else "under_probability"
                if decision.get(key) is not None:
                    decision["total_probability"] = decision[key]
        winner_correct = (winner_pred == actual_winner) if winner_pred in ("HOME", "AWAY") else None
        handicap_market = markets.get("home_handicap") or markets.get("spread") or {}
        spread_line = handicap_market.get("home_line", handicap_market.get("line_home"))
        spread_result = asian_bucket(margin, float(spread_line)) if spread_line is not None else None
        if handicap_pred == "AWAY" and spread_result is not None:
            spread_result = inverse_bucket(spread_result)
        elif handicap_pred != "HOME":
            spread_result = None
        t_line = markets.get("total", {}).get("line")
        t_result = total_bucket(total, float(t_line), total_pred) if t_line is not None and total_pred in ("OVER", "UNDER") else None
        ah_result = spread_result
        t_pred = total_pred
        winner_prob = decision.get("winner_probability")
        if winner_prob is None:
            winner_prob = decision.get("winner_probabilities", {}).get("home" if winner_pred == "HOME" else "away")
        if winner_prob is None and isinstance(record.get("probabilities"), dict):
            winner_prob = record["probabilities"].get("home_win" if winner_pred == "HOME" else "away_win")
        spread_detail = decision.get("spread") if isinstance(decision.get("spread"), dict) else {}
        total_detail = decision.get("total") if isinstance(decision.get("total"), dict) else {}
        handicap_prob = decision.get("handicap_probability")
        if handicap_prob is None:
            handicap_prob = decision.get("handicap_lean_probability")
        if handicap_prob is None:
            handicap_prob = decision.get("spread_probability")
        if handicap_prob is None:
            side_key = "home_cover_probability" if handicap_pred == "HOME" else "away_cover_probability"
            handicap_prob = spread_detail.get(side_key)
        total_prob = decision.get("total_probability")
        if total_prob is None:
            total_prob = decision.get("total_lean_probability")
        if total_prob is None:
            side_key = "over_probability" if total_pred == "OVER" else "under_probability"
            total_prob = total_detail.get(side_key)
        # Early CBA forecasts stored line-qualified probabilities at the root.
        legacy_probabilities = record.get("probabilities", {})
        if isinstance(legacy_probabilities, dict):
            if handicap_prob is None:
                prefix = "home_cover" if handicap_pred == "HOME" else "away_cover"
                values = [v for k, v in legacy_probabilities.items() if str(k).startswith(prefix)]
                if len(values) == 1:
                    handicap_prob = values[0]
            if total_prob is None:
                prefix = "over" if total_pred == "OVER" else "under"
                values = [v for k, v in legacy_probabilities.items() if str(k).lower().startswith(prefix)]
                if len(values) == 1:
                    total_prob = values[0]

    # Legacy half-point CBA archives can carry inconsistent raw MC
    # cover frequencies. Keep directional settlement for review, but suppress
    # the suspect probability from calibration diagnostics.
    archived_simulation_integrity = {"status": "NOT_APPLICABLE"}
    if sport in ("NBA", "CBA") and isinstance(record.get("simulation"), dict):
        simulation_keys = record["simulation"]
        has_legacy_cover_schema = any(
            str(key).startswith(("home_plus_", "away_minus_"))
            and str(key).endswith("_cover_frequency")
            for key in simulation_keys
        )
        if has_legacy_cover_schema:
            try:
                archived_simulation_integrity = validate_archived_basketball_simulation(record)
            except (TypeError, ValueError) as exc:
                archived_simulation_integrity = {
                    "status": "INVALID",
                    "reason": str(exc),
                }
            if archived_simulation_integrity.get("status") == "INVALID":
                handicap_prob = None

    model_probabilities = record.get("model", {}).get("probabilities", {})
    if not model_probabilities and isinstance(record.get("simulation"), dict):
        model_probabilities = record["simulation"].get("probabilities", {})
    if not model_probabilities and isinstance(record.get("probabilities"), dict):
        model_probabilities = record["probabilities"]

    # Preserve the actual pregame score projection in the review sample. Older
    # review builds dropped this even when the canonical archive stored MC means,
    # preventing systematic home/away/total residual analysis.
    simulation = record.get("simulation", {}) if isinstance(record.get("simulation"), dict) else {}
    model_payload = record.get("model", {}) if isinstance(record.get("model"), dict) else {}
    projected_home = record.get("projected_home_score")
    if projected_home is None:
        projected_home = model_payload.get("projected_home_score")
    if projected_home is None:
        projected_home = simulation.get("mean_home_score")
    projected_away = record.get("projected_away_score")
    if projected_away is None:
        projected_away = model_payload.get("projected_away_score")
    if projected_away is None:
        projected_away = simulation.get("mean_away_score")
    projected_total = record.get("projected_total")
    if projected_total is None:
        projected_total = model_payload.get("projected_total")
    if projected_total is None and projected_home is not None and projected_away is not None:
        projected_total = float(projected_home) + float(projected_away)
    # PASS is a staking/market-action state. If a legacy archive omitted the
    # explicit total lean, preserve a diagnostic direction from the archived
    # score projection and observed market median.
    if t_pred not in ("OVER", "UNDER") and t_line is not None and projected_total is not None:
        t_pred = "OVER" if float(projected_total) > float(t_line) else "UNDER"
        t_result = total_bucket(total, float(t_line), t_pred)
    score_projection = None
    score_error = None
    shadow_score_review = shadow_score_diagnostics(record, hs, aws)
    if projected_home is not None and projected_away is not None:
        projected_home, projected_away = float(projected_home), float(projected_away)
        score_source = (
            "archived_expected_goals" if sport == "FOOTBALL"
            else "archived_projected_scores"
            if model_payload.get("projected_home_score") is not None
            and model_payload.get("projected_away_score") is not None
            else "simulation.mean_scores" if simulation.get("mean_home_score") is not None
            else "archived_projected_scores"
        )
        projected_total = float(projected_total) if projected_total is not None else projected_home + projected_away
        score_projection = {
            "home_score": projected_home,
            "away_score": projected_away,
            "total": projected_total,
            "margin": projected_home - projected_away,
            "source": score_source
        }
        score_error = {
            "home": hs - projected_home,
            "away": aws - projected_away,
            "total": total - projected_total,
            "margin": margin - projected_home + projected_away
        }

    has_forecast = any(value is not None for value in (
        winner_pred, winner_prob, handicap_pred, handicap_prob, t_pred, total_prob
    ))
    decision_at = (record.get("archive", {}).get("decision_at")
                   or record.get("decision_at") or record.get("captured_at")
                   or record.get("archive", {}).get("created_at"))
    kickoff = record.get("identity", {}).get("kickoff") or record.get("scheduled_start")
    pregame_verified = _verified_pregame_cutoff(decision_at, kickoff)
    stored_production_eligible = (
        record.get("production_calibration_eligible") is True
        or decision.get("production_calibration_eligible") is True
    )
    stored_market_flags = (record.get("market_calibration_eligibility")
                           or decision.get("market_calibration_eligibility") or {})
    reconstructed_flags, evidence_status = _historical_market_evidence(
        record, sport, decision, decision_at, kickoff, handicap_pred,
        handicap_prob, t_pred, total_prob, winner_pred, winner_prob, model_probabilities
    )
    calibration_eligibility = {
        key: bool(pregame_verified and (
            (stored_production_eligible and stored_market_flags.get(key) is True)
            or reconstructed_flags.get(key) is True
        ))
        for key in ("winner", "football_1x2", "handicap", "total")
    }
    if archived_simulation_integrity.get("status") == "INVALID":
        calibration_eligibility["handicap"] = False
    production_eligible = any(calibration_eligibility.values())
    movement_recommendations = (
        {"asian_handicap": handicap_pred, "total_goals": t_pred}
        if sport == "FOOTBALL"
        else {"handicap": handicap_pred, "total": t_pred}
    )
    movement_diagnostics = build_market_movement_diagnostics(
        sport, record.get("markets", {}).get("page", {}), movement_recommendations
    )
    return {
        "canonical_id": record["canonical_id"], "sport": sport,
        "decision_at": decision_at,
        "kickoff": kickoff,
        "pregame_verified": pregame_verified,
        "production_calibration_eligible": production_eligible,
        "market_calibration_eligibility": calibration_eligibility,
        "production_eligibility_basis": (
            "EXPLICIT_ARCHIVE_FLAG" if stored_production_eligible
            else evidence_status
        ),
        "revision_validation": record.get("_revision_validation", {"status": "NO_REVISION_VALIDATION_REQUIRED"}),
        "archived_simulation_integrity": archived_simulation_integrity,
        "market_movement_diagnostics": movement_diagnostics,
        "home_team": record.get("identity", {}).get("home_team") or record.get("teams", {}).get("home"),
        "away_team": record.get("identity", {}).get("away_team") or record.get("teams", {}).get("away"),
        "prediction": {
            "winner": winner_pred, "winner_probability": winner_prob,
            "handicap": handicap_pred, "handicap_probability": handicap_prob,
            "handicap_positive_settlement_probability": (handicap_positive_raw if sport == "FOOTBALL" else handicap_prob),
            "total": t_pred, "total_probability": total_prob,
            "total_positive_settlement_probability": (total_positive_raw if sport == "FOOTBALL" else total_prob),
            "probabilities": model_probabilities,
            "score_projection": score_projection
        },
        "score_error": score_error,
        "shadow_score_review": shadow_score_review,
        "actual": {"home_score": hs, "away_score": aws, "total": total, "winner": actual_winner},
        "settlement": {
            "winner_correct": (None if winner_correct is None else bool(winner_correct)),
            "handicap_result": ah_result,
            "total_result": t_result
        },
        "market_lines": {
            "handicap": markets.get("asian_handicap_home", {}).get("home_line") if sport == "FOOTBALL" else (markets.get("home_handicap") or markets.get("spread") or {}).get("home_line", (markets.get("home_handicap") or markets.get("spread") or {}).get("line_home")),
            "total": markets.get("total", {}).get("line")
        },
        "market_action_status": {
            "handicap": decision.get("handicap"),
            "total": decision.get("total"),
        },
        "sample_role": ("post_match_supervised_evaluation_and_error_analysis" if has_forecast
                        else "score_training_only_no_pregame_forecast"),
        "training_policy": ("eligible_for_forecast_error_analysis; market_calibration_requires_explicit_eligibility_and_verified_pregame_cutoff"
                            if has_forecast else "score_model_update_only; excluded_from_market_calibration_and_forecast_accuracy")
    }


def confidence_diagnostics(samples: list[dict], probability_key: str, outcome_key: str) -> dict:
    """Diagnostic-only calibration metrics for the selected side in archived forecasts."""
    rows = []
    for sample in samples:
        prediction = sample.get("prediction", {})
        probability = prediction.get(probability_key)
        settlement = sample.get("settlement", {})
        raw_outcome = settlement.get(outcome_key)
        if probability is None or raw_outcome is None:
            continue
        if outcome_key == "winner_correct":
            target = float(bool(raw_outcome))
        else:
            if raw_outcome == "push":
                continue
            if raw_outcome in ("full_win", "half_win"):
                target = 1.0
            elif raw_outcome in ("full_loss", "half_loss"):
                target = 0.0
            else:
                continue
        p = float(probability)
        if not 0.0 <= p <= 1.0:
            continue
        rows.append((p, target))
    if not rows:
        return {"samples": 0, "brier": None, "log_loss": None,
                "mean_confidence": None, "observed_positive_rate": None,
                "high_confidence_misses_ge_75": 0}
    eps = 1e-12
    n = len(rows)
    return {
        "samples": n,
        "brier": sum((p-y)**2 for p, y in rows) / n,
        "log_loss": -sum(y*math.log(max(eps,p)) + (1-y)*math.log(max(eps,1-p))
                         for p, y in rows) / n,
        "mean_confidence": sum(p for p, _ in rows) / n,
        "observed_positive_rate": sum(y for _, y in rows) / n,
        "high_confidence_misses_ge_75": sum(p >= 0.75 and y == 0.0 for p, y in rows),
    }


def market_movement_outcome_summary(samples: list[dict]) -> dict:
    """Count settled outcomes by market-movement alignment; diagnostic only."""
    summary = {}
    for sport in SPORTS:
        summary[sport] = {}
        subset = [row for row in samples if row.get("sport") == sport]
        for market, outcome_key in (("handicap", "handicap_result"), ("total", "total_result")):
            groups = {
                key: {"samples": 0, "full_wins": 0, "half_wins": 0, "pushes": 0,
                      "half_losses": 0, "full_losses": 0, "_probability_rows": []}
                for key in ("ALIGNED", "CONFLICT", "NEUTRAL", "NOT_COMPARABLE")
            }
            for row in subset:
                diagnostic = row.get("market_movement_diagnostics", {}).get("markets", {}).get(market, {})
                outcome = row.get("settlement", {}).get(outcome_key)
                if outcome not in ("full_win", "half_win", "push", "half_loss", "full_loss"):
                    continue
                if diagnostic.get("status") == "NOT_COMPARABLE" or "conflict" not in diagnostic:
                    group = "NOT_COMPARABLE"
                elif diagnostic.get("market_movement_direction") == "NO_MATERIAL_MOVE":
                    group = "NEUTRAL"
                elif diagnostic.get("conflict"):
                    group = "CONFLICT"
                else:
                    group = "ALIGNED"
                groups[group]["samples"] += 1
                field = {
                    "full_win": "full_wins", "half_win": "half_wins", "push": "pushes",
                    "half_loss": "half_losses", "full_loss": "full_losses"
                }[outcome]
                groups[group][field] += 1
                if outcome != "push":
                    probability_key = "handicap_probability" if market == "handicap" else "total_probability"
                    probability = row.get("prediction", {}).get(probability_key)
                    try:
                        probability = float(probability)
                    except (TypeError, ValueError):
                        probability = None
                    if probability is not None and math.isfinite(probability) and 0.0 <= probability <= 1.0:
                        target = 1.0 if outcome in ("full_win", "half_win") else 0.0
                        groups[group]["_probability_rows"].append((probability, target))
            for values in groups.values():
                win_units = values["full_wins"] + 0.5 * values["half_wins"]
                loss_units = values["full_losses"] + 0.5 * values["half_losses"]
                values["decisive_win_rate"] = (
                    round(win_units / (win_units + loss_units), 4)
                    if win_units + loss_units else None
                )
                probability_rows = values.pop("_probability_rows")
                n = len(probability_rows)
                eps = 1e-12
                values["probability_samples"] = n
                values["brier"] = (
                    round(sum((p - y) ** 2 for p, y in probability_rows) / n, 6)
                    if n else None
                )
                values["log_loss"] = (
                    round(-sum(y * math.log(max(eps, p)) + (1 - y) * math.log(max(eps, 1 - p))
                               for p, y in probability_rows) / n, 6)
                    if n else None
                )
                values["mean_predicted_probability"] = (
                    round(sum(p for p, _ in probability_rows) / n, 6) if n else None
                )
                values["observed_win_rate"] = (
                    round(sum(y for _, y in probability_rows) / n, 6) if n else None
                )
            summary[sport][market] = groups
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--archive-root", default="historical_archive/predictions")
    p.add_argument("--results", default="historical_archive/reviews/verified_results_2026-12-20.json")
    p.add_argument("--output", default="reports/review_samples_2026-12-20.json")
    a = p.parse_args()
    root = Path(a.archive_root)
    ledger = json.loads(Path(a.results).read_text(encoding="utf-8"))
    ids = [x["canonical_id"] for x in ledger["records"]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate canonical IDs in result ledger")
    canonical_records = [load_record(root, x["canonical_id"]) for x in ledger["records"]]
    for record, result in zip(canonical_records, ledger["records"]):
        validate_review_ledger_date(record, ledger["review_date"], result)
    rows = [build_one(record, result) for record, result in zip(canonical_records, ledger["records"])]
    counts = {}
    for sport in SPORTS:
        subset = [x for x in rows if x["sport"] == sport]
        winner_evaluable = [x for x in subset if x["settlement"]["winner_correct"] is not None]
        score_evaluable = [x for x in subset if x.get("score_error") is not None]
        score_count = len(score_evaluable)
        counts[sport] = {
            "samples": len(subset),
            "score_projection_evaluable_samples": score_count,
            "score_mae_per_team": (
                sum(abs(x["score_error"]["home"]) + abs(x["score_error"]["away"])
                    for x in score_evaluable) / (2 * score_count)
                if score_count else None
            ),
            "mean_home_score_error_actual_minus_predicted": (
                sum(x["score_error"]["home"] for x in score_evaluable) / score_count
                if score_count else None
            ),
            "mean_away_score_error_actual_minus_predicted": (
                sum(x["score_error"]["away"] for x in score_evaluable) / score_count
                if score_count else None
            ),
            "mean_total_error_actual_minus_predicted": (
                sum(x["score_error"]["total"] for x in score_evaluable) / score_count
                if score_count else None
            ),
            "score_training_only_samples": sum(x["sample_role"] == "score_training_only_no_pregame_forecast" for x in subset),
            "market_calibration_eligible_samples": sum(any(x.get("market_calibration_eligibility", {}).values()) for x in subset),
            "winner_evaluable_samples": len(winner_evaluable),
            "winner_correct": sum(x["settlement"]["winner_correct"] is True for x in winner_evaluable),
            "winner_accuracy": sum(x["settlement"]["winner_correct"] is True for x in winner_evaluable) / len(winner_evaluable) if winner_evaluable else None,
            "handicap_full_or_half_wins": sum(x["settlement"]["handicap_result"] in ("full_win", "half_win") for x in subset),
            "total_full_or_half_wins": sum(x["settlement"]["total_result"] in ("full_win", "half_win") for x in subset),
            "probability_diagnostics": {
                "winner": confidence_diagnostics(subset, "winner_probability", "winner_correct"),
                "handicap": confidence_diagnostics(subset, "handicap_probability", "handicap_result"),
                "total": confidence_diagnostics(subset, "total_probability", "total_result"),
            }
        }
    shadow_score_comparison = {}
    for sport in SPORTS:
        shadow_rows = [row["shadow_score_review"] for row in rows
                       if row["sport"] == sport and row.get("shadow_score_review")]
        shadow_score_comparison[sport] = {
            "samples": len(shadow_rows),
            "baseline_per_team_mae": (
                sum(row["baseline"]["per_team_mae"] for row in shadow_rows) / len(shadow_rows)
                if shadow_rows else None
            ),
            "candidate_per_team_mae": (
                sum(row["candidate"]["per_team_mae"] for row in shadow_rows) / len(shadow_rows)
                if shadow_rows else None
            ),
            "candidate_minus_baseline_per_team_mae": (
                sum(row["candidate_minus_baseline"]["per_team_mae"] for row in shadow_rows) / len(shadow_rows)
                if shadow_rows else None
            ),
            "candidate_minus_baseline_total_mae": (
                sum(row["candidate_minus_baseline"]["total_mae"] for row in shadow_rows) / len(shadow_rows)
                if shadow_rows else None
            ),
            "candidate_minus_baseline_margin_mae": (
                sum(row["candidate_minus_baseline"]["margin_mae"] for row in shadow_rows) / len(shadow_rows)
                if shadow_rows else None
            ),
        }
    report = {
        "review_date": ledger["review_date"], "status": "BUILT_FROM_CANONICAL_FORECASTS_AND_RESULT_LEDGER",
        "sample_count": len(rows), "by_sport": counts, "samples": rows,
        "shadow_score_comparison": shadow_score_comparison,
        "market_movement_outcomes": market_movement_outcome_summary(rows),
        "limitations": [
            "This one-day review set is too small for standalone core-model refitting.",
            "Market settlements are derived from each archived signed line and standard quarter-line rules.",
            "Samples must remain later than historical training cutoffs for honest forward validation."
        ]
    }
    target = Path(a.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(target), "samples": len(rows), "by_sport": counts}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
