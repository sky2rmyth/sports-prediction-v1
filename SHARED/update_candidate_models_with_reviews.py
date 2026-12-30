"""Apply newly settled, strictly post-cutoff review games to candidate model state (validated pipeline v2).

Historical walk-forward scores are computed BEFORE this update. This script then
updates each independent sport model with the new completed games for future
forecasts, with hard date-cutoff and team-identity checks.
"""
from __future__ import annotations
import argparse, csv, gzip, json, math, pickle
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path

from NBA.model import NBAPregameModel
from NBA.team_aliases import resolve_team as resolve_nba
from CBA.model import CBAPregameModel
from CBA.team_aliases import resolve_team as resolve_cba
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.team_aliases import resolve_team as resolve_football


def read_rows(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"empty historical training dataset: {path}")
    return rows


def kickoff_date(record: dict) -> str:
    raw = record.get("identity", {}).get("kickoff") or record.get("scheduled_start")
    if not raw:
        raise ValueError(f"{record.get('canonical_id')}: missing kickoff timestamp")
    try:
        normalized = str(raw).replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(normalized)
        except ValueError:
            parts = str(raw).rsplit(" ", 1)
            if len(parts) != 2:
                raise
            dt = datetime.fromisoformat(parts[0]).replace(tzinfo=ZoneInfo(parts[1]))
        if dt.tzinfo is None:
            raise ValueError("timezone missing")
        return dt.date().isoformat()
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError(f"{record.get('canonical_id')}: invalid or timezone-free kickoff: {raw}")


def load_record(root: Path, canonical_id: str) -> dict:
    sport = canonical_id.split("-", 1)[0]
    path = root / sport / "records" / f"{canonical_id}.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("canonical_id") != canonical_id or record.get("sport") != sport:
        raise ValueError(f"identity mismatch for {canonical_id}")
    return record


def resolve_pair(model, record: dict, sport: str) -> tuple[str, str]:
    ident = record.get("identity", {})
    if sport == "NBA":
        return resolve_nba(model, ident["home_team"]), resolve_nba(model, ident["away_team"])
    if sport == "CBA":
        legacy_teams = record.get("teams", {})
        home = ident.get("model_home_team") or ident.get("home_team") or legacy_teams.get("home")
        away = ident.get("model_away_team") or ident.get("away_team") or legacy_teams.get("away")
        if not home or not away:
            raise ValueError(f"{record.get('canonical_id')}: missing CBA team identity")
        return resolve_cba(model, home), resolve_cba(model, away)
    return resolve_football(model, ident["home_team"]), resolve_football(model, ident["away_team"])


def expected_training_state(sport: str, reports_dir: Path) -> tuple[int | None, str | None]:
    """Return the latest authoritative trained-game count for one sport.

    The highest trained-game count on the latest date is authoritative. If
    counts tie, a same-day explicit deployment record wins over an incremental
    review report; a later review with additional fitted games supersedes it.
    """
    candidates = []
    for path in reports_dir.glob("review_training_update_*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read review training report {path}") from exc
        detail = payload.get("sports", {}).get(sport, {})
        count = detail.get("trained_games_after")
        review_date = str(payload.get("review_date", ""))
        if count is not None and len(review_date) == 10:
            candidates.append((review_date, int(count), 0, str(path)))

    deployments = reports_dir / "deployments"
    if deployments.is_dir():
        for path in deployments.glob("*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"cannot read model deployment record {path}") from exc
            if str(payload.get("sport", "")).upper() != sport:
                continue
            if not str(payload.get("status", "")).startswith("DEPLOYED"):
                continue
            deployment_id = str(payload.get("deployment_id", ""))
            deployment_date = deployment_id[-10:]
            count = payload.get("training_games")
            if count is not None and len(deployment_date) == 10:
                candidates.append((deployment_date, int(count), 1, str(path)))

    if not candidates:
        return None, None
    _, count, _, source = max(candidates, key=lambda item: (item[0], item[1], item[2]))
    return count, source


def validate_artifact_training_count(sport: str, trained_games: int,
                                     reports_dir: Path) -> dict:
    """Fail closed if a later artifact persistence step rolled back review state."""
    expected, source = expected_training_state(sport, reports_dir)
    if expected is None:
        return {"status": "NO_PRIOR_TRAINING_LEDGER", "trained_games": int(trained_games)}
    if int(trained_games) != expected:
        raise ValueError(
            f"{sport}_MODEL_ARTIFACT_STALE: artifact has {int(trained_games)} trained games, "
            f"but latest authoritative review/deployment record {source} requires {expected}. "
            "Restore the matching artifact or explicitly rebuild from the frozen corpus "
            "and replay verified post-cutoff results before another incremental update."
        )
    return {"status": "MATCHED", "trained_games": int(trained_games),
            "authoritative_source": source}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results", default="historical_archive/reviews/verified_results_2026-12-20.json")
    p.add_argument("--archive-root", default="historical_archive/predictions")
    p.add_argument("--data-root", default="historical_archive")
    p.add_argument("--artifact-root", default="artifacts")
    p.add_argument("--report", default="reports/review_training_update_2026-12-20.json")
    p.add_argument("--dry-run", action="store_true", help="Validate all three sports without fitting or writing model artifacts")
    p.add_argument("--rebuild-from-history", action="store_true",
                   help="Reapply every verified post-cutoff result after backtests rebuild artifacts from the frozen historical corpus")
    a = p.parse_args()
    result_ledger = json.loads(Path(a.results).read_text(encoding="utf-8"))
    archive_root, data_root, artifact_root = Path(a.archive_root), Path(a.data_root), Path(a.artifact_root)
    ledger_ids = [item.get("canonical_id") for item in result_ledger.get("records", [])]
    if not ledger_ids or any(not cid for cid in ledger_ids) or len(ledger_ids) != len(set(ledger_ids)):
        raise ValueError("verified result ledger must contain unique, non-empty canonical IDs")
    by_sport = defaultdict(list)
    for item in result_ledger["records"]:
        sport = item["canonical_id"].split("-", 1)[0]
        if sport not in ("NBA", "CBA", "FOOTBALL"):
            raise ValueError(f"unknown sport in canonical ID: {item['canonical_id']}")
        if item.get("home_score") is None or item.get("away_score") is None:
            raise ValueError(f"{item['canonical_id']}: verified final scores are required")
        by_sport[sport].append(item)

    # Daily review runs are idempotent. A full historical rebuild is different:
    # the backtest has just recreated artifacts from the frozen cutoff corpus, so
    # every verified post-cutoff fixture must be replayed into those fresh artifacts.
    previously_applied = set()
    if not a.rebuild_from_history:
        for prior_path in Path("reports").glob("review_training_update_*.json"):
            try:
                prior = json.loads(prior_path.read_text(encoding="utf-8"))
                for detail in prior.get("sports", {}).values():
                    # canonical_ids were fitted by that run; already_applied_ids
                    # were already present in the frozen training corpus. Both
                    # sets must be excluded from later daily replays, otherwise
                    # a result already in the base corpus can be fitted twice.
                    previously_applied.update(detail.get("canonical_ids", []))
                    previously_applied.update(detail.get("already_applied_ids", []))
            except (OSError, json.JSONDecodeError):
                raise ValueError(f"cannot read prior training ledger: {prior_path}")

    # Phase 1: load and validate every sport before changing any model artifact.
    plans = {}
    report = {
        "status": "PREFLIGHT_PASSED" if a.dry_run else "INCREMENTAL_UPDATE",
        "review_date": result_ledger["review_date"],
        "dry_run": bool(a.dry_run),
        "sports": {},
    }
    for sport in ("NBA", "CBA", "FOOTBALL"):
        if sport == "NBA":
            data_path = data_root / "NBA/normalized/completed_games.csv.gz"
            artifact_path = artifact_root / "NBA/model.pkl"
            model = pickle.loads(artifact_path.read_bytes())
        elif sport == "CBA":
            current_season_path = data_root / "CBA/normalized/completed_games_with_2026_27.csv.gz"
            data_path = (
                current_season_path if current_season_path.is_file()
                else data_root / "CBA/normalized/completed_games.csv.gz"
            )
            artifact_path = artifact_root / "CBA/model.json"
            model = CBAPregameModel.from_dict(json.loads(artifact_path.read_text(encoding="utf-8")))
        else:
            current_season_path = data_root / "FOOTBALL/normalized/completed_matches_with_2026_27.csv.gz"
            data_path = (
                current_season_path if current_season_path.is_file()
                else data_root / "FOOTBALL/normalized/completed_matches.csv.gz"
            )
            artifact_path = artifact_root / "FOOTBALL/model.pkl"
            model = pickle.loads(artifact_path.read_bytes())

        artifact_state = ({"status": "REBUILD_FROM_HISTORY"}
                          if a.rebuild_from_history else
                          validate_artifact_training_count(
                              sport, int(model.trained_games), Path("reports")
                          ))
        historical = read_rows(data_path)
        last_date = max(str(row["date"])[:10] for row in historical)
        # Canonical fixture index prevents current-season source rows and verified
        # review-ledger rows from fitting the same completed game twice.
        historical_fixtures = {}
        for row in historical:
            key = (
                str(row["date"])[:10],
                str(row.get("home_team") or row.get("home_team_id")),
                str(row.get("away_team") or row.get("away_team_id")),
            )
            score = (float(row["home_score"]), float(row["away_score"]))
            historical_fixtures.setdefault(key, set()).add(score)
        updates, ids, skipped_ids = [], [], []
        for item in by_sport[sport]:
            cid = item["canonical_id"]
            if cid in previously_applied:
                skipped_ids.append(cid)
                continue
            record = load_record(archive_root, cid)
            if record.get("sport") != sport:
                raise ValueError(f"{cid}: sport does not match result ledger")
            date = kickoff_date(record)
            home, away = resolve_pair(model, record, sport)
            if home == away:
                raise ValueError(f"{cid}: resolved home and away teams are identical")
            home_score, away_score = float(item["home_score"]), float(item["away_score"])
            if not (math.isfinite(home_score) and math.isfinite(away_score)) or min(home_score, away_score) < 0:
                raise ValueError(f"{cid}: invalid verified final scores")
            fixture_key = (date, home, away)
            if date <= last_date:
                archived_scores = historical_fixtures.get(fixture_key)
                if archived_scores is None:
                    raise ValueError(
                        f"{cid}: review date {date} is not later than training cutoff {last_date} "
                        "and the fixture is absent from the verified training corpus"
                    )
                if (home_score, away_score) not in archived_scores:
                    raise ValueError(
                        f"{cid}: verified score conflicts with current training corpus: "
                        f"corpus_scores={sorted(archived_scores)}, ledger={(home_score, away_score)}"
                    )
                skipped_ids.append(cid)
                continue
            if fixture_key in historical_fixtures:
                archived_scores = historical_fixtures[fixture_key]
                if (home_score, away_score) not in archived_scores:
                    raise ValueError(
                        f"{cid}: duplicate fixture has conflicting score; "
                        f"corpus_scores={sorted(archived_scores)}, ledger={(home_score, away_score)}"
                    )
                skipped_ids.append(cid)
                continue
            updates.append({"date": date, "home_team": home, "away_team": away,
                            "home_score": home_score, "away_score": away_score})
            ids.append(cid)
        if len(ids) != len(set(ids)):
            raise ValueError(f"{sport}: duplicate canonical review IDs")
        if len({(x["date"], x["home_team"], x["away_team"]) for x in updates}) != len(updates):
            raise ValueError(f"{sport}: duplicate fixture rows in this review batch")
        plans[sport] = {
            "model": model, "artifact_path": artifact_path, "updates": updates,
            "ids": ids, "skipped_ids": skipped_ids, "historical_cutoff": last_date,
            "trained_games_before": int(model.trained_games),
        }
        report["sports"][sport] = {
            "historical_cutoff": last_date, "added_games": len(updates),
            "canonical_ids": ids, "already_applied_ids": skipped_ids,
            "trained_games_before": int(model.trained_games),
            "trained_games_after": int(model.trained_games) + len(updates),
            "latest_review_date": max((row["date"] for row in updates), default=None),
            "artifact": str(artifact_path),
            "artifact_training_state": artifact_state,
        }

    if a.dry_run:
        report["status"] = "PREFLIGHT_PASSED_NO_ARTIFACTS_CHANGED"
    else:
        # Phase 2: fit all candidate models in memory first. Only stage files
        # after every fit and serialization succeeds, preventing partial updates.
        staged = {}
        for sport in ("NBA", "CBA", "FOOTBALL"):
            plan = plans[sport]
            if not plan["updates"]:
                continue
            model = plan["model"]
            model.fit(sorted(plan["updates"], key=lambda row: (row["date"], row["home_team"], row["away_team"])))
            if sport == "CBA":
                payload = (json.dumps(model.to_dict(), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            else:
                payload = pickle.dumps(model, protocol=pickle.HIGHEST_PROTOCOL)
            staged[plan["artifact_path"]] = payload
            report["sports"][sport]["trained_games_after"] = int(model.trained_games)
        temporary_paths = []
        try:
            for artifact_path, payload in staged.items():
                artifact_path.parent.mkdir(parents=True, exist_ok=True)
                temp_path = artifact_path.with_name(artifact_path.name + ".review-update.tmp")
                temp_path.write_bytes(payload)
                temporary_paths.append((temp_path, artifact_path))
            for temp_path, artifact_path in temporary_paths:
                temp_path.replace(artifact_path)
        except Exception:
            for temp_path, _ in temporary_paths:
                temp_path.unlink(missing_ok=True)
            raise

    target = Path(a.report)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
