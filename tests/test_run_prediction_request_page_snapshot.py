from pathlib import Path
import json

from SHARED.run_prediction_request import extract_embedded_football_page_capture, resolve_page_context_capture
from SHARED.titan007_page_parser import parse_titan007_page_capture
from SHARED.page_capture_adapter import build_bookmaker_market_snapshots
from SHARED.titan007_football_context_parser import parse_titan007_football_context
from SHARED.market_movement import build_market_movement_diagnostics


HTML = """
即时走势比较
<table>
<tr><td>公司</td><td></td><td>欧洲指数</td><td>欧转亚盘</td><td>实际最新亚盘</td><td>进球数</td></tr>
<tr><td>主胜</td><td>和局</td><td>客胜</td><td>主队</td><td>亚让</td><td>客队</td><td>主队</td><td>亚让</td><td>客队</td><td>大球</td><td>盘口</td><td>小球</td></tr>
<tr><td>Crow*</td><td>初</td><td>2.10</td><td>3.20</td><td>3.50</td><td>0.90</td><td>平/半</td><td>0.95</td><td>0.90</td><td>平/半</td><td>0.88</td><td>0.92</td><td>2.5</td><td>0.90</td></tr>
<tr><td>即时</td><td>2.00</td><td>3.30</td><td>3.80</td><td>0.92</td><td>平/半</td><td>0.93</td><td>0.91</td><td>平/半</td><td>0.89</td><td>0.91</td><td>2.5/3</td><td>0.91</td></tr>
</table>
"""


def test_embedded_page_snapshot_is_promoted_to_live_capture_and_parsed():
    request = {
        "sport": "FOOTBALL",
        "event_id": "test-1",
        "home_team": "Home FC",
        "away_team": "Away FC",
        "source_url": "https://zq.titan007.com/analysis/test-1sb.htm",
        "source_captured_at": "2026-12-31T10:00:00+08:00",
        "kickoff": "2026-12-31T12:00:00+08:00",
        "page_snapshot": {
            "provider": "Titan007",
            "event_id": "test-1",
            "home_team": "Home FC",
            "away_team": "Away FC",
            "source_url": "https://zq.titan007.com/analysis/test-1sb.htm",
            "page_capture_at": "2026-12-31T10:00:00+08:00",
            "kickoff": "2026-12-31T12:00:00+08:00",
            "full_page_capture": HTML,
        },
    }
    capture = extract_embedded_football_page_capture(request)
    assert capture is not None
    assert capture["raw_excerpt"] == HTML
    parsed = parse_titan007_page_capture(capture)
    adapted = build_bookmaker_market_snapshots(parsed)
    assert adapted["paired_company_counts"]["1x2"] == 1
    assert adapted["paired_company_counts"]["asian_handicap"] == 1
    assert adapted["paired_company_counts"]["total"] == 1
    assert adapted["company_count"] == 1
    ah = next(x for x in adapted["bookmakers"] if x["market"] == "asian_handicap")
    assert ah["opening"]["direction_verified"] is True
    assert ah["opening"]["home_signed_line"] == -0.25
    total = next(x for x in adapted["bookmakers"] if x["market"] == "total")
    assert total["opening"]["odds"]["odds_format"] == "hong_kong"


def test_embedded_capture_is_not_guessed_for_other_sports_or_missing_html():
    assert extract_embedded_football_page_capture({"sport": "NBA", "page_snapshot": {}}) is None
    assert extract_embedded_football_page_capture({"sport": "FOOTBALL", "page_snapshot": {}}) is None



def test_real_archived_newcastle_forest_request_embeds_parseable_titan007_market_table():
    root = Path(__file__).resolve().parents[1]
    request = json.loads((root / "requests/predictions/FOOTBALL-3004027-20261230-currentpage.json").read_text(encoding="utf-8"))
    capture = extract_embedded_football_page_capture(request)
    assert capture is not None
    parsed = parse_titan007_page_capture(capture)
    adapted = build_bookmaker_market_snapshots(parsed)
    assert parsed["parser_provenance"]["home_perspective_ah_columns_verified"] is True
    assert adapted["paired_company_counts"]["1x2"] >= 10
    assert adapted["paired_company_counts"]["asian_handicap"] >= 10
    assert adapted["paired_company_counts"]["total"] >= 10
    movement = build_market_movement_diagnostics(
        "FOOTBALL", {"bookmakers": adapted["bookmakers"]},
        {"1X2": "HOME_WIN", "asian_handicap": "HOME", "total_goals": "OVER"},
    )
    assert movement["markets"]["1x2_company_audit"]["book_count"] >= 10
    assert movement["markets"]["handicap_company_audit"]["book_count"] >= 10
    assert movement["markets"]["total_company_audit"]["book_count"] >= 10
    assert movement["markets"]["1x2_company_audit"]["companies"][0]["opening_prices"]
    assert movement["markets"]["1x2_company_audit"]["companies"][0]["no_vig_probability_shift"]

def test_real_page_context_extracts_standings_comparison_h2h_and_absences():
    root = Path(__file__).resolve().parents[1]
    request = json.loads((root / "requests/predictions/FOOTBALL-3004027-20261230-currentpage.json").read_text(encoding="utf-8"))
    capture = extract_embedded_football_page_capture(request)
    request_market_capture = request.get('page_capture')
    resolved_context_capture = resolve_page_context_capture('FOOTBALL', request, request_market_capture)
    assert resolved_context_capture['home_team'] == capture['home_team']
    assert resolved_context_capture['away_team'] == capture['away_team']
    context = parse_titan007_football_context(resolved_context_capture)
    assert context["availability"]["standings"] is True
    assert context["availability"]["team_comparison"] is True
    assert context["availability"]["absences"] is True
    assert context["availability"]["head_to_head"] is True
    assert context["feature_vector"]["home_league_points"] is not None
    assert context["feature_vector"]["away_league_points"] is not None
    assert context["feature_vector"]["home_absence_count"] is not None
    assert context["availability"]["recent_results"] is True
    assert context["availability"]["upcoming_fixtures"] is True
    assert context["feature_vector"]["home_recent_points"] is not None
    assert context["availability"]["goal_count_and_half_distribution"] is True
    assert context["availability"]["half_full_result_distribution"] is True
    assert context["availability"]["goal_timing_distribution"] is True
    assert context["availability"]["season_goal_stats"] is True
    assert context["feature_vector"]["home_season_avg_goals_for"] is not None
    assert context["feature_vector"]["away_venue_avg_goals_against"] is not None
    assert context["availability"]["confirmed_starting_lineups"] is False
    assert context["availability"]["rest_days"] is True
    assert len(context["head_to_head"]) >= 3
    assert len(context["absences"]) >= 3
