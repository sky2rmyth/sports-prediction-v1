"""Build a leakage-guarded historical football page-context research dataset.

This is research-only: it never changes production artifacts or probabilities.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from SHARED.run_prediction_request import resolve_page_context_capture
from SHARED.titan007_football_context_parser import parse_titan007_football_context
from SHARED.walk_forward_eval import load_games

ROOT = Path(__file__).resolve().parents[1]
MIN_MATCHED_FIXTURES = 500
MIN_FEATURE_COVERAGE = 0.60


def _aware(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("MISSING_TIMESTAMP")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("TIMEZONE_REQUIRED")
    return parsed


def capture_is_pre_kickoff(captured_at: Any, kickoff: Any) -> bool:
    """Require both timestamps to be timezone-aware and capture strictly before kickoff."""
    try:
        return _aware(captured_at) < _aware(kickoff)
    except (TypeError, ValueError):
        return False


_TEAM_LABEL_ALIASES = {
    "阿斯顿维拉": "aston villa",
    "利物浦": "liverpool",
    "布里斯班狮吼": "brisbane roar",
    "珀斯光荣": "perth glory",
    "brighton": "brighton hove albion",
}
_TEAM_SUFFIXES = {"fc", "afc", "cf", "sc", "club"}


def _team_key(value: str) -> str:
    raw = " ".join(str(value).casefold().replace("&", " and ").split())
    raw = _TEAM_LABEL_ALIASES.get(raw, raw)
    tokens = [token for token in raw.split() if token not in {"and", "the"}]
    while tokens and tokens[-1] in _TEAM_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def fixture_key(day: str, home: str, away: str) -> tuple[str, str, str]:
    return (str(day).strip()[:10], _team_key(home), _team_key(away))


def match_completed_fixture(kickoff: str, home: str, away: str,
                            by_fixture: dict[tuple[str, str, str], list[dict]]) -> tuple[dict | None, dict]:
    """Join by ordered teams and a unique UTC/local calendar-date offset of at most one day."""
    target = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00")).date()
    base = fixture_key(target.isoformat(), home, away)
    candidates = []
    for offset in (-1, 0, 1):
        day = (target + timedelta(days=offset)).isoformat()
        candidates.extend(by_fixture.get((day, base[1], base[2]), []))
    # A repeated fixture within the tolerance window is ambiguous and must fail closed.
    if len(candidates) == 1:
        game = candidates[0]
        actual_date = datetime.fromisoformat(str(game["date"])[:10]).date()
        delta = (actual_date - target).days
        return game, {
            "method": "exact_date_ordered_teams" if delta == 0 else "unique_ordered_teams_within_one_day",
            "source_date_offset_days": delta,
        }
    return None, {
        "method": "NO_UNIQUE_MATCH_WITHIN_ONE_DAY",
        "candidate_count": len(candidates),
        "candidate_dates": sorted({str(row["date"]) for row in candidates}),
    }


def _capture_from_request(request: dict) -> dict | None:
    return resolve_page_context_capture("FOOTBALL", request, request.get("page_capture"))


def chronological_group_split(samples: list[dict]) -> dict:
    """Split strictly ordered samples by date groups; never split a calendar date."""
    ordered = sorted(samples, key=lambda row: (
        str(row["date"]), str(row.get("kickoff", "")), str(row.get("event_id", ""))
    ))
    dates = sorted({str(row["date"]) for row in ordered})
    if len(dates) < 3:
        return {
            "method": "strict_date_group_70_15_15",
            "train_rows": 0, "validation_rows": 0, "holdout_rows": len(ordered),
            "distinct_dates": len(dates),
            "train_date_range": None, "validation_date_range": None,
            "holdout_date_range": [dates[0], dates[-1]] if dates else None,
            "same_date_rows_must_remain_in_one_partition": True,
            "status": "BLOCKED_INSUFFICIENT_DISTINCT_DATES",
        }

    # Boundaries are selected over distinct dates, not individual rows.
    train_end = max(1, min(len(dates) - 2, round(len(dates) * 0.70)))
    validation_end = max(train_end + 1, min(len(dates) - 1, round(len(dates) * 0.85)))
    train_dates = set(dates[:train_end])
    validation_dates = set(dates[train_end:validation_end])
    holdout_dates = set(dates[validation_end:])

    train = [row for row in ordered if str(row["date"]) in train_dates]
    validation = [row for row in ordered if str(row["date"]) in validation_dates]
    holdout = [row for row in ordered if str(row["date"]) in holdout_dates]

    def date_range(rows: list[dict]) -> list[str] | None:
        return [str(rows[0]["date"]), str(rows[-1]["date"])] if rows else None

    return {
        "method": "strict_date_group_70_15_15",
        "train_rows": len(train),
        "validation_rows": len(validation),
        "holdout_rows": len(holdout),
        "distinct_dates": len(dates),
        "train_date_range": date_range(train),
        "validation_date_range": date_range(validation),
        "holdout_date_range": date_range(holdout),
        "same_date_rows_must_remain_in_one_partition": True,
        "status": "READY",
    }


def build_context_dataset(root: Path, games_path: Path) -> dict:
    games = load_games(str(games_path))
    by_fixture: dict[tuple[str, str, str], list[dict]] = {}
    for game in games:
        key = fixture_key(game["date"], game["home_team"], game["away_team"])
        by_fixture.setdefault(key, []).append(game)

    request_dir = root / "requests" / "predictions"
    request_files = sorted(request_dir.glob("FOOTBALL*.json"))
    rejected = Counter()
    captures: dict[str, dict] = {}

    for path in request_files:
        try:
            request = json.loads(path.read_text(encoding="utf-8"))
            capture = _capture_from_request(request)
            if not isinstance(capture, dict) or not isinstance(capture.get("raw_excerpt"), str):
                rejected["missing_full_page_capture"] += 1
                continue
            kickoff = request.get("kickoff") or capture.get("event_time") or capture.get("kickoff")
            captured_at = capture.get("captured_at") or request.get("source_captured_at")
            if not capture_is_pre_kickoff(captured_at, kickoff):
                rejected["capture_not_proven_pre_kickoff"] += 1
                continue
            parsed_kickoff = _aware(kickoff)
            context = parse_titan007_football_context(capture)
            event_id = str(request.get("event_id") or capture.get("event_id") or path.stem)
            row = {
                "event_id": event_id,
                "kickoff": parsed_kickoff.isoformat(),
                "captured_at": _aware(captured_at).isoformat(),
                "home_team": str(request.get("home_team") or capture.get("home_team") or ""),
                "away_team": str(request.get("away_team") or capture.get("away_team") or ""),
                "feature_vector": context.get("feature_vector", {}),
                "availability": context.get("availability", {}),
                "source_file": str(path.relative_to(root)),
            }
            # Keep the richest pre-kickoff capture per fixture; never use a post-kickoff revision.
            score = (sum(v is True for v in row["availability"].values()),
                     sum(isinstance(v, (int, float)) and not isinstance(v, bool)
                         for v in row["feature_vector"].values()),
                     row["captured_at"])
            old = captures.get(event_id)
            if old is None or score > old["_quality"]:
                row["_quality"] = score
                captures[event_id] = row
        except Exception as exc:
            rejected[f"parse_error:{type(exc).__name__}"] += 1

    samples = []
    unmatched = Counter()
    unmatched_examples = []
    for event_id, capture in captures.items():
        game, join_diagnostics = match_completed_fixture(
            capture["kickoff"], capture["home_team"], capture["away_team"], by_fixture
        )
        if game is None:
            unmatched["no_unique_ordered_fixture_within_one_day"] += 1
            target_key = fixture_key(capture["kickoff"], capture["home_team"], capture["away_team"])
            same_order = [
                row for rows_for_key in by_fixture.values() for row in rows_for_key
                if _team_key(row["home_team"]) == target_key[1]
                and _team_key(row["away_team"]) == target_key[2]
            ]
            reversed_order = [
                row for rows_for_key in by_fixture.values() for row in rows_for_key
                if _team_key(row["home_team"]) == target_key[2]
                and _team_key(row["away_team"]) == target_key[1]
            ]
            unmatched_examples.append({
                "event_id": event_id,
                "capture_fixture_key": list(target_key),
                **join_diagnostics,
                "same_order_candidate_dates": sorted({str(row["date"]) for row in same_order})[:8],
                "reversed_order_candidate_dates": sorted({str(row["date"]) for row in reversed_order})[:8],
                "same_order_candidate_count": len(same_order),
                "reversed_order_candidate_count": len(reversed_order),
            })
            continue
        samples.append({
            "event_id": event_id,
            "date": game["date"],
            "fixture_join": join_diagnostics,
            "home_team": game["home_team"],
            "away_team": game["away_team"],
            "home_score": int(game["home_score"]),
            "away_score": int(game["away_score"]),
            "captured_at": capture["captured_at"],
            "kickoff": capture["kickoff"],
            "features": capture["feature_vector"],
            "availability": capture["availability"],
            "source_file": capture["source_file"],
        })

    # Enforce chronological ordering and keep every calendar date in one partition.
    split = chronological_group_split(samples)
    samples = sorted(samples, key=lambda row: (
        str(row["date"]), str(row.get("kickoff", "")), str(row.get("event_id", ""))
    ))
    feature_counts = Counter()
    for sample in samples:
        feature_counts.update(
            key for key, value in sample["features"].items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        )
    n = len(samples)
    feature_coverage = {key: count / n for key, count in feature_counts.items()} if n else {}
    eligible_features = sorted(key for key, coverage in feature_coverage.items()
                               if coverage >= MIN_FEATURE_COVERAGE)
    dates = sorted({sample["date"] for sample in samples})
    enough = (n >= MIN_MATCHED_FIXTURES and len(eligible_features) >= 5
              and split["status"] == "READY")

    report = {
        "sport": "FOOTBALL",
        "status": "READY_FOR_TEMPORAL_SHADOW_FIT" if enough else "BLOCKED_INSUFFICIENT_REAL_CONTEXT_MATCHES",
        "production_effect": "NONE_RESEARCH_ONLY",
        "request_files_scanned": len(request_files),
        "unique_pre_kickoff_captures": len(captures),
        "matched_completed_fixtures": n,
        "unmatched_captures": dict(unmatched),
        "unmatched_examples": unmatched_examples[:30],
        "rejected_captures": dict(rejected),
        "date_range": [dates[0], dates[-1]] if dates else None,
        "chronological_split": split,
        "feature_coverage": {key: round(value, 4) for key, value in sorted(feature_coverage.items())},
        "eligible_features": eligible_features,
        "minimums": {
            "matched_fixtures": MIN_MATCHED_FIXTURES,
            "feature_coverage": MIN_FEATURE_COVERAGE,
            "eligible_feature_count": 5,
        },
        "leakage_controls": [
            "capture timestamp must be timezone-aware and strictly before kickoff",
            "post-kickoff captures and revisions are rejected",
            "fixture labels join by ordered home/away teams with a unique maximum one-day calendar offset for UTC/local date boundaries",
            "ambiguous or duplicate completed-fixture joins are rejected",
            "same-date fixtures are kept in one chronological partition",
            "only numeric parser features are candidates; scores are labels only",
            "no synthetic or forward-filled context values",
        ],
        "samples": samples,
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--games", type=Path,
                        default=ROOT / "historical_archive/FOOTBALL/normalized/completed_matches_with_2026_27.csv.gz")
    parser.add_argument("--report", type=Path,
                        default=ROOT / "reports/research/FOOTBALL_CONTEXT_SHADOW_DATASET.json")
    args = parser.parse_args()
    report = build_context_dataset(args.root, args.games)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {key: value for key, value in report.items() if key != "samples"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if report["status"] != "READY_FOR_TEMPORAL_SHADOW_FIT":
        print("SHADOW_FIT_BLOCKED: insufficient real pregame context; audit completed without fitting.")


if __name__ == "__main__":
    main()
