from CBA.bootstrap import parse_csv_bytes

def test_parse_cba_csv_with_separate_score_columns():
    raw = ("date,home_team,away_team,home_score,away_score,odds1,odds2\n"
           "2025-01-02,Team A,Team B,101,98,1.70,2.10\n").encode()
    rows = parse_csv_bytes(raw, 2025, "https://example.test/2025.csv")
    assert rows[0]["date"] == "2025-01-02"
    assert rows[0]["home_team"] == "Team A"
    assert rows[0]["away_score"] == 98
    assert rows[0]["home_odds_close"] == "1.70"

def test_parse_cba_csv_with_match_and_combined_score():
    raw = ("Date;Match;Score\n02.01.2025;Team A — Team B;101:98\n").encode()
    rows = parse_csv_bytes(raw, 2025, "https://example.test/2025.csv")
    assert rows[0]["date"] == "2025-01-02"
    assert rows[0]["home_team"] == "Team A"
    assert rows[0]["home_score"] == 101
    assert rows[0]["away_score"] == 98
