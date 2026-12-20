"""Low-volume audit of bulk historical sports datasets; writes only a redacted JSON report."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

OUT = Path("reports/bulk-source-audit/latest.json")
UA = "sports-prediction-v1-source-audit/0.1 (+https://github.com/sky2rmyth/sports-prediction-v1)"


def get_json(url: str, timeout: int = 25):
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json, application/json"})
    with urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def audit_nba() -> dict:
    result = {"source": "llimllib/nba_data DuckDB catalog", "url": "https://basketball-data.billmill.org/nba/nba.duckdb"}
    try:
        import duckdb
        con = duckdb.connect()
        con.execute("INSTALL httpfs")
        con.execute("LOAD httpfs")
        con.execute("ATTACH 'https://basketball-data.billmill.org/nba/nba.duckdb' AS nba (READ_ONLY)")
        metadata_cursor = con.execute("SELECT * FROM nba.metadata")
        metadata_columns = [item[0] for item in metadata_cursor.description]
        metadata_rows = metadata_cursor.fetchall()
        result["metadata_columns"] = metadata_columns
        result["datasets"] = [
            {key: (value.isoformat() if hasattr(value, "isoformat") else value)
             for key, value in zip(metadata_columns, row)}
            for row in metadata_rows
        ]
        counts = {}
        for table in ("games", "team_game_logs", "player_game_logs", "player_season_stats",
                      "player_season_stats_per_game", "game_events", "player_game_status"):
            try:
                counts[table] = int(con.execute(f"SELECT COUNT(*) FROM nba.{table} WHERE season >= 2024").fetchone()[0])
            except Exception as exc:
                counts[table] = {"error": str(exc)[:240]}
        result["row_counts"] = counts
        result["status"] = "ok"
        con.close()
    except Exception as exc:
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
    return result


def audit_football() -> dict:
    result = {"source": "openfootball/football.json", "license": "CC0 / public domain",
              "url": "https://github.com/openfootball/football.json"}
    try:
        tree = get_json("https://api.github.com/repos/openfootball/football.json/git/trees/master?recursive=1")
        paths = [x["path"] for x in tree.get("tree", []) if x.get("type") == "blob" and x["path"].endswith(".json")]
        result["json_file_count"] = len(paths)
        result["season_paths"] = len([p for p in paths if re.match(r"^\d{4}-\d{2}/", p)])
        wanted = []
        for season in ("2025-26", "2024-25", "2018-19"):
            for code in ("en.1.json", "de.1.json", "es.1.json", "it.1.json", "fr.1.json"):
                match = next((p for p in paths if p == f"{season}/{code}"), None)
                if match:
                    wanted.append(match)
        samples = []
        for path in wanted:
            try:
                payload = get_json(f"https://raw.githubusercontent.com/openfootball/football.json/master/{path}")
                matches = payload.get("matches", [])
                finished = [m for m in matches if isinstance(m.get("score"), dict) and isinstance(m["score"].get("ft"), list) and len(m["score"]["ft"]) == 2]
                samples.append({"path": path, "competition": payload.get("name"), "matches": len(matches),
                                "finished_with_ft_score": len(finished),
                                "score_completeness": round(len(finished) / len(matches), 4) if matches else None})
                time.sleep(0.25)
            except Exception as exc:
                samples.append({"path": path, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        result["sample_seasons"] = samples
        result["status"] = "ok" if paths else "empty"
    except Exception as exc:
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
    return result


def audit_cba() -> dict:
    result = {
        "source": "CBA official data center / free API candidates",
        "official_site": "https://www.cba.net.cn/cbasjzx/index.jhtml",
        "credential_gated_candidates": {
            "BALLDONTLIE_CBA_API_KEY": bool(os.getenv("BALLDONTLIE_CBA_API_KEY")),
            "API_SPORTS_KEY": bool(os.getenv("API_SPORTS_KEY")),
            "HIGHLIGHTLY_API_KEY": bool(os.getenv("HIGHLIGHTLY_API_KEY")),
        },
    }
    try:
        req = Request(result["official_site"], headers={"User-Agent": UA})
        with urlopen(req, timeout=20) as response:
            body = response.read(300000).decode("utf-8", errors="replace")
            result["official_site_http_status"] = response.status
            result["official_site_bytes_sampled"] = len(body.encode("utf-8"))
            result["page_contains_stat_terms"] = any(term in body for term in ("球员", "球队", "技术统计", "数据中心"))
            result["status"] = "site_reachable"
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        result["status"] = "site_probe_error"
        result["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    return result


def main() -> None:
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "low-volume availability and schema audit only; not a full historical ingest",
        "sports": {"NBA": audit_nba(), "CBA": audit_cba(), "FOOTBALL": audit_football()},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
