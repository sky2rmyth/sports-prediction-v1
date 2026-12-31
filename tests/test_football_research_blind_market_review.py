from FOOTBALL.research_blind_market_review import settle_pick, summarize


def test_asian_handicap_uses_home_signed_line_for_both_sides():
    assert settle_pick("asian_handicap","HOME",2,0,-0.5)=="full_win"
    assert settle_pick("asian_handicap","AWAY",0,1,-0.5)=="full_win"


def test_under_quarter_line_inverts_over_settlement():
    assert settle_pick("total","UNDER",1,1,2.25)=="half_win"
    assert settle_pick("total","OVER",1,1,2.25)=="half_loss"


def test_passes_are_counted_not_removed():
    result=summarize([{"new":"pass"},{"new":"full_win"}],"new")
    assert result["matches"]==2
    assert result["actionable"]==1
    assert result["settlements"]["pass"]==1
    assert result["net_units_flat_stake"]==1.0
