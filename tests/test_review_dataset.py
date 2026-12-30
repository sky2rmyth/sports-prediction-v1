from SHARED.build_review_dataset import build_one, confidence_diagnostics, validate_review_ledger_date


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


def test_football_review_reads_signed_handicap_line_and_nested_current_page():
    record = {
        "canonical_id": "FOOTBALL-0381",
        "sport": "FOOTBALL",
        "decision_at": "2026-12-20T18:00:00+08:00",
        "identity": {
            "kickoff": "2026-12-20T20:00:00+08:00",
            "home_team": "Home FC",
            "away_team": "Away FC",
        },
        "markets": {
            "model": {
                "asian_handicap_home": {"home_line": -1.75},
                "total": {"line": 3.0},
            },
            "page": {"current": {"actual_asian_handicap_home_consensus": -1.75, "main_total": 3.0}},
        },
        "decision": {
            "1X2": "HOME_WIN",
            "asian_handicap": "AWAY",
            "total_goals": "UNDER",
        },
    }
    sample = build_one(record, {"home_score": 4, "away_score": 0})

    assert sample["market_lines"]["handicap"] == -1.75
    assert sample["market_lines"]["total"] == 3.0
    assert sample["settlement"]["handicap_result"] == "full_loss"
    assert sample["settlement"]["total_result"] == "full_loss"


def test_review_sample_preserves_full_football_1x2_probability_vector():
    record = {
        "canonical_id": "FOOTBALL-9000", "sport": "FOOTBALL",
        "model": {"probabilities": {
            "home_win": 0.45, "draw": 0.30, "away_win": 0.25
        }},
        "identity": {"home_team": "Home", "away_team": "Away"},
        "decision": {
            "1X2": "HOME_WIN", "1X2_probability": 0.45,
            "asian_handicap": "HOME", "total_goals": "UNDER"
        },
        "markets": {"model": {
            "asian_handicap_home": {"home_line": -0.25},
            "total": {"line": 2.5}
        }},
    }
    sample = build_one(record, {"home_score": 1, "away_score": 0})
    assert sample["prediction"]["probabilities"] == {
        "home_win": 0.45, "draw": 0.30, "away_win": 0.25
    }


def test_score_only_import_is_not_misreported_as_forecast_loss_or_market_sample():
    record = {
        "canonical_id": "CBA-0019",
        "sport": "CBA",
        "record_type": "post_match_training_only",
        "identity": {
            "home_team": "江苏肯帝亚",
            "away_team": "辽宁本钢",
            "kickoff": "2026-12-18T19:35:00+08:00",
        },
        "archive": {"status": "VERIFIED_RESULT_ONLY_SCORE_TRAINING_CANDIDATE"},
        "markets": {},
    }
    sample = build_one(record, {"home_score": 95, "away_score": 87})

    assert sample["settlement"]["winner_correct"] is None
    assert sample["prediction"]["winner_probability"] is None
    assert sample["prediction"]["handicap_probability"] is None
    assert sample["prediction"]["total_probability"] is None
    assert sample["sample_role"] == "score_training_only_no_pregame_forecast"
    assert sample["training_policy"] == "score_model_update_only; excluded_from_market_calibration_and_forecast_accuracy"


def test_review_sample_requires_explicit_market_flag_and_timezone_verified_pregame_cutoff():
    record = {
        "canonical_id": "CBA-0099",
        "sport": "CBA",
        "production_calibration_eligible": True,
        "market_calibration_eligibility": {"winner": True, "handicap": True, "total": True},
        "identity": {
            "home_team": "山东高速",
            "away_team": "广州智都集团",
            "kickoff": "2026-12-18T19:35:00+08:00",
        },
        "decision_at": "2026-12-18T10:30:00Z",
        "decision": {
            "winner": "HOME", "winner_probability": 0.61,
            "handicap": "HOME", "handicap_probability": 0.58,
            "total": "OVER", "total_probability": 0.54,
        },
        "markets": {},
    }
    sample = build_one(record, {"home_score": 98, "away_score": 92})

    assert sample["pregame_verified"] is True
    assert sample["production_calibration_eligible"] is True
    assert sample["market_calibration_eligibility"] == {
        "winner": True, "football_1x2": False, "handicap": True, "total": True
    }


def test_review_sample_preserves_archived_monte_carlo_score_means_and_residuals():
    record = {
        "canonical_id": "NBA-9991",
        "sport": "NBA",
        "identity": {"home_team": "Home", "away_team": "Away"},
        "decision": {
            "winner": "HOME", "winner_probability": 0.61,
            "handicap": "HOME", "handicap_probability": 0.55,
            "total": "UNDER", "total_probability": 0.53,
        },
        "markets": {
            "model": {
                "home_handicap": {"home_line": -3.5},
                "total": {"line": 220.5},
            }
        },
        "simulation": {
            "iterations": 50000,
            "mean_home_score": 112.0,
            "mean_away_score": 108.0,
            "seed": 20261223,
        },
    }

    sample = build_one(record, {"home_score": 105, "away_score": 102})

    assert sample["prediction"]["score_projection"] == {
        "home_score": 112.0,
        "away_score": 108.0,
        "total": 220.0,
        "margin": 4.0,
        "source": "simulation.mean_scores",
    }
    assert sample["score_error"] == {
        "home": -7.0,
        "away": -6.0,
        "total": -13.0,
        "margin": -1.0,
    }


def test_review_sample_keeps_score_projection_missing_when_archive_has_no_means():
    record = {
        "canonical_id": "CBA-9992",
        "sport": "CBA",
        "identity": {"home_team": "Home", "away_team": "Away"},
        "decision": {"winner": "HOME"},
        "markets": {},
    }
    sample = build_one(record, {"home_score": 90, "away_score": 88})
    assert sample["prediction"]["score_projection"] is None
    assert sample["score_error"] is None


def test_confidence_diagnostics_exposes_high_confidence_misses():
    samples = [
        {"prediction": {"handicap_probability": 0.85},
         "settlement": {"handicap_result": "full_loss"}},
        {"prediction": {"handicap_probability": 0.60},
         "settlement": {"handicap_result": "full_win"}},
        {"prediction": {"handicap_probability": 0.55},
         "settlement": {"handicap_result": "push"}},
    ]
    result = confidence_diagnostics(samples, "handicap_probability", "handicap_result")
    assert result["samples"] == 2
    assert result["high_confidence_misses_ge_75"] == 1
    assert result["observed_positive_rate"] == 0.5



def test_football_push_mass_is_removed_from_binary_win_probability():
    record = {
        "canonical_id": "FOOTBALL-9001", "sport": "FOOTBALL",
        "identity": {"home_team": "Home", "away_team": "Away"},
        "decision": {
            "1X2": "AWAY_WIN", "1X2_probability": 0.35,
            "asian_handicap": "HOME",
            "asian_handicap_positive_settlement_probability": 0.8549,
            "total_goals": "UNDER",
            "total_positive_settlement_probability": 0.8103,
        },
        "markets": {"model": {
            "asian_handicap_home": {
                "home_line": 2.0, "full_win": 0.8549, "half_win": 0.0,
                "push": 0.10036, "half_loss": 0.0, "full_loss": 0.04474,
            },
            "total": {
                "line": 3.5, "full_win": 0.1897, "half_win": 0.0,
                "push": 0.0, "half_loss": 0.0, "full_loss": 0.8103,
            },
        }},
    }
    sample = build_one(record, {"home_score": 0, "away_score": 3})

    # 85.49% is unconditional settlement mass; among decisive outcomes,
    # the conditional win probability is 85.49 / (85.49 + 4.474).
    assert abs(sample["prediction"]["handicap_probability"] - 0.8549 / (0.8549 + 0.04474)) < 1e-9
    assert sample["prediction"]["handicap_positive_settlement_probability"] == 0.8549
    assert sample["prediction"]["total_probability"] == 0.8103
    assert sample["prediction"]["total_positive_settlement_probability"] == 0.8103
    assert sample["settlement"]["handicap_result"] == "full_loss"
    assert sample["settlement"]["total_result"] == "full_win"



def test_legacy_cba_nested_market_probabilities_follow_selected_sides():
    record = {
        "canonical_id": "CBA-9002", "sport": "CBA",
        "identity": {"home_team": "Home", "away_team": "Away"},
        "decision": {
            "winner": "HOME",
            "handicap": "AWAY",
            "spread": {
                "home_cover_probability": 0.30,
                "away_cover_probability": 0.70,
            },
            "total": {
                "recommendation": "UNDER",
                "over_probability": 0.20,
                "under_probability": 0.80,
            },
        },
        "markets": {"model": {
            "home_handicap": {"home_line": -5.5},
            "total": {"line": 220.5},
        }},
    }
    sample = build_one(record, {"home_score": 100, "away_score": 90})
    assert sample["prediction"]["handicap"] == "AWAY"
    assert sample["prediction"]["handicap_probability"] == 0.70
    assert sample["prediction"]["total"] == "UNDER"
    assert sample["prediction"]["total_probability"] == 0.80


def test_review_uses_latest_immutable_forecast_revision(tmp_path):
    import json
    from pathlib import Path
    from SHARED.build_review_dataset import load_record, build_one

    record = {
        "canonical_id": "NBA-9998",
        "sport": "NBA",
        "identity": {
            "home_team": "Golden State Warriors",
            "away_team": "Denver Nuggets",
            "kickoff": "2026-12-26T11:30:00+08:00",
        },
        "decision_at": "2026-12-25T14:17:42+00:00",
        "decision": {"handicap": "AWAY", "handicap_probability": 0.6327,
                     "total": "UNDER", "total_probability": 0.5165},
        "markets": {"model": {
            "home_handicap": {"home_line": -4.5, "home_cover": 0.3673, "away_cover": 0.6327},
            "total": {"line": 234.5, "over": 0.4835, "under": 0.5165},
        }},
        "revisions": [{
            "created_at": "2026-12-25T14:22:22+00:00",
            "reason": "corrected signed handicap line",
            "source_url": "https://example.test/game",
            "forecast": {
                "model": "nba-rolling-elo-score-v2",
                "probabilities": {"home_win": 0.51375, "away_win": 0.48625, "tie": 0.0},
                "recommendations": {"handicap": "HOME", "handicap_probability": 0.6603,
                                    "total": "UNDER", "total_probability": 0.5165,
                                    "winner": "HOME", "winner_probability": 0.51375},
                "markets": {
                    "home_handicap": {"home_line": 4.5, "home_cover": 0.6603, "away_cover": 0.3397},
                    "total": {"line": 234.5, "over": 0.4835, "under": 0.5165},
                },
                "page_markets": {"opening": {"home_spread": 2.5, "total": 236.5},
                                 "current": {"home_spread": 4.5, "total": 234.5}},
                "simulation": {"iterations": 20000, "mean_home_score": 115.0,
                               "mean_away_score": 112.0, "seed": 20261225},
            },
        }],
    }
    records_dir = tmp_path / "NBA" / "records"
    records_dir.mkdir(parents=True)
    (records_dir / "NBA-9998.json").write_text(json.dumps(record), encoding="utf-8")

    latest = load_record(tmp_path, "NBA-9998")
    assert latest["decision"]["handicap"] == "HOME"
    assert latest["markets"]["model"]["home_handicap"]["home_line"] == 4.5
    assert latest["markets"]["page"]["current"]["home_spread"] == 4.5
    assert latest["decision_at"] == "2026-12-25T14:22:22+00:00"

    sample = build_one(latest, {"home_score": 120, "away_score": 110})
    assert sample["prediction"]["handicap"] == "HOME"
    assert sample["market_lines"]["handicap"] == 4.5



def test_review_date_validator_accepts_legacy_iana_timezone_label():
    record = {
        "canonical_id": "NBA-0200",
        "identity": {"kickoff": "2026-12-20 19:35 Asia/Shanghai"},
    }
    validate_review_ledger_date(record, "2026-12-20")


def test_review_date_validator_allows_next_day_prediction_or_review_batch():
    record = {
        "canonical_id": "NBA-0200",
        "identity": {"kickoff": "2026-12-20 19:35 Asia/Shanghai"},
    }
    # A prediction can be made the previous day and its result reviewed later.
    validate_review_ledger_date(record, "2026-12-21")


def test_basketball_review_uses_archived_market_leans_when_price_status_is_no_price_evaluation():
    for sport in ("NBA", "CBA"):
        record = {
            "canonical_id": f"{sport}-9993",
            "sport": sport,
            "identity": {"home_team": "Home", "away_team": "Away"},
            "decision": {
                "winner": "HOME",
                "winner_probability": 0.60,
                "handicap": "NO_PRICE_EVALUATION",
                "handicap_lean": "AWAY",
                "handicap_lean_probability": 0.80,
                "total": "NO_PRICE_EVALUATION",
                "total_lean": "UNDER",
                "total_lean_probability": 0.70,
            },
            "markets": {
                "model": {
                    "home_handicap": {"home_line": -5.5},
                    "total": {"line": 220.5},
                }
            },
        }

        sample = build_one(record, {"home_score": 100, "away_score": 110})

        assert sample["prediction"]["handicap"] == "AWAY"
        assert sample["prediction"]["handicap_probability"] == 0.80
        assert sample["prediction"]["total"] == "UNDER"
        assert sample["prediction"]["total_probability"] == 0.70
        assert sample["settlement"]["handicap_result"] == "full_win"
        assert sample["settlement"]["total_result"] == "full_win"



def test_legacy_cba_record_without_top_level_sport_is_reviewable(tmp_path):
    import json
    from SHARED.build_review_dataset import load_record

    record = {
        "canonical_id": "CBA-0061",
        "identity": {
            "sport": "CBA",
            "canonical_id": "CBA-0061",
            "home_team": "天津先行者",
            "away_team": "南京同曦宙光",
            "kickoff": "2026-12-30T19:35:00+08:00",
        },
        "archive": {
            "created_at": "2026-12-30T19:23:00+08:00",
            "source_url": "https://nba.titan007.com/analysis/743947.htm",
        },
        "page_markets": {
            "opening": {"home_spread": -11.5, "total_median": 194.5},
            "current": {"home_spread": -7.5, "total_median": 194.5},
            "companies": 11,
        },
        "simulation": {
            "iterations": 20000,
            "mean_home_score": 99.67962993451533,
            "mean_away_score": 93.80131272038443,
        },
        "probabilities": {
            "home_win": 0.6798146508253151,
            "away_win": 0.3201853491746849,
            "home_cover_minus7_5": 0.4547704806954064,
            "away_cover_plus7_5": 0.5452295193045936,
            "over194_5": 0.4894074134672512,
            "under194_5": 0.5105925865327487,
        },
        "decision": {
            "winner": "HOME",
            "handicap": "AWAY",
            "handicap_line": "+7.5",
            "total": "UNDER",
            "total_line": 194.5,
        },
        "model": {"trained_games": 4539, "status": "CANDIDATE"},
    }
    records_dir = tmp_path / "CBA" / "records"
    records_dir.mkdir(parents=True)
    (records_dir / "CBA-0061.json").write_text(
        json.dumps(record, ensure_ascii=False), encoding="utf-8"
    )

    loaded = load_record(tmp_path, "CBA-0061")
    sample = build_one(loaded, {"home_score": 102, "away_score": 97})

    assert sample["decision_at"] == "2026-12-30T19:23:00+08:00"
    assert sample["pregame_verified"] is True
    assert sample["production_calibration_eligible"] is False
    assert sample["prediction"]["winner"] == "HOME"
    assert sample["prediction"]["winner_probability"] == 0.6798146508253151
    assert sample["prediction"]["handicap"] == "AWAY"
    assert sample["prediction"]["handicap_probability"] == 0.5452295193045936
    assert sample["prediction"]["total"] == "UNDER"
    assert sample["prediction"]["total_probability"] == 0.5105925865327487
    assert abs(sample["prediction"]["score_projection"]["total"] - 193.4809426554) < 1e-9
    assert sample["market_lines"] == {"handicap": -7.5, "total": 194.5}
    assert sample["settlement"]["winner_correct"] is True
    assert sample["settlement"]["handicap_result"] == "full_win"
    assert sample["settlement"]["total_result"] == "full_loss"



def test_legacy_cba_invalid_mc_cover_frequency_is_flagged_and_probability_suppressed():
    record = {
        "canonical_id": "CBA-0017",
        "sport": "CBA",
        "decision_at": "2026-12-22T16:28:00+08:00",
        "identity": {
            "home_team": "吉林长白山恩都里",
            "away_team": "山东高速",
            "kickoff": "2026-12-22T19:35:00+08:00",
        },
        "archive": {
            "production_model_status": "NOT_VERIFIED",
            "production_calibration_eligible": False,
        },
        "markets": {
            "model_input": {"handicap_reference": -6.5, "total_reference": 185.5},
        },
        "decision": {
            "winner": "AWAY",
            "winner_probability": 0.549,
            "handicap": "HOME_PLUS_6_5",
            "handicap_line": -6.5,
            "handicap_probability": 0.62074,
            "total": "UNDER",
            "total_line": 185.5,
            "total_probability": 0.525835,
        },
        "simulation": {
            "iterations": 200000,
            "home_plus_6_5_cover_frequency": 0.62074,
            "away_minus_6_5_cover_frequency": 0.292475,
        },
    }
    sample = build_one(record, {"home_score": 90, "away_score": 95})
    assert sample["archived_simulation_integrity"]["status"] == "INVALID"
    assert "must sum to 1" in sample["archived_simulation_integrity"]["reason"]
    assert sample["prediction"]["handicap_probability"] is None
    assert sample["market_calibration_eligibility"]["handicap"] is False
    # Keep the historical directional lean and settlement sample for review.
    assert sample["prediction"]["handicap"] == "HOME"
    assert sample["settlement"]["handicap_result"] is not None


def test_cba_pass_total_is_scored_from_projection_against_blocked_market_median():
    record = {
        "canonical_id": "CBA-0058",
        "sport": "CBA",
        "decision_at": "2026-12-30T11:10:16+00:00",
        "identity": {
            "home_team": "山西",
            "away_team": "北控",
            "kickoff": "2026-12-30T19:35:00+08:00",
        },
        "decision": {
            "winner": "HOME",
            "winner_probability": 0.6789572099034448,
            "handicap": "NO_PRICE_EVALUATION",
            "handicap_lean": "HOME",
            "handicap_lean_probability": 0.5155014526840349,
            "total": "PASS_BOOKMAKER_DIVERGENCE",
        },
        "model": {
            "projected_home_score": 97.02,
            "projected_away_score": 91.02,
            "projected_total": 188.05,
            "probabilities": {"home_win": 0.6789572099034448, "away_win": 0.3210427900965552},
        },
        "simulation": {
            "iterations": 20000,
            "mean_home_score": 96.97354478547821,
            "mean_away_score": 91.12616481349369,
        },
        "markets": {
            "model": {
                "home_handicap": {"home_line": -5.5, "home_cover": 0.5155014526840349},
            },
            "page": {
                "automatic_line_selection": {
                    "total": {
                        "status": "PASS_BOOKMAKER_DIVERGENCE",
                        "median_line": 179.5,
                        "publish_blocked": True,
                    }
                }
            },
        },
    }

    sample = build_one(record, {"home_score": 97, "away_score": 98})

    assert sample["prediction"]["total"] == "OVER"
    assert sample["prediction"]["total_probability"] is None
    assert sample["market_lines"]["total"] == 179.5
    assert sample["market_action_status"]["total"] == "PASS_BOOKMAKER_DIVERGENCE"
    # Official archived score projection wins over the Monte Carlo sample mean.
    assert sample["prediction"]["score_projection"]["total"] == 188.05
    assert sample["prediction"]["score_projection"]["source"] == "archived_projected_scores"
    assert sample["settlement"]["total_result"] == "full_win"



def test_cba_dec30_all_six_canonical_archives_review_including_pass_totals():
    from pathlib import Path
    from SHARED.build_review_dataset import load_record

    root = Path(__file__).resolve().parents[1] / "historical_archive" / "predictions"
    results = {
        "CBA-0056": (82, 92),
        "CBA-0057": (90, 82),
        "CBA-0058": (97, 98),
        "CBA-0059": (82, 91),
        "CBA-0060": (104, 103),
        "CBA-0061": (102, 97),
    }
    samples = [
        build_one(load_record(root, canonical_id),
                  {"home_score": scores[0], "away_score": scores[1]})
        for canonical_id, scores in results.items()
    ]

    assert len(samples) == 6
    assert sum(s["settlement"]["winner_correct"] is True for s in samples) == 3
    assert sum(s["settlement"]["handicap_result"] in ("full_win", "half_win")
               for s in samples) == 3
    assert sum(s["settlement"]["total_result"] in ("full_win", "half_win")
               for s in samples) == 2
    assert all(s["prediction"]["total"] in ("OVER", "UNDER") for s in samples)
    assert samples[2]["market_action_status"]["total"] == "PASS_BOOKMAKER_DIVERGENCE"
    assert samples[3]["prediction"]["handicap"] == "AWAY"
    assert samples[3]["market_lines"]["handicap"] == -3.5
    assert samples[5]["market_lines"] == {"handicap": -7.5, "total": 194.5}
    total_mae = sum(abs(s["score_error"]["total"]) for s in samples) / len(samples)
    assert round(total_mae, 2) == 13.50



def test_diagnostic_cba_review_file_matches_canonical_archive_builder():
    import json
    import math
    from pathlib import Path
    from SHARED.build_review_dataset import load_record

    root = Path(__file__).resolve().parents[1]
    archive_root = root / "historical_archive" / "predictions"
    report_path = root / "reports" / "diagnostic_cba_review_2026-12-31.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    result_path = root / "historical_archive" / "reviews" / "diagnostic_results_2026-12-31.json"
    results = json.loads(result_path.read_text(encoding="utf-8"))
    result_by_id = {row["canonical_id"]: row for row in results["records"]}

    assert report["diagnostic_only"] is True
    assert report["model_fit_allowed"] is False
    assert report["production_calibration_allowed"] is False
    assert report["sample_count"] == 6
    assert len(report["samples"]) == 6

    for stored in report["samples"]:
        canonical_id = stored["canonical_id"]
        result = result_by_id[canonical_id]
        rebuilt = build_one(
            load_record(archive_root, canonical_id),
            {"home_score": result["home_score"], "away_score": result["away_score"]},
        )
        assert stored["production_calibration_eligible"] is False
        assert stored["market_calibration_eligibility"] == {
            "winner": False, "football_1x2": False, "handicap": False, "total": False
        }
        for key in ("winner", "handicap", "total"):
            assert stored["prediction"][key] == rebuilt["prediction"][key]
        assert stored["settlement"] == rebuilt["settlement"]
        assert stored["market_lines"] == rebuilt["market_lines"]
        assert stored["actual"] == rebuilt["actual"]
        assert stored["market_action_status"] == rebuilt["market_action_status"]
        for key in ("winner_probability", "handicap_probability", "total_probability"):
            a, b = stored["prediction"][key], rebuilt["prediction"][key]
            assert (a is None and b is None) or math.isclose(float(a), float(b), abs_tol=1e-12)
        stored_projection = stored["prediction"]["score_projection"]
        rebuilt_projection = rebuilt["prediction"]["score_projection"]
        for key in ("home_score", "away_score", "total", "margin"):
            assert math.isclose(stored_projection[key], rebuilt_projection[key], abs_tol=1e-9)
        for key, value in stored["score_error"].items():
            assert math.isclose(value, rebuilt["score_error"][key], abs_tol=1e-9)
