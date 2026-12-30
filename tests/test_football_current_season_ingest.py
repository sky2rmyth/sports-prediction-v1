from FOOTBALL.ingest_current_season import norm_team, resolve_team


def test_espn_team_names_resolve_to_existing_openfootball_training_names():
    known = {
        "Wolverhampton Wanderers FC",
        "Brighton & Hove Albion FC",
        "FC Bayern München",
        "FC Internazionale Milano",
        "Sporting Clube de Portugal",
        "Real Betis Balompié",
    }
    norm_map = {norm_team(name): name for name in known}
    assert resolve_team("Wolves", known, norm_map) == "Wolverhampton Wanderers FC"
    assert resolve_team("Brighton and Hove Albion", known, norm_map) == "Brighton & Hove Albion FC"
    assert resolve_team("Bayern Munich", known, norm_map) == "FC Bayern München"
    assert resolve_team("Inter", known, norm_map) == "FC Internazionale Milano"
    assert resolve_team("Sporting CP", known, norm_map) == "Sporting Clube de Portugal"
    assert resolve_team("Real Betis", known, norm_map) == "Real Betis Balompié"


def test_football_team_normalizer_removes_club_suffixes_and_accents():
    assert norm_team("FC Bayern München") == "bayern munchen"
    assert norm_team("Brighton & Hove Albion FC") == "brighton and hove albion"
    assert norm_team("Sport Lisboa e Benfica") == "sport lisboa benfica"
