from SHARED.build_review_dataset import build_one


def test_cba_review_reads_legacy_spread_line_home_key():
    record = {
        "canonical_id": "CBA-0009",
        "sport": "CBA",
        "decision_at": "2026-12-20T19:00:00+08:00",
        "identity": {
            "kickoff": "2026-12-20T19:35:00+08:00",
            "home_team": "北京首钢",
            "away_team": "辽宁本钢",
        },
        "markets": {
            "model": {
                "spread": {
                    "line_home": -13.5,
                    "home_cover": 0.49914,
                    "away_cover": 0.50086,
                },
                "total": {"line": 192.5},
            }
        },
        "decision": {
            "winner": "HOME",
            "winner_probability": 0.82,
            "handicap": "AWAY",
            "handicap_probability": 0.50,
            "total": "UNDER",
            "total_probability": 0.78,
        },
    }
    result = {"home_score": 94, "away_score": 84}

    sample = build_one(record, result)

    assert sample["market_lines"]["handicap"] == -13.5
    assert sample["settlement"]["handicap_result"] == "full_win"
    assert sample["market_lines"]["total"] == 192.5
    assert sample["settlement"]["total_result"] == "full_win"


def test_cba_review_falls_back_to_archived_page_consensus():
    record = {
        "canonical_id": "CBA-0010",
        "sport": "CBA",
        "decision_at": "2026-12-20T20:00:00+08:00",
        "identity": {
            "kickoff": "2026-12-20T20:30:00+08:00",
            "home_team": "青岛",
            "away_team": "宁波",
        },
        "markets": {
            "page": {
                "current_spread_consensus_home": -16.5,
                "current_total_consensus": 176.5,
            }
        },
        "decision": {
            "winner": "HOME",
            "handicap": "HOME",
            "total": "OVER",
        },
    }
    sample = build_one(record, {"home_score": 107, "away_score": 76})

    assert sample["market_lines"]["handicap"] == -16.5
    assert sample["market_lines"]["total"] == 176.5
    assert sample["settlement"]["handicap_result"] == "full_win"
    assert sample["settlement"]["total_result"] == "full_win"
