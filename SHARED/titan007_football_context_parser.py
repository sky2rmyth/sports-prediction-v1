"""Extract structured, provenance-preserving context from Titan007 football pages."""
from __future__ import annotations
import re
from datetime import datetime
from html import unescape
from typing import Any
from SHARED.titan007_page_parser import _TableParser

def _rows(raw: str, start: str, end: str | None = None) -> list[list[str]]:
    pos = raw.find(start)
    if pos < 0: return []
    stop = raw.find(end, pos + len(start)) if end else -1
    fragment = raw[pos + len(start):stop if stop >= 0 else None]
    parser = _TableParser()
    parser.feed(fragment)
    return parser.rows

def _clean(value: str) -> str:
    return ' '.join(str(value).replace('\xa0', ' ').split())

def _team_label(value: str) -> str:
    value = _clean(value)
    return value.split(']', 1)[-1].strip() if ']' in value else value

def _score(value: str) -> tuple[int, int] | None:
    match = re.search(r'(?<!\d)(\d+)\s*[-:]\s*(\d+)', value)
    return (int(match.group(1)), int(match.group(2))) if match else None

def parse_titan007_football_context(capture: dict[str, Any]) -> dict[str, Any]:
    raw = capture.get('raw_excerpt')
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('TITAN007_CONTEXT_RAW_HTML_REQUIRED')
    home, away = str(capture.get('home_team') or ''), str(capture.get('away_team') or '')
    result: dict[str, Any] = {'source': 'Titan007 full_page_capture', 'home_team': home, 'away_team': away}
    standings = {}
    current_team, current_period = None, None
    for row in _rows(raw, '联赛积分排名', '杯赛积分排名'):
        cells = [_clean(x) for x in row]
        if not cells: continue
        if len(cells) == 1 and (']' in cells[0] or cells[0] in {home, away}):
            current_team = _team_label(cells[0])
            standings.setdefault(current_team, {})
        elif cells[0] in {'全场', '半场'}:
            current_period = cells[0]
        elif current_team and cells[0] in {'总', '主', '客', '近6'} and len(cells) >= 10:
            keys = ['games','wins','draws','losses','goals_for','goals_against','goal_difference','points','rank','win_rate']
            vals = cells[1:11]
            parsed = {k: (float(v.rstrip('%')) if k == 'win_rate' and v else int(v) if v and re.fullmatch(r'-?\d+',v) else None) for k,v in zip(keys, vals)}
            standings[current_team].setdefault(current_period or '全场', {})[cells[0]] = parsed
    if standings: result['standings'] = standings
    comparison = {}
    rows = _rows(raw, '数据对比', '阵容情况')
    header_index = next((i for i,r in enumerate(rows) if len(r)>=3 and _clean(r[0])=='球队' and _clean(r[1])=='全部'), None)
    if header_index is not None and header_index+2 < len(rows):
        comparison_keys = ['overall_wins_pct','overall_draws_pct','overall_losses_pct',
                           'overall_goals_for','overall_goals_against','overall_goal_difference',
                           'overall_avg_goals','overall_avg_corners','overall_avg_yellow_cards',
                           'same_venue_goals_for','same_venue_goals_against','same_venue_goal_difference',
                           'same_venue_avg_goals','same_venue_wins_pct','same_venue_draws_pct','same_venue_losses_pct']
        for row in rows[header_index+2:]:
            cells = [_clean(x) for x in row]
            if cells and cells[0] in {home, away} and len(cells) >= len(comparison_keys)+1:
                values = {}
                for key,value in zip(comparison_keys,cells[1:]):
                    try: values[key] = float(value.rstrip('%')) if value else None
                    except ValueError: values[key] = value
                comparison[cells[0]] = values
    if comparison: result['team_comparison'] = comparison
    absences, current_team = [], None
    for row in _rows(raw, '阵容情况', '球员上一场出场评分'):
        cells = [_clean(x) for x in row]
        if len(cells)==1 and cells[0] in {home,away}: current_team = cells[0]
        elif len(cells)>=2 and current_team and cells[0] not in {'球员','号码'} and cells[1] not in {'缺阵原因','位置'} and cells[0] and cells[1]:
            if any(token in cells[0] for token in ('(中卫)','(右后卫)','(前锋)','(中锋)','(前腰)','(中前卫)','(守门员)','(左后卫)','(后腰)','(边锋)')) or re.match(r'^\d+\s',cells[0]):
                absences.append({'team':current_team,'player':cells[0],'status_or_reason':cells[1]})
    if absences: result['absences'] = absences
    def match_rows(section_start: str, section_end: str | None) -> list[dict]:
        matches=[]
        pos = raw.find(section_start)
        if pos < 0: return matches
        stop = raw.find(section_end, pos + len(section_start)) if section_end else -1
        section = raw[pos + len(section_start):stop if stop >= 0 else None]
        for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', section, flags=re.I|re.S):
            cells = []
            for td in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>', tr, flags=re.I|re.S):
                value = re.sub(r'<[^>]+>', ' ', td)
                cells.append(_clean(unescape(value)))
            if len(cells)>=6 and re.fullmatch(r'\d{2}-\d{2}(?:-\d{2})?',cells[1] or '') and _score(cells[3]):
                score=_score(cells[3])
                matches.append({'competition':cells[0],'date':cells[1],'home_team':cells[2],'home_goals':score[0],'away_goals':score[1],'away_team':cells[5],'half_time':cells[3].split('(')[1].rstrip(')') if '(' in cells[3] else None})
        return matches
    h2h=match_rows('对赛往绩','近期战绩')
    if h2h: result['head_to_head'] = h2h
    recent=match_rows('近期战绩','未来五场')
    if recent:
        result['recent_results'] = recent
        def recent_summary(team):
            played = wins = draws = losses = gf = ga = 0
            for match in recent:
                if match['home_team'] == team:
                    scored, conceded = match['home_goals'], match['away_goals']
                elif match['away_team'] == team:
                    scored, conceded = match['away_goals'], match['home_goals']
                else:
                    continue
                played += 1
                gf += scored
                ga += conceded
                wins += int(scored > conceded)
                draws += int(scored == conceded)
                losses += int(scored < conceded)
            return {'played': played, 'wins': wins, 'draws': draws, 'losses': losses,
                    'goals_for': gf, 'goals_against': ga, 'points': wins*3 + draws}
        result['recent_form'] = {home: recent_summary(home), away: recent_summary(away)}
    upcoming=[]
    for row in _rows(raw, '未来五场', '以上资料仅供参考'):
        cells=[_clean(x) for x in row]
        if len(cells)>=3 and re.fullmatch(r'\d{2}-\d{2}',cells[0] or ''):
            upcoming.append({'date':cells[0],'competition':cells[1],'fixture':cells[2],'days_away':int(re.search(r'\d+',cells[5]).group()) if len(cells)>5 and re.search(r'\d+',cells[5]) else None})
    if upcoming: result['upcoming_fixtures'] = upcoming
    season_goal_stats = {}
    for team_key, section_start, section_end in (
        (home, '主队得失球统计', '主队净胜球统计'),
        (away, '客队得失球统计', '客队净胜球统计'),
    ):
        pos = raw.find(section_start)
        stop = raw.find(section_end, pos + len(section_start)) if pos >= 0 else -1
        if pos < 0: continue
        fragment = raw[pos + len(section_start):stop if stop >= 0 else None]
        scopes = {'总': {}, '主场' if team_key == home else '客场': {}, '近六场': {}}
        scope = '总'
        for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', fragment, flags=re.I|re.S):
            cells = [_clean(unescape(re.sub(r'<[^>]+>', ' ', td)))
                     for td in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>', tr, flags=re.I|re.S)]
            row_text = ' '.join(cells)
            if '主场' in row_text or '主 场' in row_text: scope = '主场'
            elif '客场' in row_text or '客 场' in row_text: scope = '客场'
            elif '近六场' in row_text or '近 六 场' in row_text: scope = '近六场'
            for label, key in (('进球总数','goals_for'), ('失球总数','goals_against'),
                               ('平均进球','avg_goals_for'), ('平均失球','avg_goals_against')):
                if label in row_text:
                    nums = re.findall(r'\[([0-9]+(?:\.[0-9]+)?)\]', row_text)
                    if nums:
                        scopes.setdefault(scope,{})[key] = float(nums[0])
        if any(scopes.values()): season_goal_stats[team_key] = scopes
    if season_goal_stats: result['season_goal_stats'] = season_goal_stats

    # Goal-count and half split distributions are two adjacent tables ordered home then away.
    goal_distribution = {}
    distribution_rows = _rows(raw, '入球数/上下半场入球分布', '半全场')
    dist_headers = [i for i,row in enumerate(distribution_rows)
                    if len(row) >= 8 and _clean(row[1]) == '0'
                    and [_clean(x) for x in row[2:7]] == ['1','2','3','4+','上半场']]
    # The final column is 下半场; preserve the source header exactly.
    for index, header_i in enumerate(dist_headers[:2]):
        team = home if index == 0 else away
        header = [_clean(x) for x in distribution_rows[header_i]]
        values = {}
        next_header = dist_headers[index+1] if index+1 < len(dist_headers) else len(distribution_rows)
        for row in distribution_rows[header_i+1:next_header]:
            cells = [_clean(x) for x in row]
            if cells and cells[0] in {'总','主','客'} and len(cells) >= len(header):
                values[cells[0]] = {key: int(value) if value.isdigit() else None
                                    for key,value in zip(header[1:], cells[1:])}
        if values: goal_distribution[team] = values
    if goal_distribution: result['goal_count_and_half_distribution'] = goal_distribution

    half_full = {}
    half_rows = _rows(raw, '半全场', '进球数/单双')
    group_index = 0
    current_group = None
    for row in half_rows:
        cells = [_clean(x) for x in row]
        if cells and cells[0] == '半场' and len(cells) >= 9:
            current_group = {'half_header': cells[1:]}
        elif cells and cells[0] == '全场' and current_group is not None:
            current_group['full_header'] = cells[1:]
        elif cells and cells[0] in {'总','主','客'} and current_group is not None:
            current_group.setdefault('records', {})[cells[0]] = cells[1:]
            if cells[0] == '客':
                half_full[home if group_index == 0 else away] = current_group
                group_index += 1
                current_group = None
    if half_full: result['half_full_result_distribution'] = half_full

    # Goal timing tables are paired in home/away order; keep bins and raw counts.
    timing = {}
    timing_rows = _rows(raw, '进球时间', '本赛季数据统计比较')
    timing_headers = [i for i,row in enumerate(timing_rows)
                      if len(row) >= 10 and _clean(row[1]) == '1-10']
    for index, header_i in enumerate(timing_headers[:2]):
        team = home if index == 0 else away
        header = [_clean(x) for x in timing_rows[header_i]]
        records = {}
        next_header = timing_headers[index+1] if index+1 < len(timing_headers) else len(timing_rows)
        for row in timing_rows[header_i+1:next_header]:
            cells = [_clean(x) for x in row]
            if cells and cells[0] in {'总','主','客'} and len(cells) >= len(header):
                records[cells[0]] = {key: int(value) if value.isdigit() else None
                                     for key,value in zip(header[1:], cells[1:])}
        if records: timing[team] = records
    if timing: result['goal_timing_distribution'] = timing

    result['availability'] = {
        'standings': bool(standings), 'team_comparison': bool(comparison),
        'absences': bool(absences), 'head_to_head': bool(h2h),
        'recent_results': bool(recent), 'upcoming_fixtures': bool(upcoming),
        'goal_count_and_half_distribution': bool(goal_distribution),
        'half_full_result_distribution': bool(half_full),
        'goal_timing_distribution': bool(timing),
        'season_goal_stats': bool(season_goal_stats),
        'team_technical_stats': bool(comparison),
        'injury_status': bool(absences),
        'confirmed_starting_lineups': ('首发阵容' in raw or '预计首发' in raw),
        'rest_days': False,
    }
    home_table = standings.get(home, {})
    away_table = standings.get(away, {})
    home_full = home_table.get('全场', {}).get('总', {})
    away_full = away_table.get('全场', {}).get('总', {})
    home_home = home_table.get('全场', {}).get('主', {})
    away_away = away_table.get('全场', {}).get('客', {})
    def num(mapping, key):
        value = mapping.get(key) if isinstance(mapping, dict) else None
        return float(value) if isinstance(value, (int, float)) else None
    h2h_home_wins = h2h_draws = h2h_away_wins = 0
    for match in h2h:
        if match['home_team'] == home:
            h2h_home_wins += int(match['home_goals'] > match['away_goals'])
            h2h_away_wins += int(match['home_goals'] < match['away_goals'])
            h2h_draws += int(match['home_goals'] == match['away_goals'])
        elif match['away_team'] == home:
            h2h_home_wins += int(match['away_goals'] > match['home_goals'])
            h2h_away_wins += int(match['away_goals'] < match['home_goals'])
            h2h_draws += int(match['away_goals'] == match['home_goals'])
    home_season_goals = season_goal_stats.get(home, {})
    away_season_goals = season_goal_stats.get(away, {})
    home_goal_total = goal_distribution.get(home, {}).get('总', {})
    away_goal_total = goal_distribution.get(away, {}).get('总', {})
    home_goal_time = timing.get(home, {}).get('总', {})
    away_goal_time = timing.get(away, {}).get('总', {})
    kickoff_value = capture.get('event_time') or capture.get('kickoff')
    try:
        kickoff_date = datetime.fromisoformat(str(kickoff_value).replace('Z', '+00:00')).date()
    except (TypeError, ValueError):
        kickoff_date = None
    def rest_days(team):
        if kickoff_date is None: return None
        dates = []
        for match in recent:
            if team not in {match['home_team'], match['away_team']}: continue
            value = match['date']
            try:
                parts = value.split('-')
                date_text = ('20' + value) if len(parts) == 3 else str(kickoff_date.year) + '-' + value
                dates.append(datetime.strptime(date_text, '%Y-%m-%d').date())
            except ValueError:
                continue
        return (kickoff_date - max(dates)).days if dates else None
    result['availability']['rest_days'] = (rest_days(home) is not None and rest_days(away) is not None)
    home_cmp = comparison.get(home, {})
    away_cmp = comparison.get(away, {})
    result['feature_vector'] = {
        'home_season_avg_goals_for': num(home_season_goals.get('总', {}), 'avg_goals_for'),
        'home_season_avg_goals_against': num(home_season_goals.get('总', {}), 'avg_goals_against'),
        'away_season_avg_goals_for': num(away_season_goals.get('总', {}), 'avg_goals_for'),
        'away_season_avg_goals_against': num(away_season_goals.get('总', {}), 'avg_goals_against'),
        'home_venue_avg_goals_for': num(home_season_goals.get('主场', {}), 'avg_goals_for'),
        'home_venue_avg_goals_against': num(home_season_goals.get('主场', {}), 'avg_goals_against'),
        'away_venue_avg_goals_for': num(away_season_goals.get('客场', {}), 'avg_goals_for'),
        'away_venue_avg_goals_against': num(away_season_goals.get('客场', {}), 'avg_goals_against'),
        'home_overall_wins_pct': num(home_cmp, 'overall_wins_pct'),
        'home_overall_draws_pct': num(home_cmp, 'overall_draws_pct'),
        'home_overall_losses_pct': num(home_cmp, 'overall_losses_pct'),
        'away_overall_wins_pct': num(away_cmp, 'overall_wins_pct'),
        'away_overall_draws_pct': num(away_cmp, 'overall_draws_pct'),
        'away_overall_losses_pct': num(away_cmp, 'overall_losses_pct'),
        'home_same_venue_wins_pct': num(home_cmp, 'same_venue_wins_pct'),
        'away_same_venue_wins_pct': num(away_cmp, 'same_venue_wins_pct'),
        'home_avg_corners': num(home_cmp, 'overall_avg_corners'),
        'away_avg_corners': num(away_cmp, 'overall_avg_corners'),
        'home_avg_yellow_cards': num(home_cmp, 'overall_avg_yellow_cards'),
        'away_avg_yellow_cards': num(away_cmp, 'overall_avg_yellow_cards'),
        'home_goals_0_count': num(home_goal_total, '0'),
        'home_goals_1_count': num(home_goal_total, '1'),
        'home_goals_2_count': num(home_goal_total, '2'),
        'home_goals_3_count': num(home_goal_total, '3'),
        'home_goals_4plus_count': num(home_goal_total, '4+'),
        'home_first_half_goals': num(home_goal_total, '上半场'),
        'home_second_half_goals': num(home_goal_total, '下半场'),
        'away_goals_0_count': num(away_goal_total, '0'),
        'away_goals_1_count': num(away_goal_total, '1'),
        'away_goals_2_count': num(away_goal_total, '2'),
        'away_goals_3_count': num(away_goal_total, '3'),
        'away_goals_4plus_count': num(away_goal_total, '4+'),
        'away_first_half_goals': num(away_goal_total, '上半场'),
        'away_second_half_goals': num(away_goal_total, '下半场'),
        'home_goal_time_1_10': num(home_goal_time, '1-10'),
        'home_goal_time_81_90': num(home_goal_time, '81-90+'),
        'away_goal_time_1_10': num(away_goal_time, '1-10'),
        'away_goal_time_81_90': num(away_goal_time, '81-90+'),
        'home_rest_days': rest_days(home),
        'away_rest_days': rest_days(away),
        'home_league_points': num(home_full, 'points'),
        'away_league_points': num(away_full, 'points'),
        'league_points_gap': (num(home_full, 'points') - num(away_full, 'points')) if num(home_full, 'points') is not None and num(away_full, 'points') is not None else None,
        'home_league_rank': num(home_full, 'rank'),
        'away_league_rank': num(away_full, 'rank'),
        'home_home_goals_for': num(home_home, 'goals_for'),
        'home_home_goals_against': num(home_home, 'goals_against'),
        'away_away_goals_for': num(away_away, 'goals_for'),
        'away_away_goals_against': num(away_away, 'goals_against'),
        'h2h_home_wins': h2h_home_wins if h2h else None,
        'h2h_draws': h2h_draws if h2h else None,
        'h2h_away_wins': h2h_away_wins if h2h else None,
        'home_absence_count': sum(1 for x in absences if x['team'] == home) if absences else None,
        'away_absence_count': sum(1 for x in absences if x['team'] == away) if absences else None,
        'home_recent_points': result.get('recent_form', {}).get(home, {}).get('points'),
        'away_recent_points': result.get('recent_form', {}).get(away, {}).get('points'),
        'home_recent_goals_for': result.get('recent_form', {}).get(home, {}).get('goals_for'),
        'home_recent_goals_against': result.get('recent_form', {}).get(home, {}).get('goals_against'),
        'away_recent_goals_for': result.get('recent_form', {}).get(away, {}).get('goals_for'),
        'away_recent_goals_against': result.get('recent_form', {}).get(away, {}).get('goals_against'),
    }
    result['feature_policy'] = 'extracted_with_source_provenance; no narrative-generated values; missing fields remain missing'
    return result