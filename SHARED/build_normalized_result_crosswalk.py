"""Read-only crosswalk from legacy fixtures to normalized historical score files.

No API calls, no training writes, and no production eligibility changes.
"""
from __future__ import annotations

import csv
import gzip
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_REPORT = ROOT / "reports/legacy-join/sqlite_fixture_diagnostics.json"
OUTPUT = ROOT / "reports/legacy-join/normalized_result_crosswalk.json"

TEAM_FIELDS = ("home_team", "hometeam", "home_name", "team_home", "home")
AWAY_FIELDS = ("away_team", "awayteam", "away_name", "team_away", "away")
HOME_SCORE_FIELDS = ("home_score", "homescore", "fthg", "home_points", "pts_home", "score_home")
AWAY_SCORE_FIELDS = ("away_score", "awayscore", "ftag", "away_points", "pts_away", "score_away")
DATE_FIELDS = ("game_date", "match_date", "date", "event_time", "kickoff", "datetime", "timestamp")


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", text)


def date_value(value: object) -> date | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    for candidate in (raw[:10], raw.replace("/", "-")[:10]):
        try:
            return date.fromisoformat(candidate)
        except ValueError:
            pass
    for fmt in ("%d/%m/%Y", "%m/%d/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(raw[:10], fmt).date()
        except ValueError:
            continue
    return None


def find_field(headers: list[str], aliases: tuple[str, ...]) -> str | None:
    lookup = {norm(name): name for name in headers}
    for alias in aliases:
        if norm(alias) in lookup:
            return lookup[norm(alias)]
    return None


def read_rows(path: Path):
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = list(reader.fieldnames or [])
        for row in reader:
            yield headers, row


def scan_file(path: Path, fixtures: list[dict]) -> dict | None:
    try:
        iterator = read_rows(path)
        first = next(iterator, None)
        if first is None:
            return None
        headers, row = first
        home_f = find_field(headers, TEAM_FIELDS)
        away_f = find_field(headers, AWAY_FIELDS)
        home_id_f = find_field(headers, ("home_team_id", "hometeam_id", "home_id"))
        away_id_f = find_field(headers, ("away_team_id", "awayteam_id", "away_id"))
        hs_f = find_field(headers, HOME_SCORE_FIELDS)
        as_f = find_field(headers, AWAY_SCORE_FIELDS)
        date_f = find_field(headers, DATE_FIELDS)
        if not all((hs_f, as_f, date_f)) or not ((home_f and away_f) or (home_id_f and away_id_f)):
            return {"path": str(path.relative_to(ROOT)), "headers": headers,
                    "recognized": False}
        matches = []
        date_candidates = []
        min_date = None
        max_date = None
        row_count = 0

        def consider(item):
            nonlocal row_count, min_date, max_date
            row_count += 1
            row_date = date_value(item.get(date_f)) if date_f else None
            if row_date:
                min_date = row_date if min_date is None else min(min_date, row_date)
                max_date = row_date if max_date is None else max(max_date, row_date)
            h = norm(item.get(home_f)) if home_f else ""
            a = norm(item.get(away_f)) if away_f else ""
            for fixture in fixtures:
                fixture_date = date_value(fixture.get("event_time"))
                delta = abs((row_date - fixture_date).days) if row_date and fixture_date else None
                if delta is not None and delta <= 1 and len(date_candidates) < 80:
                    date_candidates.append({
                        "sport": fixture["sport"], "event_id": fixture.get("event_id"),
                        "source_date": item.get(date_f), "date_delta_days": delta,
                        "source_home_team": item.get(home_f) if home_f else None,
                        "source_away_team": item.get(away_f) if away_f else None,
                        "source_home_team_id": item.get(home_id_f) if home_id_f else None,
                        "source_away_team_id": item.get(away_id_f) if away_id_f else None,
                        "home_score": item.get(hs_f), "away_score": item.get(as_f),
                    })
                if not (home_f and away_f and h and a):
                    continue
                fh, fa = norm(fixture["home_team"]), norm(fixture["away_team"])
                # Exact normalized names only; aliases are not inferred.
                if h == fh and a == fa and delta is not None and delta <= 1:
                    matches.append({
                        "sport": fixture["sport"], "event_id": fixture.get("event_id"),
                        "home_team": fixture["home_team"], "away_team": fixture["away_team"],
                        "fixture_event_time": fixture.get("event_time"),
                        "source_date": item.get(date_f), "date_delta_days": delta,
                        "source_home_team": item.get(home_f), "source_away_team": item.get(away_f),
                        "home_score": item.get(hs_f), "away_score": item.get(as_f),
                    })

        consider(row)
        for headers2, row2 in iterator:
            consider(row2)
        return {"path": str(path.relative_to(ROOT)), "headers": headers,
                "recognized": True, "row_count": row_count,
                "date_min": min_date.isoformat() if min_date else None,
                "date_max": max_date.isoformat() if max_date else None,
                "matches": matches, "date_candidates": date_candidates}
    except (OSError, EOFError, csv.Error, UnicodeError):
        return None


def build_report() -> dict:
    if not SOURCE_REPORT.is_file():
        raise FileNotFoundError(SOURCE_REPORT)
    source = json.loads(SOURCE_REPORT.read_text(encoding="utf-8"))
    fixtures = []
    for db in source.get("databases", []):
        for fixture in db.get("fixtures", []):
            fixtures.append({"sport": db.get("sport"), **fixture})
    files = sorted(p for p in (ROOT / "historical_archive").rglob("*")
                   if p.is_file() and (p.name.endswith(".csv") or p.name.endswith(".csv.gz"))
                   and "LEGACY_MIGRATION" not in p.parts and p.stat().st_size <= 150_000_000)
    scanned = []
    for path in files:
        result = scan_file(path, fixtures)
        if result:
            scanned.append(result)
    matches = [m for item in scanned for m in item.get("matches", [])]
    by_fixture = {}
    for fixture in fixtures:
        key = (fixture["sport"], str(fixture.get("event_id")))
        candidates = [m for m in matches if (m["sport"], str(m["event_id"])) == key]
        by_fixture[f"{key[0]}:{key[1]}"] = {
            "home_team": fixture["home_team"], "away_team": fixture["away_team"],
            "event_time": fixture.get("event_time"), "candidate_count": len(candidates),
            "candidates": candidates,
            "status": "UNIQUE_CANDIDATE_REQUIRES_SCORE_AND_DATE_VALIDATION" if len(candidates) == 1
                      else "AMBIGUOUS" if len(candidates) > 1 else "NO_MATCH",
        }
    return {
        "schema_version": "normalized_result_crosswalk_v1",
        "status": "READ_ONLY_DIAGNOSTIC_ONLY",
        "source": "repository normalized CSV/CSV.GZ files; no API access",
        "files_scanned": len(scanned),
        "recognized_score_files": sum(bool(x.get("recognized")) for x in scanned),
        "fixtures_scanned": len(fixtures),
        "candidate_match_rows": len(matches),
        "date_window_candidate_rows": sum(len(x.get("date_candidates", [])) for x in scanned),
        "production_calibration_eligible": False,
        "guardrails": {
            "training_data_modified": False, "production_parameters_modified": False,
            "team_aliases_inferred": False, "ambiguous_matches_auto_selected": False,
            "market_line_settlement_performed": False,
        },
        "files": scanned,
        "by_fixture": by_fixture,
    }


def main() -> None:
    report = build_report()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"], "files_scanned": report["files_scanned"],
        "recognized_score_files": report["recognized_score_files"],
        "fixtures_scanned": report["fixtures_scanned"],
        "candidate_match_rows": report["candidate_match_rows"],
        "fixture_statuses": {k: v["status"] for k, v in report["by_fixture"].items()},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
