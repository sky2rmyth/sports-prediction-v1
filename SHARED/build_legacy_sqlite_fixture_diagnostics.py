"""Build fixture-level, read-only diagnostics from legacy SQLite archives."""
from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
DATABASES = {
    "NBA": ROOT / "historical_archive/LEGACY_MIGRATION/payloads/nba-quant-system-v10/data/prediction-archive.sqlite3",
    "FOOTBALL": ROOT / "historical_archive/LEGACY_MIGRATION/payloads/football-quant-system-v10/data/prediction-archive.sqlite3",
}
OUTPUT = ROOT / "reports/legacy-join/sqlite_fixture_diagnostics.json"
SOURCE_RESULTS = ROOT / "reports/legacy-join/source_verified_results.json"


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _select_columns(conn: sqlite3.Connection, table: str, columns: list[str]) -> str:
    available = {row["name"] for row in conn.execute(f'PRAGMA table_info("{table}")')}
    return ", ".join(
        f'"{name}"' if name in available else f'NULL AS "{name}"'
        for name in columns
    )


def _safe_json(value):
    try:
        parsed = json.loads(value) if value else {}
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        return {}


def inspect_database(sport: str, path: Path) -> dict:
    if not path.is_file():
        return {"sport": sport, "exists": False, "path": _display_path(path)}
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        snapshots = {}
        if _table_exists(conn, "page_snapshots"):
            cols = ["snapshot_id", "event_id", "event_time", "captured_at",
                    "home_team", "away_team", "competition", "source_url"]
            query = f"SELECT {_select_columns(conn, 'page_snapshots', cols)} FROM page_snapshots ORDER BY event_time, event_id"
            for row in conn.execute(query):
                snapshots[row["snapshot_id"]] = dict(row)

        predictions = defaultdict(list)
        if _table_exists(conn, "predictions"):
            cols = ["prediction_id", "snapshot_id", "market", "selection", "line",
                    "odds", "model_probability", "market_probability", "edge",
                    "expected_value", "decision", "decision_reason", "simulation_runs",
                    "random_seed", "predicted_at", "model_version", "code_commit",
                    "prediction_json"]
            query = f"SELECT {_select_columns(conn, 'predictions', cols)} FROM predictions ORDER BY predicted_at, prediction_id"
            for row in conn.execute(query):
                item = dict(row)
                payload = _safe_json(item.pop("prediction_json"))
                evaluation = payload.get("evaluation") if isinstance(payload.get("evaluation"), dict) else {}
                for key in ("decision", "decision_reason", "simulation_runs",
                            "random_seed", "model_version", "code_commit"):
                    fallback = evaluation.get("decision") if key == "decision" else payload.get(key)
                    item[key] = item[key] if item[key] is not None else fallback
                item["diagnostic_candidate"] = payload.get("diagnostic_candidate")
                item["direction_verified"] = payload.get("direction_verified")
                item["recommendation_status"] = payload.get("recommendation_status")
                predictions[item["snapshot_id"]].append(item)

        observations = defaultdict(list)
        if _table_exists(conn, "market_observations"):
            cols = ["snapshot_id", "source_company", "market", "timing",
                    "normalized_line", "raw_line", "home_odds", "away_odds",
                    "over_odds", "under_odds", "direction_verified", "source_label"]
            query = f"SELECT {_select_columns(conn, 'market_observations', cols)} FROM market_observations ORDER BY snapshot_id, market, timing, source_company"
            for row in conn.execute(query):
                observations[row["snapshot_id"]].append(dict(row))

        settlement_count = conn.execute(
            "SELECT COUNT(*) FROM settlements"
        ).fetchone()[0] if _table_exists(conn, "settlements") else None
        result_table = "historical_results" if _table_exists(conn, "historical_results") else (
            "historical_matches" if _table_exists(conn, "historical_matches") else None
        )
        result_count = conn.execute(
            f'SELECT COUNT(*) FROM "{result_table}"'
        ).fetchone()[0] if result_table else None

        verified_results = {}
        if SOURCE_RESULTS.is_file():
            source_payload = _safe_json(SOURCE_RESULTS.read_text(encoding="utf-8"))
            for result in source_payload.get("results", []):
                verified_results[(str(result.get("sport")), str(result.get("event_id")))] = result

        fixtures = []
        for snapshot_id, snapshot in snapshots.items():
            pred_rows = predictions.get(snapshot_id, [])
            obs_rows = observations.get(snapshot_id, [])
            by_market = {}
            markets = sorted({r["market"] for r in pred_rows if r["market"]} |
                             {r["market"] for r in obs_rows if r["market"]})
            for market in markets:
                p_rows = [r for r in pred_rows if r["market"] == market]
                o_rows = [r for r in obs_rows if r["market"] == market]
                probs = [float(r["model_probability"]) for r in p_rows
                         if isinstance(r["model_probability"], (int, float))]
                decisions = Counter(str(r["decision"]) for r in p_rows if r["decision"] is not None)
                selections = Counter(str(r["selection"]) for r in p_rows if r["selection"] is not None)
                by_market[market] = {
                    "prediction_rows": len(p_rows),
                    "decisions": dict(sorted(decisions.items())),
                    "selections": dict(sorted(selections.items())),
                    "model_probability_rows": len(probs),
                    "mean_model_probability": round(mean(probs), 6) if probs else None,
                    "opening_observations": sum(r["timing"] == "opening" for r in o_rows),
                    "live_observations": sum(r["timing"] == "live" for r in o_rows),
                    "direction_verified_observations": sum(bool(r["direction_verified"]) for r in o_rows),
                    "opening_lines": sorted({r["normalized_line"] for r in o_rows if r["timing"] == "opening" and r["normalized_line"] is not None}),
                    "live_lines": sorted({r["normalized_line"] for r in o_rows if r["timing"] == "live" and r["normalized_line"] is not None}),
                    "market_observation_details": [{
                        key: r.get(key) for key in (
                            "source_company", "market", "timing", "normalized_line", "raw_line",
                            "home_odds", "away_odds", "over_odds", "under_odds",
                            "direction_verified", "source_label",
                        )
                    } for r in o_rows],
                    "diagnostic_candidate_rows": sum(bool(r["diagnostic_candidate"]) for r in p_rows),
                    "simulation_runs": sorted({r["simulation_runs"] for r in p_rows if r["simulation_runs"] is not None}),
                    "model_versions": sorted({r["model_version"] for r in p_rows if r["model_version"]}),
                    "code_commits": sorted({r["code_commit"] for r in p_rows if r["code_commit"]}),
                    "predicted_at_min": min((r["predicted_at"] for r in p_rows if r["predicted_at"]), default=None),
                    "predicted_at_max": max((r["predicted_at"] for r in p_rows if r["predicted_at"]), default=None),
                    "prediction_details": [{
                        key: r.get(key) for key in (
                            "prediction_id", "selection", "line", "odds", "model_probability",
                            "market_probability", "edge", "expected_value", "decision",
                            "decision_reason", "simulation_runs", "random_seed", "predicted_at",
                            "model_version", "code_commit", "direction_verified",
                            "recommendation_status",
                        )
                    } for r in p_rows],
                }
            verified_result = verified_results.get((sport, str(snapshot.get("event_id"))))
            if verified_result and (
                verified_result.get("home_team") != snapshot.get("home_team")
                or verified_result.get("away_team") != snapshot.get("away_team")
            ):
                verified_result = None
            fixtures.append({
                **snapshot,
                "source_verified_result": verified_result,
                "prediction_rows": len(pred_rows),
                "market_observation_rows": len(obs_rows),
                "markets": by_market,
                "training_eligibility": "EXCLUDED_NO_SETTLEMENT_AND_UNVERIFIED_MARKET_DIRECTION",
            })

        return {
            "sport": sport, "exists": True, "path": _display_path(path),
            "fixture_count": len(fixtures),
            "prediction_rows": sum(map(len, predictions.values())),
            "market_observation_rows": sum(map(len, observations.values())),
            "settlement_rows": settlement_count,
            "historical_result_rows": result_count,
            "fixtures": fixtures,
            "guardrails": {
                "read_only": True,
                "production_calibration_eligible": False,
                "reason": "Legacy prediction archives are diagnostic-only until event identity, market-side convention and frozen-line settlement are independently verified.",
            },
        }
    finally:
        conn.close()


def build_report(databases=None) -> dict:
    dbs = databases or DATABASES
    return {
        "schema_version": "legacy_sqlite_fixture_diagnostics_v1",
        "status": "READ_ONLY_DIAGNOSTIC_ONLY",
        "databases": [inspect_database(sport, path) for sport, path in dbs.items()],
    }


def main() -> None:
    report = build_report()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "databases": [{
            "sport": db["sport"], "fixture_count": db.get("fixture_count", 0),
            "prediction_rows": db.get("prediction_rows", 0),
            "market_observation_rows": db.get("market_observation_rows", 0),
            "settlement_rows": db.get("settlement_rows"),
            "historical_result_rows": db.get("historical_result_rows"),
        } for db in report["databases"]],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
