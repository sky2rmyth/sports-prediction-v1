"""Transparent football match-context analysis from Titan007 page captures.

This layer consumes structured pregame context and exposes evidence by domain.
It deliberately does not alter calibrated score probabilities until chronological
walk-forward validation promotes feature weights.
"""
from __future__ import annotations


def _number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _edge(home_value, away_value, *, higher_is_better=True):
    h, a = _number(home_value), _number(away_value)
    if h is None or a is None:
        return {"status": "INSUFFICIENT_PAIRED_DATA", "home": h, "away": a, "edge": None}
    if abs(h - a) < 1e-9:
        edge = "EVEN"
    else:
        edge = "HOME" if (h > a if higher_is_better else h < a) else "AWAY"
    return {"status": "AVAILABLE", "home": h, "away": a, "edge": edge,
            "difference_home_minus_away": h - a}


def build_match_context_analysis(context: dict | None) -> dict:
    """Return auditable team/context evidence without inventing feature weights."""
    if not isinstance(context, dict):
        return {"status": "NO_PAGE_CONTEXT", "probability_effect": "NONE"}
    features = context.get("feature_vector") if isinstance(context.get("feature_vector"), dict) else {}
    availability = context.get("availability") if isinstance(context.get("availability"), dict) else {}
    recent = context.get("recent_form") if isinstance(context.get("recent_form"), dict) else {}
    home, away = str(context.get("home_team") or ""), str(context.get("away_team") or "")
    h_recent, a_recent = recent.get(home, {}), recent.get(away, {})
    absences = context.get("absences") if isinstance(context.get("absences"), list) else []
    h_abs = [x for x in absences if isinstance(x, dict) and x.get("team") == home]
    a_abs = [x for x in absences if isinstance(x, dict) and x.get("team") == away]
    h_gf, h_ga = _number(h_recent.get("goals_for")), _number(h_recent.get("goals_against"))
    a_gf, a_ga = _number(a_recent.get("goals_for")), _number(a_recent.get("goals_against"))
    domains = {
        "league_strength": {
            "points": _edge(features.get("home_league_points"), features.get("away_league_points")),
            "rank": _edge(features.get("home_league_rank"), features.get("away_league_rank"), higher_is_better=False),
        },
        "recent_form": {
            "points": _edge(h_recent.get("points"), a_recent.get("points")),
            "goal_difference": _edge(h_gf - h_ga if h_gf is not None and h_ga is not None else None,
                                     a_gf - a_ga if a_gf is not None and a_ga is not None else None),
            "sample_games": {"home": h_recent.get("played"), "away": a_recent.get("played")},
        },
        "venue_performance": {
            "home_team_home_goals_for": features.get("home_venue_avg_goals_for"),
            "home_team_home_goals_against": features.get("home_venue_avg_goals_against"),
            "away_team_away_goals_for": features.get("away_venue_avg_goals_for"),
            "away_team_away_goals_against": features.get("away_venue_avg_goals_against"),
        },
        "season_goal_rates": {
            "home_attack": features.get("home_season_avg_goals_for"),
            "home_defence_conceded": features.get("home_season_avg_goals_against"),
            "away_attack": features.get("away_season_avg_goals_for"),
            "away_defence_conceded": features.get("away_season_avg_goals_against"),
        },
        "rest_and_schedule": {"rest_days": _edge(features.get("home_rest_days"), features.get("away_rest_days"))},
        "squad_availability": {
            "home_absence_records": len(h_abs) if availability.get("absences") else None,
            "away_absence_records": len(a_abs) if availability.get("absences") else None,
            "records": h_abs + a_abs,
            "note": "Absence records are evidence only; player importance/minutes are not inferred.",
        },
        "head_to_head": {
            "home_wins": features.get("h2h_home_wins"),
            "draws": features.get("h2h_draws"),
            "away_wins": features.get("h2h_away_wins"),
        },
        "goal_distribution": {
            key: value for key, value in features.items()
            if any(token in key for token in ("goals_0_count", "goals_1_count", "goals_2_count",
                                               "goals_3_count", "goals_4plus_count",
                                               "first_half_goals", "second_half_goals",
                                               "goal_time_1_10", "goal_time_81_90"))
        },
    }
    available_domains = [key for key, value in availability.items() if value is True]
    numeric_feature_count = sum(1 for value in features.values()
                                if isinstance(value, (int, float)) and not isinstance(value, bool))
    return {
        "status": "CONTEXT_ANALYZED" if numeric_feature_count or available_domains else "CONTEXT_CAPTURED_NO_USABLE_FEATURES",
        "home_team": home, "away_team": away,
        "availability": availability, "available_domains": available_domains,
        "numeric_feature_count": numeric_feature_count, "domains": domains,
        "probability_effect": "NOT_APPLIED_PENDING_CHRONOLOGICAL_WALK_FORWARD_VALIDATION",
        "probability_effect_reason": "No arbitrary feature weights; raw evidence is included in forecast analysis and archive, while probability changes require out-of-sample validation.",
    }
