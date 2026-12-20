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

def test_parse_real_source_header_shape():
    raw = ("Event date,Event time (UTC),Country,Tournament,Home team,Away team,"
           "Home win (1) opening odds,Home win (1) closing odds,"
           "Away win (2) opening odds,Away win (2) closing odds,Final score,"
           "Period 1,Period 2,Period 3,Period 4,Period 5\\n"
           "2015-10-31,11:35,China,CBA,Team A,Team B,1.7,1.8,2.0,2.1,101:98,25:20,24:25,26:24,26:29,\\n").encode()
    rows = parse_csv_bytes(raw, 2015, "https://example.test/2015.csv")
    assert rows[0]["home_team"] == "Team A"
    assert rows[0]["away_team"] == "Team B"
    assert rows[0]["home_score"] == 101
    assert rows[0]["away_score"] == 98
    assert rows[0]["home_odds_close"] == "1.8"
    assert rows[0]["away_odds_close"] == "2.1"
