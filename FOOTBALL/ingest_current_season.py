"""Refresh 2026-27 football results from ESPN's public scoreboard API.

The existing OpenFootball CC0 archive is retained unchanged. This script only
adds finished league fixtures after the frozen archive cutoff, resolves teams
strictly against the existing training corpus, and cross-checks the reviewed
29-Dec fixtures before producing a temporary combined training file.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
import time
import unicodedata
from datetime import date, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard"
UA = "Mozilla/5.0 (compatible; sports-prediction-v1-current-season-refresh/1.0)"
LEAGUES = {
    "eng.1": "English Premier League",
    "eng.2": "English Championship",
    "ger.1": "German Bundesliga",
    "esp.1": "Spanish Primera Division",
    "ita.1": "Italian Serie A",
    "fra.1": "French Ligue 1",
    "ned.1": "Dutch Eredivisie",
    "por.1": "Portuguese Primeira Liga",
}
FIELDS = ["source", "source_path", "competition", "round", "date",
          "home_team", "away_team", "home_score", "away_score", "status"]
ALIASES = {
    "wolves": "Wolverhampton Wanderers FC",
    "hamburg": "Hamburger SV", "deportivo": "RC Deportivo La Coruña",
    "levante": "Levante UD", "sevilla": "Sevilla FC",
    "internazionale": "FC Internazionale Milano", "frosinone": "Frosinone Calcio",
    "heerenveen": "SC Heerenveen", "ajax amsterdam": "AFC Ajax",
    "psv eindhoven": "PSV", "nec nijmegen": "NEC",
    "sc cambuur": "SC Cambuur-Leeuwarden",
    "nacional": "CD Nacional", "c d nacional": "CD Nacional",
    "estrela": "CF Estrela da Amadora", "santa clara": "CD Santa Clara",
    "maritimo": "CS Marítimo", "guimaraes": "Vitória Guimarães",
    "lecce": "US Lecce", "sassuolo": "US Sassuolo Calcio",
    "cagliari": "Cagliari Calcio", "udinese": "Udinese Calcio",
    "torino": "Torino FC", "parma": "Parma Calcio 1913",
    "monza": "AC Monza", "como": "Como 1907", "venezia": "Venezia FC",
    "bayern": "FC Bayern München", "bayern munich": "FC Bayern München",
    "inter": "FC Internazionale Milano", "inter milan": "FC Internazionale Milano",
    "atletico madrid": "Club Atlético de Madrid",
    "athletic bilbao": "Athletic Club",
    "barcelona": "FC Barcelona", "real madrid": "Real Madrid CF",
    "celta vigo": "RC Celta de Vigo", "alaves": "Deportivo Alavés",
    "espanyol": "RCD Espanyol de Barcelona", "racing santander": "Real Racing Club de Santander",
    "rayo vallecano": "Rayo Vallecano de Madrid", "betis": "Real Betis Balompié",
    "real betis": "Real Betis Balompié", "brest": "Stade Brestois 29",
    "auxerre": "AJ Auxerre", "angers": "Angers SCO", "troyes": "ES Troyes AC",
    "paris sg": "Paris Saint-Germain FC", "psg": "Paris Saint-Germain FC",
    "vitoria sc": "Vitória Guimarães", "cambuur": "SC Cambuur-Leeuwarden",
    "excelsior": "SBV Excelsior", "den haag": "ADO Den Haag",
    "nijmegen": "NEC", "west brom": "West Bromwich Albion FC",
    "qpr": "Queens Park Rangers FC", "man city": "Manchester City FC",
    "man united": "Manchester United FC",
    "osasuna": "CA Osasuna", "real sociedad": "Real Sociedad de Fútbol",
    "marseille": "Olympique de Marseille", "lyon": "Olympique Lyonnais",
    "monaco": "AS Monaco FC", "rennes": "Stade Rennais FC 1901",
    "lille": "Lille OSC", "lens": "Racing Club de Lens", "nice": "OGC Nice",
    "strasbourg": "RC Strasbourg Alsace", "le havre": "Le Havre AC",
    "bologna": "Bologna FC 1909", "roma": "AS Roma", "lazio": "SS Lazio",
    "napoli": "SSC Napoli", "milan": "AC Milan", "fiorentina": "ACF Fiorentina",
    "atalanta": "Atalanta BC", "juventus": "Juventus FC",
    "leverkusen": "Bayer 04 Leverkusen", "koln": "1. FC Köln", "cologne": "1. FC Köln",
    "mainz": "1. FSV Mainz 05", "union berlin": "1. FC Union Berlin",
    "freiburg": "SC Freiburg", "augsburg": "FC Augsburg",
    "gladbach": "Borussia Mönchengladbach", "monchengladbach": "Borussia Mönchengladbach",
    "frankfurt": "Eintracht Frankfurt", "werder bremen": "SV Werder Bremen",
    "hoffenheim": "TSG 1899 Hoffenheim", "leipzig": "RB Leipzig",
    "ajax": "AFC Ajax", "az alkmaar": "AZ", "twente": "FC Twente '65",
    "feyenoord": "Feyenoord Rotterdam",
    "sporting cp": "Sporting Clube de Portugal", "sporting lisbon": "Sporting Clube de Portugal",
    "sporting braga": "Sporting Clube de Braga", "braga": "Sporting Clube de Braga",
    "benfica": "Sport Lisboa e Benfica", "porto": "FC Porto",
    "vitoria guimaraes": "Vitória Guimarães", "famalicao": "FC Famalicão",
    "gil vicente": "Gil Vicente FC", "estoril": "GD Estoril Praia",
    "rio ave": "Rio Ave FC", "alverca": "FC Alverca",
}


def norm_team(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.replace("&", " and "))
    value = "".join(ch for ch in value if not unicodedata.combining(ch)).casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    tokens = [t for t in value.split() if t not in {
        "fc", "afc", "cf", "sc", "ac", "as", "ss", "ssc", "cfc",
        "club", "football", "futbol", "futebol", "calcio", "us", "sco", "gd", "sv", "tsg", "rc", "rcd", "fsv", "aj", "es", "ado", "sbv", "ud", "de", "da", "do", "e",
    } and not t.isdigit()]
    return " ".join(tokens)


def resolve_team(label: str, known: set[str], norm_map: dict[str, str]) -> str:
    raw = label.strip()
    if raw in known:
        return raw
    alias = ALIASES.get(norm_team(raw))
    if alias and alias in known:
        return alias
    key = norm_team(raw)
    if key in norm_map:
        return norm_map[key]
    # Permit only a very close, unique spelling variant; never silently pick
    # a merely similar club from another league.
    scored = sorted(
        ((SequenceMatcher(None, key, candidate).ratio(), name)
         for candidate, name in norm_map.items()),
        reverse=True,
    )
    if scored and scored[0][0] >= 0.96 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.03):
        return scored[0][1]
    raise ValueError(f"Unresolved ESPN team '{label}'. Add an explicit alias; refusing fuzzy team substitution.")


def fetch_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    last_error = None
    for attempt in range(3):
        try:
            with urlopen(req, timeout=25) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
                raise ValueError(f"ESPN schema mismatch at {url}")
            return payload
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = exc
            time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"ESPN request failed: {url}: {last_error}")


def event_rows(payload: dict, league: str, known: set[str], norm_map: dict[str, str]) -> list[dict]:
    out = []
    for event in payload.get("events", []):
        competitions = event.get("competitions") or []
        if not competitions:
            continue
        comp = competitions[0]
        status = comp.get("status") or event.get("status") or {}
        status_type = status.get("type") or {}
        if status_type.get("completed") is not True:
            continue
        competitors = comp.get("competitors") or []
        home = next((x for x in competitors if x.get("homeAway") == "home"), None)
        away = next((x for x in competitors if x.get("homeAway") == "away"), None)
        if not home or not away:
            continue
        try:
            hs, aws = int(home.get("score")), int(away.get("score"))
        except (TypeError, ValueError):
            continue
        raw_date = str(event.get("date") or comp.get("date") or "")
        if len(raw_date) < 10:
            continue
        game_date = raw_date[:10]
        raw_home = (home.get("team") or {}).get("displayName") or (home.get("team") or {}).get("name")
        raw_away = (away.get("team") or {}).get("displayName") or (away.get("team") or {}).get("name")
        if not raw_home or not raw_away:
            continue
        home_name = resolve_team(raw_home, known, norm_map)
        away_name = resolve_team(raw_away, known, norm_map)
        if home_name == away_name:
            raise ValueError(f"ESPN event resolves both teams to {home_name}: {event.get('id')}")
        if not (0 <= hs <= 15 and 0 <= aws <= 15) or hs == aws and False:
            raise ValueError(f"implausible football score {hs}-{aws} in event {event.get('id')}")
        out.append({
            "source": "ESPN public soccer scoreboard",
            "source_path": league,
            "competition": LEAGUES[league],
            "round": str((comp.get("notes") or [{}])[0].get("headline", "")) if comp.get("notes") else "",
            "date": game_date,
            "home_team": home_name,
            "away_team": away_name,
            "home_score": hs,
            "away_score": aws,
            "status": "finished_score_present",
        })
    return out


def date_chunks():
    # ESPN's public scoreboard accepts a calendar-year filter. Fetching 2026
    # once per league avoids hundreds of daily requests; results are filtered
    # to the 2026-27 season after the frozen archive cutoff below.
    return [("2026-01-01", "2026-12-29")]


def fetch_league_range(league: str, start: str, end: str) -> tuple[list[dict], dict]:
    dates_arg = "2026" if start == "2026-01-01" and end == "2026-12-29" else start.replace("-", "") + "-" + end.replace("-", "")
    params = urlencode({"dates": dates_arg, "limit": 1000})
    url = BASE_URL.format(league=league) + "?" + params
    range_error = None
    try:
        payload = fetch_json(url)
    except RuntimeError as exc:
        # ESPN scoreboard deployments may reject multi-day date ranges; the
        # single-day dates=YYYYMMDD endpoint remains the supported fallback.
        payload = {"events": []}
        range_error = str(exc)[:500]
    events = payload.get("events", [])
    dates = sorted({str(e.get("date", ""))[:10] for e in events if e.get("date")})
    meta = {"league": league, "start": start, "end": end, "range_event_count": len(events),
            "range_date_count": len(dates), "range_url": url}
    if range_error:
        meta["range_error"] = range_error
    # Fall back to daily scoreboards whenever the range endpoint is rejected
    # or returns fewer than two distinct event dates.
    if len(dates) >= 2:
        return payload_to_rows(payload, league), meta
    rows = []
    cursor = date.fromisoformat(start)
    last = date.fromisoformat(end)
    daily_calls = 0
    while cursor <= last:
        day = cursor.isoformat()
        daily_url = BASE_URL.format(league=league) + "?" + urlencode({"dates": day.replace("-", ""), "limit": 1000})
        rows.extend(payload_to_rows(fetch_json(daily_url), league))
        daily_calls += 1
        cursor += timedelta(days=1)
        time.sleep(0.06)
    meta["daily_fallback_calls"] = daily_calls
    return rows, meta


def payload_to_rows(payload: dict, league: str) -> list[dict]:
    # Resolution is performed in main after all source data has been parsed.
    out = []
    for event in payload.get("events", []):
        competitions = event.get("competitions") or []
        if not competitions:
            continue
        comp = competitions[0]
        status = comp.get("status") or event.get("status") or {}
        if (status.get("type") or {}).get("completed") is not True:
            continue
        competitors = comp.get("competitors") or []
        home = next((x for x in competitors if x.get("homeAway") == "home"), None)
        away = next((x for x in competitors if x.get("homeAway") == "away"), None)
        if not home or not away:
            continue
        try:
            hs, aws = int(home.get("score")), int(away.get("score"))
        except (TypeError, ValueError):
            continue
        raw_date = str(event.get("date") or comp.get("date") or "")
        raw_home = (home.get("team") or {}).get("displayName") or (home.get("team") or {}).get("name")
        raw_away = (away.get("team") or {}).get("displayName") or (away.get("team") or {}).get("name")
        if len(raw_date) < 10 or not raw_home or not raw_away:
            continue
        out.append({
            "_league": league, "_raw_date": raw_date[:10],
            "_raw_home": raw_home, "_raw_away": raw_away,
            "_home_score": hs, "_away_score": aws,
            "_round": str((comp.get("notes") or [{}])[0].get("headline", "")) if comp.get("notes") else "",
        })
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="historical_archive/FOOTBALL/normalized/completed_matches.csv.gz")
    p.add_argument("--season-output", default="historical_archive/FOOTBALL/normalized/season_2026_27_completed_matches.csv.gz")
    p.add_argument("--combined-output", default="historical_archive/FOOTBALL/normalized/completed_matches_with_2026_27.csv.gz")
    p.add_argument("--manifest", default="reports/backtest/FOOTBALL_2026_27_INGEST_MANIFEST.json")
    p.add_argument("--min-new-games", type=int, default=250)
    p.add_argument("--max-date", default="2026-12-29")
    args = p.parse_args()

    opener = gzip.open if args.base.endswith(".gz") else open
    with opener(args.base, "rt", encoding="utf-8-sig", newline="") as f:
        base = list(csv.DictReader(f))
    if not base:
        raise ValueError("football base corpus is empty")
    known = {r["home_team"] for r in base} | {r["away_team"] for r in base}
    norm_map = {}
    for team in known:
        key = norm_team(team)
        if key:
            if key in norm_map and norm_map[key] != team:
                norm_map.pop(key, None)
            else:
                norm_map[key] = team

    raw_rows, source_meta = [], []
    for league in LEAGUES:
        for start, end in date_chunks():
            rows, meta = fetch_league_range(league, start, end)
            raw_rows.extend(rows)
            source_meta.append(meta)
            time.sleep(0.12)

    season = []
    unresolved = []
    for raw in raw_rows:
        if not ("2026-09-21" <= raw["_raw_date"] <= args.max_date):
            continue
        try:
            home_name = resolve_team(raw["_raw_home"], known, norm_map)
            away_name = resolve_team(raw["_raw_away"], known, norm_map)
        except ValueError as exc:
            match = re.search(r"Unresolved ESPN team '(.+?)'", str(exc))
            unresolved.append({
                "date": raw["_raw_date"], "league": raw["_league"],
                "team": match.group(1) if match else "UNKNOWN",
                "home": raw["_raw_home"], "away": raw["_raw_away"],
                "error": str(exc),
            })
            continue
        if home_name == away_name:
            raise ValueError(f"football team alias collision: {raw}")
        hs, aws = raw["_home_score"], raw["_away_score"]
        if not (0 <= hs <= 15 and 0 <= aws <= 15):
            raise ValueError(f"implausible football score: {raw}")
        season.append({
            "source": "ESPN public soccer scoreboard",
            "source_path": raw["_league"],
            "competition": LEAGUES[raw["_league"]],
            "round": raw["_round"],
            "date": raw["_raw_date"],
            "home_team": home_name,
            "away_team": away_name,
            "home_score": hs,
            "away_score": aws,
            "status": "finished_score_present",
        })
    if unresolved:
        unique_unresolved = sorted({
            (item["league"], item["team"]) for item in unresolved
        })
        diagnostics = []
        for league, team in unique_unresolved:
            key = norm_team(team)
            suggestions = sorted(
                ((SequenceMatcher(None, key, norm_team(name)).ratio(), name)
                 for name in known),
                reverse=True,
            )[:4]
            diagnostics.append({
                "league": league, "espn_team": team,
                "suggestions": [{"similarity": round(score, 3), "training_name": name}
                                for score, name in suggestions],
            })
        raise ValueError("unresolved ESPN team labels; explicit mapping required: " +
                         json.dumps(diagnostics, ensure_ascii=False))

    unique = {}
    for row in season:
        key = (row["date"], row["home_team"], row["away_team"])
        old = unique.get(key)
        score = (int(row["home_score"]), int(row["away_score"]))
        if old and (int(old["home_score"]), int(old["away_score"])) != score:
            raise ValueError(f"conflicting ESPN scores for {key}")
        unique[key] = row
    season = sorted(unique.values(), key=lambda r: (r["date"], r["competition"], r["home_team"], r["away_team"]))
    if len(season) < args.min_new_games:
        raise ValueError(f"only {len(season)} new football games, minimum is {args.min_new_games}")
    if max(r["date"] for r in season) < "2026-12-20":
        raise ValueError("football ESPN refresh did not reach late December 2026")

    checks = [
        ("2026-12-29", "Hull City AFC", "Leeds United FC", 0, 5),
        ("2026-12-29", "Tottenham Hotspur FC", "Brighton & Hove Albion FC", 1, 1),
        ("2026-12-29", "Everton FC", "Manchester City FC", 0, 0),
    ]
    indexed = {(r["date"], r["home_team"], r["away_team"]): r for r in season}
    matched = []
    for d, h, a, hs, aws in checks:
        # Cross-check by normalized names, independent of the source's display spelling.
        row = next((r for r in season if r["date"] == d and
                    norm_team(r["home_team"]) == norm_team(h) and
                    norm_team(r["away_team"]) == norm_team(a)), None)
        if row is None or (int(row["home_score"]), int(row["away_score"])) != (hs, aws):
            raise ValueError(f"reviewed fixture cross-check failed: {(d,h,a)}")
        matched.append({"date": d, "home": h, "away": a, "score": [hs, aws], "matched": True})

    base_keys = {(r["date"][:10], r["home_team"], r["away_team"]): (int(float(r["home_score"])), int(float(r["away_score"]))) for r in base}
    combined = list(base)
    added = []
    for row in season:
        key = (row["date"], row["home_team"], row["away_team"])
        if key in base_keys:
            if base_keys[key] != (int(row["home_score"]), int(row["away_score"])):
                raise ValueError(f"ESPN/base score conflict for {key}")
            continue
        added.append(row)
    combined.extend(added)
    combined.sort(key=lambda r: (r["date"], r["competition"], r["home_team"], r["away_team"]))

    season_path = Path(args.season_output)
    combined_path = Path(args.combined_output)
    for path, rows in ((season_path, season), (combined_path, combined)):
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

    def digest(path):
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    manifest = {
        "status": "VERIFIED_CURRENT_SEASON_INGEST",
        "season": "2026-27",
        "cutoff_date": args.max_date,
        "base_games": len(base),
        "current_season_games_from_espn": len(season),
        "new_games_added": len(added),
        "combined_games": len(combined),
        "date_range": [min(r["date"] for r in season), max(r["date"] for r in season)],
        "league_counts": {league: sum(r["source_path"] == league for r in season) for league in LEAGUES},
        "reviewed_fixture_crosschecks": matched,
        "source_queries": source_meta,
        "season_file": {"path": str(season_path), "sha256": digest(season_path)},
        "combined_file": {"path": str(combined_path), "sha256": digest(combined_path)},
        "policy": "Only completed league fixtures from 8 current-season competitions; no cup events; strict team resolution; source/base conflicts fail closed; original CC0 corpus is not overwritten."
    }
    out = Path(args.manifest)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
