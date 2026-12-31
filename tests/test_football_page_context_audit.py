from pathlib import Path
from FOOTBALL.research_page_context_audit import build_audit


def test_page_context_audit_deduplicates_retries_and_preserves_complete_fixture_features():
    root = Path(__file__).resolve().parents[1]
    report = build_audit(root)
    assert report['page_captures_parsed'] >= report['deduplicated_fixtures']
    assert report['unique_event_ids'] == report['deduplicated_fixtures']
    fixture = next(x for x in report['fixtures'] if x['event_id'] == '3004027')
    assert fixture['availability']['standings'] is True
    assert fixture['availability']['team_comparison'] is True
    assert fixture['feature_vector']['home_league_points'] == 25
    assert fixture['feature_vector']['away_league_points'] == 18
    assert fixture['feature_vector']['home_rest_days'] == 4
    assert fixture['feature_vector']['away_rest_days'] == 3