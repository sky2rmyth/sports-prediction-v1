from FOOTBALL.model import FootballPregameModel
import FOOTBALL.predict as football_predict


def test_football_production_probabilities_are_monte_carlo_frequencies():
    model = FootballPregameModel()
    result = model.predict(
        "Home FC", "Away FC",
        asian_handicap_home=-0.5,
        total_line=2.5,
        simulations=12000,
        seed=20270101,
    )
    simulation = result["simulation"]
    counts = simulation["one_x_two_counts"]
    assert simulation["method"] == "monte_carlo_scoreline_sampling"
    assert result["probability_diagnostics"]["final_probability_source"] == "monte_carlo_empirical"
    assert result["probabilities"]["home_win"] == counts["home_win"] / 12000
    assert result["probabilities"]["draw"] == counts["draw"] / 12000
    assert result["probabilities"]["away_win"] == counts["away_win"] / 12000
    ah_counts = simulation["monte_carlo_empirical"]["asian_handicap_home"]
    for key, count in ah_counts.items():
        assert result["markets"]["asian_handicap_home"][key] == count
    total_counts = simulation["monte_carlo_empirical"]["total_over"]
    for key, count in total_counts.items():
        assert result["markets"]["total"][key] == count


def test_football_direction_is_not_reversed_by_ev_or_market_prices(monkeypatch):
    monkeypatch.setattr(
        football_predict,
        "filter_line_matched_bookmaker_odds",
        lambda page, raw: {
            "asian_handicap_best_home_handicap": 0.01,
            "asian_handicap_best_away_handicap": 10.0,
            "total_best_over": 0.01,
            "total_best_under": 10.0,
            "asian_handicap_odds_format": "hong_kong",
            "total_odds_format": "hong_kong",
            "odds_format": "hong_kong",
        },
    )
    monkeypatch.setattr(football_predict, "_bookmaker_no_vig_consensus", lambda page: {})
    result = {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.80, "draw": 0.10, "away_win": 0.10},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.80, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.20,
            },
            "total": {
                "full_win": 0.80, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.20,
            },
        },
    }
    output = football_predict.add_recommendations(result, page_markets={})
    assert output["recommendations"]["1X2"] == "HOME_WIN"
    assert output["recommendations"]["asian_handicap"] == "HOME"
    assert output["recommendations"]["total_goals"] == "OVER"
    assert output["recommendations"]["asian_handicap_ev_side"] == "AWAY"
    assert output["recommendations"]["total_goals_ev_side"] == "UNDER"
    assert output["recommendations"]["market_conflict_warning"] is False
