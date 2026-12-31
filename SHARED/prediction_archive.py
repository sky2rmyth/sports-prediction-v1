"""Create immutable, sport-isolated match records for every candidate forecast."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import median
import re
from typing import Any

from SHARED.archive import append_match_revision, next_match_id, write_match_record

ALLOWED_SPORTS = {"NBA", "CBA", "FOOTBALL"}


def sync_id_sequence(root: str | Path, sport: str, canonical_id: str | None = None) -> dict[str, int]:
    """Reconcile the persisted sequence with every canonical record before returning."""
    if sport not in ALLOWED_SPORTS:
        raise ValueError(f"unsupported sport: {sport!r}")
    root_path = Path(root)
    sequence_path = root_path / "ID_SEQUENCE.json"
    if sequence_path.exists():
        raw = json.loads(sequence_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("ID_SEQUENCE.json must contain a JSON object")
        sequence = {}
        for key in ALLOWED_SPORTS:
            value = raw.get(key, 0)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"ID_SEQUENCE.json field {key} must be a non-negative integer")
            sequence[key] = value
    else:
        sequence = {key: 0 for key in ALLOWED_SPORTS}

    records_dir = root_path / sport / "records"
    pattern = re.compile(rf"^{re.escape(sport)}-(\d+)\.json$")
    highest = sequence[sport]
    if records_dir.exists():
        for path in records_dir.glob("*.json"):
            match = pattern.fullmatch(path.name)
            if match:
                highest = max(highest, int(match.group(1)))
    if canonical_id is not None:
        match = pattern.fullmatch(f"{canonical_id}.json")
        if not match:
            raise ValueError("canonical_id does not match sport sequence")
        highest = max(highest, int(match.group(1)))
    sequence[sport] = highest

    sequence_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = sequence_path.with_suffix(sequence_path.suffix + ".tmp")
    serialized = json.dumps(sequence, ensure_ascii=False, indent=2) + "\n"
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(serialized)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, sequence_path)
    return sequence


def _aware_before(value: str | None, cutoff: datetime) -> bool:
    if not value:
        return False
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed < cutoff


def _valid_probability(value: Any) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and 0.0 <= number <= 1.0


def complete_bookmaker_market_counts(page_markets: dict, sport: str) -> dict[str, int]:
    """Count distinct books with paired, direction-verified opening/current market quotes."""
    counts = {"asian_handicap": set(), "total": set()}
    if not isinstance(page_markets, dict):
        return {key: 0 for key in counts}
    books = page_markets.get("bookmakers")
    if not isinstance(books, list):
        return {key: 0 for key in counts}

    def finite(value):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return False
        return math.isfinite(number)

    def odds_format(snapshot):
        odds = snapshot.get("odds") if isinstance(snapshot.get("odds"), dict) else snapshot
        return str(odds.get("odds_format", snapshot.get("odds_format", ""))).lower()

    def valid_prices(snapshot, keys):
        odds = snapshot.get("odds") if isinstance(snapshot.get("odds"), dict) else snapshot
        fmt = odds_format(snapshot)
        if fmt in ("hong_kong", "hongkong", "hk"):
            minimum = 0.0
        elif fmt == "decimal":
            minimum = 1.0
        else:
            return False
        return all(finite(odds.get(key)) and float(odds[key]) > minimum for key in keys)

    for book in books:
        if not isinstance(book, dict):
            continue
        market = str(book.get("market") or "").lower()
        if market in ("spread", "asian_handicap"):
            market = "asian_handicap"
        elif market in ("total_goals",):
            market = "total"
        if market not in counts:
            continue
        company = str(book.get("company") or book.get("source_company") or "").strip()
        opening, current = book.get("opening"), book.get("current")
        if not company or not isinstance(opening, dict) or not isinstance(current, dict):
            continue
        if market == "asian_handicap":
            valid = (
                opening.get("direction_verified") is True
                and current.get("direction_verified") is True
                and finite(opening.get("home_signed_line"))
                and finite(current.get("home_signed_line"))
                and odds_format(opening) == odds_format(current)
                and valid_prices(opening, ("home_handicap_odds", "away_handicap_odds"))
                and valid_prices(current, ("home_handicap_odds", "away_handicap_odds"))
            )
        else:
            valid = (
                finite(opening.get("total_line"))
                and finite(current.get("total_line"))
                and odds_format(opening) == odds_format(current)
                and valid_prices(opening, ("over_odds", "under_odds"))
                and valid_prices(current, ("over_odds", "under_odds"))
            )
        if valid:
            counts[market].add(company)
    return {key: len(value) for key, value in counts.items()}


def _production_eligibility(sport: str, result: dict, source_url: str | None,
                            kickoff: str | None, source_captured_at: str | None,
                            decision_at: str) -> tuple[bool, dict[str, bool]]:
    """Gate calibration samples on immutable pregame evidence and market-specific outputs."""
    flags = {"winner": False, "football_1x2": False, "handicap": False, "total": False}
    page = result.get("page_markets", {})
    snapshot = result.get("page_snapshot")
    summary_evidence = bool(page.get("opening") and page.get("current") and page.get("odds"))
    bookmaker_counts = complete_bookmaker_market_counts(page, sport)
    bookmaker_evidence = any(count >= 3 for count in bookmaker_counts.values())
    snapshot_valid = bool(snapshot) and (not isinstance(snapshot, str) or bool(snapshot.strip()))
    if not (source_url and snapshot_valid and (summary_evidence or bookmaker_evidence)
            and kickoff and source_captured_at):
        return False, flags
    try:
        kickoff_dt = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00"))
    except ValueError:
        return False, flags
    if kickoff_dt.tzinfo is None:
        return False, flags
    if not (_aware_before(source_captured_at, kickoff_dt)
            and _aware_before(decision_at, kickoff_dt)):
        return False, flags

    probabilities = result.get("probabilities", {})
    rec = result.get("recommendations", {})
    markets = result.get("markets", {})
    if sport in ("NBA", "CBA"):
        flags["winner"] = (
            rec.get("winner") in ("HOME", "AWAY")
            and _valid_probability(probabilities.get("home_win"))
            and _valid_probability(probabilities.get("away_win"))
            and abs(float(probabilities["home_win"]) + float(probabilities["away_win"]) - 1.0) <= 1e-6
        )
        handicap = markets.get("home_handicap", {})
        handicap_pick = rec.get("handicap_lean") if rec.get("handicap_lean") in ("HOME", "AWAY") else rec.get("handicap")
        handicap_probability = rec.get("handicap_lean_probability", rec.get("handicap_probability"))
        flags["handicap"] = (
            (summary_evidence or bookmaker_counts["asian_handicap"] >= 3)
            and handicap_pick in ("HOME", "AWAY")
            and _valid_probability(handicap.get("home_cover"))
            and _valid_probability(handicap.get("away_cover"))
            and _valid_probability(handicap_probability)
        )
        total = markets.get("total", {})
        total_pick = rec.get("total_lean") if rec.get("total_lean") in ("OVER", "UNDER") else rec.get("total")
        total_probability = rec.get("total_lean_probability", rec.get("total_probability"))
        flags["total"] = (
            (summary_evidence or bookmaker_counts["total"] >= 3)
            and total_pick in ("OVER", "UNDER")
            and _valid_probability(total.get("over"))
            and _valid_probability(total.get("under"))
            and _valid_probability(total_probability)
        )
    elif sport == "FOOTBALL":
        vector = [probabilities.get(key) for key in ("home_win", "draw", "away_win")]
        flags["football_1x2"] = (
            rec.get("1X2") in ("HOME_WIN", "DRAW", "AWAY_WIN")
            and all(_valid_probability(value) for value in vector)
            and abs(sum(float(value) for value in vector) - 1.0) <= 1e-6
        )
        handicap = markets.get("asian_handicap_home", {})
        flags["handicap"] = (
            rec.get("asian_handicap") in ("HOME", "AWAY")
            and all(_valid_probability(handicap.get(key)) for key in
                    ("full_win", "half_win", "push", "half_loss", "full_loss"))
            and _valid_probability(rec.get("asian_handicap_home_conditional_win_probability"))
            and _valid_probability(rec.get("asian_handicap_away_conditional_win_probability"))
        )
        total = markets.get("total", {})
        flags["total"] = (
            rec.get("total_goals") in ("OVER", "UNDER")
            and all(_valid_probability(total.get(key)) for key in
                    ("full_win", "half_win", "push", "half_loss", "full_loss"))
            and _valid_probability(rec.get("total_over_conditional_win_probability"))
            and _valid_probability(rec.get("total_under_conditional_win_probability"))
        )
    return any(flags.values()), flags


def _finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _validate_basketball_market_consistency(sport: str, result: dict[str, Any]) -> None:
    """Reject signed-line, market-line, or recommendation contradictions before archiving."""
    if sport not in ("NBA", "CBA"):
        return

    recommendations = result.get("recommendations", {})
    markets = result.get("markets", {})
    handicap = markets.get("home_handicap", {})
    total = markets.get("total", {})
    page_markets = result.get("page_markets", {})
    current = page_markets.get("current", {}) if isinstance(page_markets, dict) else {}

    model_line = _finite_number(handicap.get("home_line"))
    page_line = _finite_number(current.get("home_spread"))
    if model_line is not None and page_line is not None and abs(model_line - page_line) > 0.25:
        raise ValueError(
            f"{sport} handicap line mismatch: model home_line={model_line}, "
            f"page current home_spread={page_line}; both must use the signed home-team convention"
        )

    snapshot = result.get("page_snapshot")
    if isinstance(snapshot, dict) and page_line is not None:
        rows = snapshot.get("odds_rows", [])
        raw_lines = []
        if isinstance(rows, list):
            for row in rows:
                current_row = row.get("current", {}) if isinstance(row, dict) else {}
                value = _finite_number(current_row.get("home_spread"))
                if value is not None:
                    raw_lines.append(value)
        if len(raw_lines) >= 3:
            source_median = float(median(raw_lines))
            sign_conflict = (
                source_median * page_line < 0
                and abs(source_median) >= 1.0
                and abs(page_line) >= 1.0
            )
            if sign_conflict or abs(source_median - page_line) > 1.0:
                raise ValueError(
                    f"{sport} signed handicap conflicts with raw bookmaker rows: "
                    f"page current home_spread={page_line}, raw-row median={source_median}; "
                    "check whether the home/away handicap orientation was reversed"
                )

    home_cover = _finite_number(handicap.get("home_cover"))
    if home_cover is not None and recommendations.get("handicap") in ("HOME", "AWAY"):
        expected = "HOME" if home_cover >= 0.5 else "AWAY"
        if recommendations.get("handicap") != expected:
            raise ValueError(
                f"{sport} handicap recommendation contradicts home_cover={home_cover}: "
                f"expected {expected}, got {recommendations.get('handicap')!r}"
            )
        probability = _finite_number(recommendations.get("handicap_probability"))
        if probability is not None and abs(probability - max(home_cover, 1.0 - home_cover)) > 1e-6:
            raise ValueError(f"{sport} handicap_probability does not match the selected-side probability")

    over = _finite_number(total.get("over"))
    if over is not None and recommendations.get("total") in ("OVER", "UNDER"):
        expected = "OVER" if over >= 0.5 else "UNDER"
        if recommendations.get("total") != expected:
            raise ValueError(
                f"{sport} total recommendation contradicts over={over}: "
                f"expected {expected}, got {recommendations.get('total')!r}"
            )
        probability = _finite_number(recommendations.get("total_probability"))
        if probability is not None and abs(probability - max(over, 1.0 - over)) > 1e-6:
            raise ValueError(f"{sport} total_probability does not match the selected-side probability")


def archive_forecast(
    root: str | Path,
    *,
    sport: str,
    competition: str,
    home_team: str,
    away_team: str,
    result: dict[str, Any],
    event_id: str | None = None,
    source_url: str | None = None,
    kickoff: str | None = None,
    source_captured_at: str | None = None,
) -> dict[str, str]:
    """Append one complete prediction envelope; never overwrite an existing ID."""
    if sport not in ALLOWED_SPORTS:
        raise ValueError(f"unsupported sport: {sport!r}")
    _validate_basketball_market_consistency(sport, result)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    captured = source_captured_at or now
    decision_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    event_id = event_id or "generated-" + sha256(
        f"{sport}|{competition}|{captured[:10]}|{home_team}|{away_team}".encode("utf-8")
    ).hexdigest()[:16]
    root_path = Path(root)
    records_dir = root_path / sport / "records"
    if records_dir.exists():
        for existing_path in records_dir.glob(f"{sport}-*.json"):
            existing = json.loads(existing_path.read_text(encoding="utf-8"))
            if str(existing.get("event_id")) == str(event_id):
                revisions = existing.get("revisions", [])
                revision_id = f"forecast-{len(revisions) + 1:03d}"
                revision = {
                    "revision_id": revision_id,
                    "created_at": decision_at,
                    "reason": "new pregame forecast for an already archived fixture",
                    "forecast": result,
                    "source_url": source_url,
                }
                path, digest = append_match_revision(root_path, sport, existing["canonical_id"], revision)
                sync_id_sequence(root_path, sport, existing["canonical_id"])
                return {"canonical_id": existing["canonical_id"], "revision_id": revision_id,
                        "path": str(path), "sha256": digest}

    # Reconcile first; record creation uses exclusive mode and therefore refuses ID reuse.
    sync_id_sequence(root_path, sport)
    canonical_id = next_match_id(root_path, sport)
    markets = result.get("markets", {})
    missing = []
    if not source_url:
        missing.append("source_url_or_page_snapshot")
    if not kickoff:
        missing.append("kickoff_or_tipoff")
    if not markets:
        missing.append("exact_market_lines")
    page_markets = result.get("page_markets", {})
    bookmaker_counts = complete_bookmaker_market_counts(page_markets, sport)
    complete_bookmaker_evidence = (
        bookmaker_counts["asian_handicap"] >= 3 and bookmaker_counts["total"] >= 3
    )
    if not page_markets.get("opening") and not complete_bookmaker_evidence:
        missing.append("opening_lines")
    if not page_markets.get("current") and not complete_bookmaker_evidence:
        missing.append("current_lines")
    if not page_markets.get("odds") and not complete_bookmaker_evidence:
        missing.append("market_odds")
    if not source_captured_at:
        missing.append("original_page_capture_timestamp")
    page_snapshot = result.get("page_snapshot")
    if not page_snapshot:
        missing.append("immutable_page_snapshot")

    production_eligible, market_eligibility = _production_eligibility(
        sport, result, source_url, kickoff, source_captured_at, decision_at
    )
    record = {
        "canonical_id": canonical_id,
        "sport": sport,
        "competition": competition,
        "event_id": str(event_id),
        "source_captured_at": captured,
        "decision_at": decision_at,
        "production_calibration_eligible": production_eligible,
        "market_calibration_eligibility": market_eligibility,
        "model_version": str(result.get("model", f"{sport.lower()}-candidate")),
        "identity": {
            "canonical_id": canonical_id,
            "sport": sport,
            "competition": competition,
            "home_team": home_team,
            "away_team": away_team,
            "kickoff": kickoff,
        },
        "page_extraction": {
            "extraction_status": "VERIFIED_PAGE_INPUT" if page_snapshot and source_url and not missing else "PARTIAL_MODEL_INPUT",
            "source_url": source_url,
            "page_snapshot": page_snapshot,
            "missing_fields": missing,
            "conflicts": [],
        },
        "markets": {"page": page_markets, "model": markets},
        "context": {},
        "model": {
            "model_name": result.get("model"),
            "trained_games": result.get("trained_games"),
            "projected_home_score": result.get("projected_home_score"),
            "projected_away_score": result.get("projected_away_score"),
            "projected_total": result.get("projected_total"),
            "projected_home_margin": result.get("projected_home_margin"),
            "expected_home_goals": result.get("expected_home_goals"),
            "expected_away_goals": result.get("expected_away_goals"),
            "probabilities": result.get("probabilities", {}),
            "baseline_probabilities": result.get("baseline_probabilities", {}),
            "baseline_markets": result.get("baseline_markets", {}),
            "uncertainty": result.get("uncertainty", {}),
        },
        "analysis": {
            "recommendations": result.get("recommendations", {}),
            "model_status": result.get("model_status", "CANDIDATE"),
            "note": "Model forecast archived as a first-party validation sample; market settlement must be appended after the event.",
        },
        "simulation": result.get("simulation", {}),
        "score_residual_shadow": result.get("score_residual_shadow"),
        "score_projection_shadow": result.get("score_projection_shadow"),
        "decision": result.get("recommendations", {}),
        "forward_validation": result.get("market_calibration", {"status": "NOT_AVAILABLE", "forward_validation": False}),
        "market_movement_diagnostics": result.get("market_movement_diagnostics", {
            "status": "NOT_AVAILABLE",
            "probabilities_adjusted": False,
        }),
        "archive": {
            "created_at": decision_at,
            "source_url": source_url,
            "record_sha256": None,
        },
        "post_match": None,
    }
    path, digest = write_match_record(root_path, record)
    # Update the persistent counter only after the immutable record exists.
    sync_id_sequence(root_path, sport, canonical_id)
    return {"canonical_id": canonical_id, "path": str(path), "sha256": digest}
