"""Apply newly settled, strictly post-cutoff review games to candidate model state (validated pipeline v2).

Historical walk-forward scores are computed BEFORE this update. This script then
updates each independent sport model with the new completed games for future
forecasts, with hard date-cutoff and team-identity checks.
"""
from __future__ import annotations
import argparse, csv, gzip, json, pickle
from collections import defaultdict
from datetime import datetime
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
    normalized = raw.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            raise ValueError("timezone missing")
        return dt.date().isoformat()
    except ValueError:
        # Legacy CBA archive stores an IANA zone label after the local timestamp.
        if "Asia/Shanghai" in raw or "Asia/Beijing" in raw:
            return raw[:10]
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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results", default="historical_archive/reviews/verified_results_2026-12-20.json")
    p.add_argument("--archive-root", default="historical_archive/predictions")
    p.add_argument("--data-root", default="historical_archive")
    p.add_argument("--artifact-root", default="artifacts")
    p.add_argument("--report", default="reports/review_training_update_2026-12-20.json")
    a = p.parse_args()
    result_ledger = json.loads(Path(a.results).read_text(encoding="utf-8"))
    archive_root, data_root, artifact_root = Path(a.archive_root), Path(a.data_root), Path(a.artifact_root)
    by_sport = defaultdict(list)
    for item in result_ledger["records"]:
        by_sport[item["canonical_id"].split("-", 1)[0]].append(item)

    # Idempotency: IDs already listed in a persisted training-update report
    # must never be fitted twice when a workflow is retried.
    previously_applied = set()
    for prior_path in Path("reports").glob("review_training_update_*.json"):
        try:
            prior = json.loads(prior_path.read_text(encoding="utf-8"))
            for detail in prior.get("sports", {}).values():
                # A no-op rerun records prior IDs under already_applied_ids.
                # Read both fields so rewriting a report cannot erase the
                # idempotency ledger and cause the same games to be fitted again.
                previously_applied.update(detail.get("canonical_ids", []))
                previously_applied.update(detail.get("already_applied_ids", []))
        except (OSError, json.JSONDecodeError):
            raise ValueError(f"cannot read prior training ledger: {prior_path}")

    report = {"status": "INCREMENTAL_UPDATE", "review_date": result_ledger["review_date"], "sports": {}}
    for sport in ("NBA", "CBA", "FOOTBALL"):
        if sport == "NBA":
            data_path = data_root / "NBA/normalized/completed_games.csv.gz"
            artifact_path = artifact_root / "NBA/model.pkl"
            model = pickle.loads(artifact_path.read_bytes())
        elif sport == "CBA":
            data_path = data_root / "CBA/normalized/completed_games.csv.gz"
            artifact_path = artifact_root / "CBA/model.json"
            model = CBAPregameModel.from_dict(json.loads(artifact_path.read_text(encoding="utf-8")))
        else:
            data_path = data_root / "FOOTBALL/normalized/completed_matches.csv.gz"
            artifact_path = artifact_root / "FOOTBALL/model.pkl"
            model = pickle.loads(artifact_path.read_bytes())

        historical = read_rows(data_path)
        last_date = max(str(row["date"])[:10] for row in historical)
        updates, ids, skipped_ids = [], [], []
        for item in by_sport[sport]:
            if item["canonical_id"] in previously_applied:
                skipped_ids.append(item["canonical_id"])
                continue
            record = load_record(archive_root, item["canonical_id"])
            date = kickoff_date(record)
            if date <= last_date:
                raise ValueError(f"{item['canonical_id']}: review date {date} is not later than training cutoff {last_date}")
            home, away = resolve_pair(model, record, sport)
            if home == away:
                raise ValueError(f"{item['canonical_id']}: resolved home and away teams are identical")
            updates.append({"date": date, "home_team": home, "away_team": away,
                            "home_score": float(item["home_score"]), "away_score": float(item["away_score"])})
            ids.append(item["canonical_id"])
        if len(ids) != len(set(ids)):
            raise ValueError(f"{sport}: duplicate canonical review IDs")
        if not updates:
            report["sports"][sport] = {
                "added_games": 0, "already_applied_ids": skipped_ids,
                "historical_cutoff": last_date,
                "trained_games_before": int(model.trained_games),
                "trained_games_after": int(model.trained_games)
            }
            continue
        before = int(model.trained_games)
        # fit() applies only settled results after the validated historical cutoff.
        model.fit(sorted(updates, key=lambda row: (row["date"], row["home_team"], row["away_team"])))
        if sport == "CBA":
            artifact_path.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            artifact_path.write_bytes(pickle.dumps(model, protocol=pickle.HIGHEST_PROTOCOL))
        report["sports"][sport] = {
            "historical_cutoff": last_date, "added_games": len(updates),
            "canonical_ids": ids, "already_applied_ids": skipped_ids,
            "trained_games_before": before,
            "trained_games_after": int(model.trained_games),
            "latest_review_date": max(row["date"] for row in updates),
            "artifact": str(artifact_path)
        }

    target = Path(a.report)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
