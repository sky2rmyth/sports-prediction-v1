from FOOTBALL.research_page_market_adapter import normalize_observations


def test_pairs_same_book_and_market_only_and_rejects_unverified_ah():
    snap = {"snapshot_id":"s1","event_id":"e1","home_team":"H","away_team":"A",
            "captured_at":"2026-01-01T10:00:00+00:00",
            "event_time":"2026-01-01T12:00:00+00:00"}
    rows=[]
    for timing, stamp, home, away in (
        ("opening","2026-01-01T09:00:00+00:00",2.1,3.2),
        ("live","2026-01-01T10:00:00+00:00",2.0,3.4)):
        rows.append({"snapshot_id":"s1","event_id":"e1","home_team":"H","away_team":"A",
                     "source_company":"Book1","market":"1x2","timing":timing,
                     "captured_at":stamp,"odds_home":home,"odds_draw":3.0,"odds_away":away,
                     "period":"full_match"})
    for timing in ("opening","live"):
        rows.append({"snapshot_id":"s1","event_id":"e1","home_team":"H","away_team":"A",
                     "source_company":"Book1","market":"asian_handicap","timing":timing,
                     "captured_at":"2026-01-01T09:00:00+00:00","odds_home":1.9,
                     "odds_away":1.9,"line":-0.25,"direction_verified":False,
                     "period":"full_match"})
    out=normalize_observations(rows,[snap],"e1")
    assert len(out["bookmakers"]) == 1
    row=out["bookmakers"][0]
    assert row["market"] == "1x2"
    assert row["opening"]["odds"]["home"] == 2.1
    assert row["current"]["odds"]["home"] == 2.0
    assert out["audit"]["rejected"]["unverified_ah_direction"] == 2


def test_rejects_snapshots_without_proven_pregame_time():
    row={"snapshot_id":"s","event_id":"e","home_team":"H","away_team":"A",
         "source_company":"B","market":"1x2","timing":"opening",
         "captured_at":"2026-01-01T10:00:00+00:00",
         "odds_home":2.0,"odds_draw":3.0,"odds_away":4.0}
    out=normalize_observations([row],[{"snapshot_id":"s"}],"e")
    assert out["bookmakers"] == []
    assert out["audit"]["rejected"]["missing_or_not_pregame_timestamp"] == 1


def test_rejects_after_kickoff_snapshot():
    snap={"snapshot_id":"s","event_time":"2026-01-01T10:00:00+00:00"}
    row={"snapshot_id":"s","event_id":"e","home_team":"H","away_team":"A",
         "source_company":"B","market":"1x2","timing":"opening",
         "captured_at":"2026-01-01T10:01:00+00:00",
         "odds_home":2.0,"odds_draw":3.0,"odds_away":4.0}
    out=normalize_observations([row],[snap],"e")
    assert out["bookmakers"] == []
