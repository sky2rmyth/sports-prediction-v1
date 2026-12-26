from SHARED.build_review_dataset import latest_forecast_view


def _base_record():
    return {
        "canonical_id": "NBA-0221",
        "sport": "NBA",
        "decision": {"handicap": "AWAY", "handicap_probability": 0.63},
        "markets": {
            "model": {"home_handicap": {"home_line": -4.5, "home_cover": 0.37, "away_cover": 0.63}},
            "page": {"current": {"home_spread": -4.5}},
        },
        "page_extraction": {
            "page_snapshot": {
                "line_direction_note": "所有盘口按主队视角记录：负数=主队让分，正数=主队受让。",
                "odds_rows": [
                    {"current": {"home_spread": -4.5}},
                    {"current": {"home_spread": -5.0}},
                    {"current": {"home_spread": -4.5}},
                    {"current": {"home_spread": -4.0}},
                ],
            }
        },
        "revisions": [],
    }


def _revision(home_line, page_line, raw_lines, note, revision_id="r1"):
    return {
        "revision_id": revision_id,
        "created_at": "2026-12-26T10:00:00+08:00",
        "reason": "test revision",
        "forecast": {
            "recommendations": {"handicap": "HOME", "handicap_probability": 0.66},
            "markets": {"home_handicap": {"home_line": home_line, "home_cover": 0.66, "away_cover": 0.34}},
            "page_markets": {"current": {"home_spread": page_line}},
            "page_snapshot": {
                "line_direction_note": note,
                "odds_rows": [{"current": {"home_spread": value}} for value in raw_lines],
            },
            "probabilities": {"home_win": 0.6, "away_win": 0.4, "tie": 0.0},
            "model": "nba-test",
        },
    }


def test_latest_nba_revision_with_reversed_raw_handicap_sign_falls_back_to_original():
    record = _base_record()
    record["revisions"] = [
        _revision(
            4.5, 4.5, [-4.5, -5.0, -4.5, -4.0],
            "所有盘口按主队视角记录：负数=主队让分，正数=主队受让。",
        )
    ]
    view = latest_forecast_view(record)
    assert view.get("_latest_revision_applied") is not True
    assert view["decision"]["handicap"] == "AWAY"
    assert view["markets"]["model"]["home_handicap"]["home_line"] == -4.5
    assert view["_revision_validation"]["status"] == "ALL_REVISIONS_REJECTED_FALLBACK_TO_ORIGINAL"
    assert "raw_bookmaker_home_line_sign_conflict" in view["_revision_validation"]["rejected_revisions"][0]["reason"]


def test_latest_revision_respects_documented_inverse_raw_sign_conversion():
    record = _base_record()
    record["revisions"] = [
        _revision(
            1.5, 1.5, [-1.5, -1.5, -1.0, -2.0],
            "页面原始值约定：负数原始值转换为主队正的受让分数；正数原始值转换为主队负的让分。",
        )
    ]
    view = latest_forecast_view(record)
    assert view["_latest_revision_applied"] is True
    assert view["decision"]["handicap"] == "HOME"
    assert view["_revision_validation"]["status"] == "LATEST_VALID_REVISION_APPLIED"


def test_latest_revision_model_line_must_match_page_signed_home_line():
    record = _base_record()
    record["revisions"] = [
        _revision(
            4.5, -4.5, [], "盘口已转换为主队视角。"
        )
    ]
    view = latest_forecast_view(record)
    assert view.get("_latest_revision_applied") is not True
    assert view["decision"]["handicap"] == "AWAY"
    assert "does_not_match_page_home_line" in view["_revision_validation"]["rejected_revisions"][0]["reason"]
