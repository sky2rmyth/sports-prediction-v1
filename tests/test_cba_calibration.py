from CBA.backtest import _metrics, _odds
from CBA.model import CBAPregameModel

def test_closing_odds_decimal_comma_parser():
    assert _odds("1,667") == 1.667
    assert _odds("2.10") == 2.10
    assert _odds("1,0") is None

def test_binary_metrics_are_finite_and_correct():
    m = _metrics([0.8, 0.2, 0.7, 0.3], [1, 0, 0, 1])
    assert m["games"] == 4
    assert m["accuracy"] == 0.5
    assert m["brier"] > 0
    assert m["log_loss"] > 0

def test_elo_rating_changes_cba_projected_margin():
    games = [
        {"date":"2025-01-01","home_team":"A","away_team":"B","home_score":110,"away_score":80},
        {"date":"2025-01-02","home_team":"A","away_team":"B","home_score":108,"away_score":82},
        {"date":"2025-01-03","home_team":"A","away_team":"B","home_score":112,"away_score":85},
        {"date":"2025-01-04","home_team":"A","away_team":"B","home_score":111,"away_score":84},
        {"date":"2025-01-05","home_team":"A","away_team":"B","home_score":109,"away_score":81},
        {"date":"2025-01-06","home_team":"A","away_team":"B","home_score":113,"away_score":86},
    ]
    model = CBAPregameModel().fit(games)
    before = model.predict("A","B",exact_probabilities=True)["projected_home_margin"]
    model.elo_margin_factor = 0.03
    after = model.predict("A","B",exact_probabilities=True)["projected_home_margin"]
    assert after > before

def test_backtest_excludes_regulation_tie_without_overtime(tmp_path):
    import csv, gzip
    from CBA.backtest import load_games
    p = tmp_path / "cba.csv.gz"
    fields = ["date","home_team","away_team","home_score","away_score"]
    rows = [
        {"date":"2025-01-01","home_team":"A","away_team":"B","home_score":"101","away_score":"99"},
        {"date":"2025-01-02","home_team":"C","away_team":"D","home_score":"100","away_score":"100"},
    ]
    with gzip.open(p,"wt",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    valid, excluded = load_games(str(p))
    assert len(valid) == 1
    assert len(excluded) == 1
