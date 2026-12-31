"""Audit the real archived request corpus for extractable Titan007 page context."""
from __future__ import annotations
import argparse
import json
from collections import Counter
from pathlib import Path
from SHARED.run_prediction_request import resolve_page_context_capture
from SHARED.titan007_football_context_parser import parse_titan007_football_context

def build_audit(root: Path) -> dict:
    request_dir = root / 'requests' / 'predictions'
    files = sorted(request_dir.glob('FOOTBALL*.json'))
    parsed, rejected = [], []
    for path in files:
        try:
            request = json.loads(path.read_text(encoding='utf-8'))
            # Same resolution rule as the live prediction runner.
            capture = resolve_page_context_capture('FOOTBALL', request, request.get('page_capture'))
            if not isinstance(capture, dict) or not isinstance(capture.get('raw_excerpt'), str):
                rejected.append({'file': str(path.relative_to(root)), 'reason': 'NO_RAW_PAGE_CAPTURE'})
                continue
            if not isinstance(capture, dict):
                rejected.append({'file': str(path.relative_to(root)), 'reason': 'NO_RAW_PAGE_CAPTURE'})
                continue
            context = parse_titan007_football_context(capture)
            parsed.append({
                'file': str(path.relative_to(root)),
                'event_id': request.get('event_id') or capture.get('event_id'),
                'home_team': request.get('home_team') or capture.get('home_team'),
                'away_team': request.get('away_team') or capture.get('away_team'),
                'kickoff': request.get('kickoff') or capture.get('event_time'),
                'captured_at': capture.get('captured_at'),
                'availability': context.get('availability', {}),
                'feature_vector': context.get('feature_vector', {}),
            })
        except Exception as exc:
            rejected.append({'file': str(path.relative_to(root)), 'reason': f'{type(exc).__name__}: {exc}'})
    # Multiple retries/revisions of one event are common. Keep the richest
    # capture per event for coverage rates; do not count duplicates as samples.
    grouped = {}
    duplicate_counts = Counter()
    for row in parsed:
        key = str(row.get('event_id') or row['file'])
        duplicate_counts[key] += 1
        feature_count = sum(1 for v in row['feature_vector'].values()
                            if isinstance(v,(int,float)) and not isinstance(v,bool))
        score = (sum(1 for v in row['availability'].values() if v is True),
                 feature_count, str(row.get('captured_at') or ''))
        if key not in grouped or score > grouped[key][0]:
            grouped[key] = (score, row)
    unique_rows = [value[1] for value in grouped.values()]
    availability_counts = Counter()
    feature_counts = Counter()
    for row in unique_rows:
        availability_counts.update(k for k,v in row['availability'].items() if v is True)
        feature_counts.update(k for k,v in row['feature_vector'].items() if isinstance(v,(int,float)) and not isinstance(v,bool))
    total = len(unique_rows)
    return {
        'status': 'PAGE_CONTEXT_AUDIT_COMPLETE',
        'request_files_scanned': len(files),
        'page_captures_parsed': len(parsed),
        'deduplicated_fixtures': total,
        'duplicate_request_records': len(parsed) - total,
        'rejected_or_missing': len(rejected),
        'unique_event_ids': len({x['event_id'] for x in unique_rows if x['event_id']}),
        'availability_counts': dict(availability_counts),
        'availability_rates': {k: round(v/total,4) for k,v in availability_counts.items()} if total else {},
        'numeric_feature_non_null_counts': dict(feature_counts),
        'numeric_feature_coverage_rates': {k: round(v/total,4) for k,v in feature_counts.items()} if total else {},
        'fixtures': unique_rows,
        'rejected': rejected,
        'model_effect_policy': 'context is archived as model input; probability effects remain disabled until chronological validation',
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--report', type=Path, default=None)
    args = parser.parse_args()
    report = build_audit(args.root)
    output = args.report or (args.root / 'reports' / 'research' / 'FOOTBALL_PAGE_CONTEXT_AUDIT.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in {'fixtures','rejected'}}, ensure_ascii=False, indent=2))
    if report['page_captures_parsed'] == 0:
        raise SystemExit('No parseable football page captures found')

if __name__ == '__main__':
    main()