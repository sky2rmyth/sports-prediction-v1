"""Titan007 URL routing and explicitly-scoped source value parsing.

This module deliberately does not infer basketball handicap signs or parse
bookmaker odds tables. Those require verified detail-page schemas.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urlparse


FOOTBALL_ANALYSIS = "https://zq.titan007.com/analysis/{match_id}cn.htm"
BASKETBALL_ANALYSIS = "https://nba.titan007.com/analysis/{match_id}.htm"
BASKETBALL_SPREAD = "https://nba.titan007.com/odds/AsianOdds_n.aspx?id={match_id}"
BASKETBALL_TOTAL = "https://nba.titan007.com/odds/OverDown_n.aspx?id={match_id}"
BASKETBALL_MONEYLINE = "https://nba.titan007.com/1x2/oddslist/{match_id}.htm"


def _match_id(value: str | int) -> str:
    result = str(value).strip()
    if not result.isdigit():
        raise ValueError("Titan007 match_id must contain digits only")
    return result


def build_match_urls(sport: str, match_id: str | int) -> dict[str, str]:
    """Return known Titan007 pages for one fixture; NBA and CBA share basketball."""
    key = _match_id(match_id)
    normalized = sport.strip().upper()
    if normalized == "FOOTBALL":
        return {"analysis": FOOTBALL_ANALYSIS.format(match_id=key)}
    if normalized in {"NBA", "CBA"}:
        return {
            "analysis": BASKETBALL_ANALYSIS.format(match_id=key),
            "spread": BASKETBALL_SPREAD.format(match_id=key),
            "total": BASKETBALL_TOTAL.format(match_id=key),
            "moneyline": BASKETBALL_MONEYLINE.format(match_id=key),
        }
    raise ValueError("sport must be NBA, CBA, or FOOTBALL")


def match_id_from_url(url: str) -> str:
    """Extract a match id only from recognized Titan007 analysis/odds URLs."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path
    if host not in {"zq.titan007.com", "nba.titan007.com"}:
        raise ValueError("URL is not a recognized Titan007 match URL")
    patterns = (
        r"/analysis/(\d+)(?:cn)?\.htm$",
        r"/odds/(?:AsianOdds_n|OverDown_n)\.aspx$",
        r"/1x2/oddslist/(\d+)\.htm$",
    )
    for pattern in patterns:
        match = re.search(pattern, path, re.IGNORECASE)
        if match:
            if match.lastindex:
                return match.group(1)
            query = dict(part.split("=", 1) for part in parsed.query.split("&") if "=" in part)
            if query.get("id", "").isdigit():
                return query["id"]
    raise ValueError("URL does not contain a recognized Titan007 match id")


class _AnalysisLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href") or ""
        if re.search(r"/analysis/\\d+(?:cn)?\\.htm$", href, re.IGNORECASE):
            self.urls.append(href)
        # Football live-list rows expose the fixture id via EuropeOdds(id).
        match = re.search(r"EuropeOdds\\((\\d+)\\)", href, re.IGNORECASE)
        if match:
            self.urls.append(f"/analysis/{match.group(1)}cn.htm")


def extract_analysis_links(html: str, sport: str) -> list[dict[str, str]]:
    """Extract fixture analysis links from a captured Titan007 list-page HTML."""
    parser = _AnalysisLinkParser()
    parser.feed(html)
    expected_host = "zq.titan007.com" if sport.strip().upper() == "FOOTBALL" else "nba.titan007.com"
    found: dict[str, str] = {}
    for href in parser.urls:
        absolute = href if href.startswith("http") else f"https://{expected_host}{href}"
        parsed = urlparse(absolute)
        if (parsed.hostname or "").lower() != expected_host:
            continue
        try:
            key = match_id_from_url(absolute)
        except ValueError:
            continue
        found[key] = absolute
    return [{"match_id": key, "analysis_url": found[key]} for key in sorted(found, key=int)]


# The football list/detail notation is parsed only when the caller explicitly
# confirms that the displayed handicap is from the home team's perspective.
_ASIAN_LINES = {
    "平手": 0.0, "平/半": -0.25, "平半": -0.25,
    "半球": -0.5, "半/一": -0.75, "半一": -0.75,
    "一球": -1.0, "一/球半": -1.25, "一球/球半": -1.25,
    "球半": -1.5, "球半/两": -1.75, "球半/二": -1.75,
    "两球": -2.0, "两/两球半": -2.25, "两球/两球半": -2.25,
    "两球半": -2.5, "两球半/三": -2.75, "两球半/三球": -2.75,
    "三球": -3.0,
    "受平/半": 0.25, "受平半": 0.25,
    "受半球": 0.5, "受半/一": 0.75, "受半一": 0.75,
    "受一球": 1.0, "受一/球半": 1.25, "受一球/球半": 1.25,
    "受球半": 1.5, "受球半/两": 1.75, "受球半/二": 1.75,
    "受两球": 2.0, "受两/两球半": 2.25, "受两球/两球半": 2.25,
    "受两球半": 2.5, "受两球半/三": 2.75, "受三球": 3.0,
}


def parse_football_home_handicap(value: str, *, perspective: str) -> float:
    """Parse Chinese quarter-goal notation into canonical home-signed form.

    perspective must be explicitly 'home' or 'away'; no implicit orientation.
    A leading '*' is accepted as the documented Titan007 home-favorite marker.
    """
    if perspective not in {"home", "away"}:
        raise ValueError("perspective must be explicitly 'home' or 'away'")
    token = re.sub(r"\s+", "", str(value)).replace("＊", "*")
    if token.startswith("*"):
        token = token[1:]
        if perspective != "home":
            raise ValueError("starred Titan007 notation is only accepted for home perspective")
    if token not in _ASIAN_LINES:
        raise ValueError(f"UNRECOGNIZED_ASIAN_HANDICAP: {value!r}")
    line = _ASIAN_LINES[token]
    return line if perspective == "home" else -line
