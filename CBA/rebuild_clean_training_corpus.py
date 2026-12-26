"""Rebuild a reproducible CBA training corpus from the frozen base and unique verified results."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path

from CBA.team_aliases import resolve_team

FIELDS = [
    "source", "source_url", "season_year", "date", "home_team", "away_team",
    "home_score", "away_score", "home_odds_close", "away_odds_close",
]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_csv(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError(f"empty CBA base corpus: {path}")
    return rows


def _kickoff_date(record: dict) -> str:
    identity = record.get("identity", {})
    raw = identity.get("kickoff") or record.get("scheduled_start")
    if not raw:
        raise ValueError(f"{record.get('canonical_id')}: missing kickoff")
    normalized = raw.replace("Z", "+00:00")
    try:
        value = datetime.fromisoformat(normalized)
        if value.tzinfo is None:
            raise ValueError("timezone missing")
        return value.date().isoformat()
    except ValueError:
        # Legacy canonical archives encode local CBA time with an IANA zone suffix.
        if raw.endswith(("Asia/Shanghai", "Asia/Beijing")):
            date_part = raw[:10]
            datetime.strptime(date_part, "%Y-%m-%d")
            return date_part
        raise ValueError(f"{record.get('canonical_id')}: invalid or timezone-free kickoff: {raw}")


def _team_names(record: dict) -> tuple[str, str]:
    identity = record.get("identity", {})
    legacy = record.get("teams", {})
    home = (
        identity.get("model_home_team")
        or identity.get("home_team_model_alias")
        or identity.get("home_team")
        or legacy.get("home")
    )
    away = (
        identity.get("model_away_team")
        or identity.get("away_team_model_alias")
        or identity.get("away_team")
        or legacy.get("away")
    )
    if not home or not away:
        raise ValueError(f"{record.get('canonical_id')}: missing home/away team labels")
    return str(home), str(away)


def rebuild(
    base_path: str | Path,
    reviews_dir: str | Path,
    archive_root: str | Path,
    output_path: str | Path,
    manifest_path: str | Path,
) -> dict:
    base_path = Path(base_path)
    reviews_dir = Path(reviews_dir)
    archive_root = Path(archive_root)
    output_path = Path(output_path)
    manifest_path = Path(manifest_path)

    base_rows = _read_csv(base_path)
    base_rows.sort(key=lambda row: (row["date"], row["home_team"], row["away_team"]))
    cutoff = max(row["date"][:10] for row in base_rows)
    known_teams = {row["home_team"] for row in base_rows} | {row["away_team"] for row in base_rows}

    base_fixtures = {}
    for row in base_rows:
        key = (row["date"][:10], row["home_team"].casefold(), row["away_team"].casefold())
        if key in base_fixtures:
            raise ValueError(f"duplicate fixture in frozen base corpus: {key}")
        base_fixtures[key] = (float(row["home_score"]), float(row["away_score"]))

    verified: dict[str, dict] = {}
    duplicate_ledger_entries = []
    for ledger_path in sorted(reviews_dir.glob("verified_results_*.json")):
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        for item in ledger.get("records", []):
            canonical_id = item.get("canonical_id", "")
            if not canonical_id.startswith("CBA-"):
                continue
            if item.get("home_score") is None or item.get("away_score") is None:
                raise ValueError(f"{canonical_id}: verified ledger row missing final score")
            scores = (float(item["home_score"]), float(item["away_score"]))
            if canonical_id in verified:
                prior = verified[canonical_id]
                if (prior["home_score"], prior["away_score"]) != scores:
                    raise ValueError(f"{canonical_id}: conflicting final scores across verified ledgers")
                duplicate_ledger_entries.append({"canonical_id": canonical_id, "ledger": ledger_path.name})
                continue
            verified[canonical_id] = {
                "home_score": scores[0],
                "away_score": scores[1],
                "ledger": ledger_path.name,
                "review_date": ledger.get("review_date"),
                "source_url": item.get("source_url", ""),
                "training_role": item.get("training_role", ""),
            }

    included = []
    excluded = []
    seen_fixtures = set(base_fixtures)
    for canonical_id, result in sorted(verified.items()):
        record_path = archive_root / "records" / f"{canonical_id}.json"
        if not record_path.is_file():
            raise FileNotFoundError(f"{canonical_id}: verified ledger has no canonical archive record")
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if record.get("canonical_id") != canonical_id or record.get("sport") != "CBA":
            raise ValueError(f"{canonical_id}: archive identity mismatch")
        post = record.get("post_match", {})
        if post.get("status") != "VERIFIED":
            excluded.append({"canonical_id": canonical_id, "reason": "archive_post_match_not_verified"})
            continue
        actual = post.get("actual", {})
        if (float(actual.get("home_score", -1)), float(actual.get("away_score", -1))) != (
            result["home_score"], result["away_score"]
        ):
            raise ValueError(f"{canonical_id}: verified ledger scores conflict with archive post_match")
        training_policy = str(post.get("training_policy", "")).lower()
        review_policy = str(post.get("review", {}).get("training_policy", "")).lower()
        role = str(result.get("training_role", "")).lower()
        if "diagnostic only" in training_policy or "diagnostic only" in review_policy:
            excluded.append({"canonical_id": canonical_id, "reason": "diagnostic_only_no_fit"})
            continue
        kickoff = _kickoff_date(record)
        if kickoff <= cutoff:
            excluded.append({"canonical_id": canonical_id, "reason": f"not_after_frozen_cutoff_{cutoff}"})
            continue
        raw_home, raw_away = _team_names(record)
        home = raw_home if raw_home in known_teams else resolve_team(_Resolver(known_teams), raw_home)
        away = raw_away if raw_away in known_teams else resolve_team(_Resolver(known_teams), raw_away)
        if home == away:
            raise ValueError(f"{canonical_id}: resolved home and away teams are identical")
        key = (kickoff, home.casefold(), away.casefold())
        if key in seen_fixtures:
            raise ValueError(f"{canonical_id}: duplicate fixture overlaps another training row: {key}")
        seen_fixtures.add(key)
        included.append({
            "source": "verified CBA post-cutoff archive replay",
            "source_url": result.get("source_url", ""),
            "season_year": int(kickoff[:4]),
            "date": kickoff,
            "home_team": home,
            "away_team": away,
            "home_score": result["home_score"],
            "away_score": result["away_score"],
            "home_odds_close": "",
            "away_odds_close": "",
            "canonical_id": canonical_id,
            "training_role": role or "verified_result",
            "source_ledger": result["ledger"],
        })

    combined = [dict(row) for row in base_rows]
    combined.extend({key: row[key] for key in FIELDS} for row in included)
    combined.sort(key=lambda row: (row["date"], row["home_team"], row["away_team"]))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output_path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(combined)

    manifest = {
        "status": "CLEAN_REBUILD_READY_FOR_CHRONOLOGICAL_VALIDATION",
        "base_source": str(base_path),
        "base_games": len(base_rows),
        "frozen_cutoff": cutoff,
        "unique_verified_cba_result_ids": len(verified),
        "duplicate_ledger_entries_deduplicated": duplicate_ledger_entries,
        "verified_post_cutoff_games_added": len(included),
        "final_training_games": len(combined),
        "included_canonical_ids": [row["canonical_id"] for row in included],
        "included_training_roles": {
            role: sum(row["training_role"] == role for row in included)
            for role in sorted({row["training_role"] for row in included})
        },
        "excluded": excluded,
        "output": {
            "path": str(output_path),
            "sha256": _sha256(output_path),
            "bytes": output_path.stat().st_size,
        },
        "policy": (
            "Rebuild only from the frozen 2015-2025 base plus one row per unique verified "
            "post-cutoff result. Duplicate ledger appearances are deduplicated by canonical ID; "
            "archive score conflicts, duplicate fixtures, missing archives, and unknown teams fail closed. "
            "Score-only legacy verified results may train score state; diagnostic-only and pending samples do not."
        ),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


class _Resolver:
    """Minimal team-state view accepted by the shared CBA alias resolver."""
    def __init__(self, teams: set[str]):
        self.teams = {team: None for team in teams}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="historical_archive/CBA/normalized/completed_games.csv.gz")
    parser.add_argument("--reviews-dir", default="historical_archive/reviews")
    parser.add_argument("--archive-root", default="historical_archive/predictions/CBA")
    parser.add_argument("--output", default="historical_archive/CBA/normalized/clean_completed_games.csv.gz")
    parser.add_argument("--manifest", default="reports/backtest/CBA_CLEAN_REBUILD_MANIFEST.json")
    args = parser.parse_args()
    result = rebuild(args.base, args.reviews_dir, args.archive_root, args.output, args.manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
