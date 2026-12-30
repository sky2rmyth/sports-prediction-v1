"""Ingest verified 2026-27 CBA regular-season results from Sina monthly schedule pages.

Only completed regular-season rows with a round marker are accepted. The live
summary table is deliberately ignored because it can lag or disagree with the
monthly schedule table. The frozen 2015-2025 source corpus is never overwritten.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
import time
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

from CBA.team_aliases import resolve_team

BASE_URL = "https://cba.sports.sina.com.cn/cba/schedule?qmonth={month}"
UA = "Mozilla/5.0 (compatible; sports-prediction-v1/2.0; verified-CBA-season-ingest)"
FIELDS = ["source", "source_url", "season_year", "date", "home_team", "away_team",
          "home_score", "away_score", "home_odds_close", "away_odds_close"]


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("td", "th") and self.cell is not None:
            value = re.sub(r"\s+", " ", "".join(self.cell)).strip()
            self.row.append(value)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None
            self.cell = None


def fetch_month(month: int) -> tuple[str, str]:
    url = BASE_URL.format(month=month)
    req = Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    with urlopen(req, timeout=35) as response:
        if response.status != 200:
            raise RuntimeError(f"Sina CBA month {month}: HTTP {response.status}")
        raw = response.read()
        charset = response.headers.get_content_charset()
    if not charset:
        meta = re.search(br"charset\\s*=\\s*['\\\"]?([a-zA-Z0-9_-]+)", raw[:4096], re.I)
        charset = meta.group(1).decode("ascii") if meta else None
    encodings = [charset, "utf-8-sig", "gb18030"]
    body = None
    for encoding in dict.fromkeys(x for x in encodings if x):
        try:
            body = raw.decode(encoding)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if body is None:
        raise RuntimeError(f"Sina CBA month {month}: unable to decode HTML, bytes={len(raw)}")
    if "2026-" not in body:
        sample = re.sub(r"<[^>]+>", " ", body[:1200])
        sample = re.sub(r"\\s+", " ", sample).strip()
        raise RuntimeError(
            f"Sina CBA month {month}: no 2026 season marker; "
            f"response sample={sample[:500]!r}"
        )
    if "第" not in body or "轮" not in body:
        raise RuntimeError(f"Sina CBA month {month}: round marker missing; response bytes={len(body)}")
    return url, body


def parse_month(month: int, body: str, known_teams: set[str]) -> list[dict]:
    parser = TableParser()
    parser.feed(body)
    rows = []
    for cells in parser.rows:
        if not any(re.fullmatch(r"第\s*\d+\s*轮", c) for c in cells):
            continue
        date_cell = next((c for c in cells if re.search(r"2026-\d{2}-\d{2}", c)), None)
        if not date_cell:
            continue
        date_match = re.search(r"(2026-\d{2}-\d{2})", date_cell)
        if not date_match:
            continue
        game_date = date_match.group(1)
        if int(game_date[5:7]) != month:
            continue
        score_index = next((i for i, c in enumerate(cells)
                            if re.fullmatch(r"\s*\d{1,3}\s*[:：]\s*\d{1,3}\s*", c)), None)
        if score_index is None or score_index == 0 or score_index + 1 >= len(cells):
            continue
        score_match = re.fullmatch(r"\s*(\d{1,3})\s*[:：]\s*(\d{1,3})\s*", cells[score_index])
        if not score_match:
            continue
        raw_home, raw_away = cells[score_index - 1], cells[score_index + 1]
        if not raw_home or not raw_away or raw_home == raw_away:
            raise ValueError(f"invalid team labels in monthly row: {cells}")
        # Resolve short display labels strictly against the 2015-2025 CBA corpus.
        home = raw_home if raw_home in known_teams else resolve_team(_Resolver(known_teams), raw_home)
        away = raw_away if raw_away in known_teams else resolve_team(_Resolver(known_teams), raw_away)
        if home == away:
            raise ValueError(f"team alias collision in monthly row: {cells}")
        hs, aws = int(score_match.group(1)), int(score_match.group(2))
        if hs < 40 or hs > 200 or aws < 40 or aws > 200 or hs == aws:
            raise ValueError(f"implausible/non-final CBA score: {cells}")
        rows.append({
            "source": "Sina Sports CBA monthly regular-season schedule",
            "source_url": BASE_URL.format(month=month),
            "season_year": 2026,
            "date": game_date,
            "home_team": home,
            "away_team": away,
            "home_score": hs,
            "away_score": aws,
            "home_odds_close": "",
            "away_odds_close": "",
        })
    return rows


class _Resolver:
    def __init__(self, teams: set[str]):
        self.teams = {name: None for name in teams}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_csv(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_gzip(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="historical_archive/CBA/normalized/completed_games.csv.gz")
    p.add_argument("--season-output", default="historical_archive/CBA/normalized/season_2026_27_completed_games.csv.gz")
    p.add_argument("--combined-output", default="historical_archive/CBA/normalized/completed_games_with_2026_27.csv.gz")
    p.add_argument("--manifest", default="reports/backtest/CBA_2026_27_INGEST_MANIFEST.json")
    p.add_argument("--min-season-games", type=int, default=150)
    p.add_argument("--max-date", default=date.today().isoformat())
    args = p.parse_args()

    base_path = Path(args.base)
    base = load_csv(base_path)
    known_teams = {r["home_team"] for r in base} | {r["away_team"] for r in base}
    all_rows = []
    source_pages = []
    for month in (10, 11, 12):
        url, body = fetch_month(month)
        month_rows = parse_month(month, body, known_teams)
        source_pages.append({"month": month, "url": url, "parsed_completed_games": len(month_rows)})
        all_rows.extend(month_rows)
        time.sleep(0.4)

    cutoff = args.max_date
    all_rows = [r for r in all_rows if "2026-10-01" <= r["date"] <= cutoff]
    by_fixture = {}
    for row in all_rows:
        key = (row["date"], row["home_team"], row["away_team"])
        prior = by_fixture.get(key)
        score = (int(row["home_score"]), int(row["away_score"]))
        if prior and (int(prior["home_score"]), int(prior["away_score"])) != score:
            raise ValueError(f"conflicting monthly source scores for {key}: {prior} vs {row}")
        by_fixture[key] = row
    season = sorted(by_fixture.values(), key=lambda r: (r["date"], r["home_team"], r["away_team"]))
    if len(season) < args.min_season_games:
        raise ValueError(f"only {len(season)} CBA 2026-27 games parsed; minimum is {args.min_season_games}")
    if max(r["date"] for r in season) < "2026-12-29":
        raise ValueError("CBA current-season source does not reach the verified 2026-12-29 results")
    teams = {r["home_team"] for r in season} | {r["away_team"] for r in season}
    if len(teams) != 20:
        raise ValueError(f"expected 20 CBA teams in current season, found {len(teams)}: {sorted(teams)}")

    # Cross-check the two reviewed 29-Dec fixtures before combining sources.
    checks = {
        ("2026-12-29", "Shenzhen Leopards", "Ningbo Rockets"): (93, 84),
        ("2026-12-29", "Jiangsu Dragons", "Xinjiang Flying Tigers"): (98, 74),
    }
    index = {(r["date"], r["home_team"], r["away_team"]): r for r in season}
    for key, expected in checks.items():
        row = index.get(key)
        if row is None or (int(row["home_score"]), int(row["away_score"])) != expected:
            raise ValueError(f"review/archive cross-check failed for {key}: expected {expected}, got {row}")

    base_keys = {(r["date"][:10], r["home_team"], r["away_team"]) for r in base}
    overlap = base_keys & set(index)
    if overlap:
        raise ValueError(f"current-season CBA source overlaps frozen base corpus: {sorted(overlap)[:5]}")
    combined = sorted(base + season, key=lambda r: (r["date"], r["home_team"], r["away_team"]))
    season_path, combined_path = Path(args.season_output), Path(args.combined_output)
    write_gzip(season_path, season)
    write_gzip(combined_path, combined)
    manifest = {
        "status": "VERIFIED_CURRENT_SEASON_INGEST",
        "season": "2026-27",
        "cutoff_date": cutoff,
        "base_games": len(base),
        "current_season_games": len(season),
        "combined_games": len(combined),
        "date_range": [min(r["date"] for r in season), max(r["date"] for r in season)],
        "team_count": len(teams),
        "source_pages": source_pages,
        "reviewed_fixture_crosschecks": [
            {"fixture": list(key), "expected_score": list(value), "matched": True}
            for key, value in checks.items()
        ],
        "season_file": {"path": str(season_path), "sha256": sha256(season_path)},
        "combined_file": {"path": str(combined_path), "sha256": sha256(combined_path)},
        "policy": "Monthly regular-season rows only; live summary table ignored; no club cup fixtures; duplicate/conflicting scores fail closed; frozen base never overwritten."
    }
    manifest_path = Path(args.manifest)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
