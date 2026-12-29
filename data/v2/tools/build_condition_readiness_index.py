#!/usr/bin/env python3
"""Build condition-readiness index for all opportunities.

Scans every opportunity.json and reports which ones have complete condition
contracts (REQUIRED + QUALITY conditions). Output: a single JSON index
showing per-opportunity and per-genre_template readiness, so any AI agent
can instantly find gaps without re-scanning 887 files.

Output: data/v2/indexes/condition-readiness.json

Schema:
{
  "generated_at": "ISO timestamp",
  "schema_version": "1.0.0",
  "summary": {
    "total_opportunities": N,
    "complete_count": N,
    "incomplete_count": N,
    "complete_percentage": float
  },
  "by_genre": {
    "<genre_template>": {
      "total": N,
      "complete": N,
      "incomplete": N,
      "complete_percentage": float,
      "incomplete_opportunities": ["id1", "id2", ...]
    }
  },
  "opportunities": {
    "<opportunity_id>": {
      "genre_template": "...",
      "place_id": "...",
      "has_required": bool,
      "has_quality": bool,
      "is_complete": bool,
      "required_count": N,
      "quality_count": N,
      "condition_count": N
    }
  }
}

Usage:
  python build_condition_readiness_index.py
  python build_condition_readiness_index.py --output custom-path.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[3]
OPP_DIR = ROOT / "data/v2/opportunities"
INDEX_PATH = ROOT / "data/v2/indexes/condition-readiness.json"


def scan_opportunities():
    """Scan all opportunities and return readiness data."""
    opportunities = {}
    genre_stats = defaultdict(lambda: {
        'total': 0,
        'complete': 0,
        'incomplete': 0,
        'incomplete_opportunities': []
    })
    
    for json_file in sorted(OPP_DIR.glob("*.json")):
        with open(json_file, encoding='utf-8') as f:
            opp = json.load(f)
        
        opp_id = opp.get('opportunity_id')
        place_id = opp.get('place_id')
        contract = opp.get('condition_contract', {})
        genre = contract.get('genre_template')
        conditions = contract.get('conditions', [])
        
        # Count condition roles
        required_conditions = [c for c in conditions if c.get('role') == 'REQUIRED']
        quality_conditions = [c for c in conditions if c.get('role') == 'QUALITY']
        
        has_required = len(required_conditions) > 0
        has_quality = len(quality_conditions) > 0
        is_complete = has_required and has_quality
        
        # Store per-opportunity data
        opportunities[opp_id] = {
            'genre_template': genre,
            'place_id': place_id,
            'has_required': has_required,
            'has_quality': has_quality,
            'is_complete': is_complete,
            'required_count': len(required_conditions),
            'quality_count': len(quality_conditions),
            'condition_count': len(conditions)
        }
        
        # Update genre stats
        if genre:
            genre_stats[genre]['total'] += 1
            if is_complete:
                genre_stats[genre]['complete'] += 1
            else:
                genre_stats[genre]['incomplete'] += 1
                genre_stats[genre]['incomplete_opportunities'].append(opp_id)
    
    return opportunities, dict(genre_stats)


def compute_summary(opportunities):
    """Compute overall summary stats."""
    total = len(opportunities)
    complete = sum(1 for o in opportunities.values() if o['is_complete'])
    incomplete = total - complete
    percentage = (complete / total * 100) if total > 0 else 0.0
    
    return {
        'total_opportunities': total,
        'complete_count': complete,
        'incomplete_count': incomplete,
        'complete_percentage': round(percentage, 2)
    }


def compute_genre_percentages(by_genre):
    """Add percentage to each genre."""
    for genre, stats in by_genre.items():
        total = stats['total']
        complete = stats['complete']
        percentage = (complete / total * 100) if total > 0 else 0.0
        stats['complete_percentage'] = round(percentage, 2)
    return by_genre


def build_index():
    """Build the full index."""
    print(f"Scanning {OPP_DIR}...")
    opportunities, by_genre = scan_opportunities()
    
    summary = compute_summary(opportunities)
    by_genre = compute_genre_percentages(by_genre)
    
    index = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'schema_version': '1.0.0',
        'summary': summary,
        'by_genre': by_genre,
        'opportunities': opportunities
    }
    
    print(f"✅ Scanned {summary['total_opportunities']} opportunities")
    print(f"   Complete: {summary['complete_count']} ({summary['complete_percentage']}%)")
    print(f"   Incomplete: {summary['incomplete_count']}")
    print(f"   Genres: {len(by_genre)}")
    
    return index


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--output', type=Path, default=INDEX_PATH,
                    help=f'Output path (default: {INDEX_PATH.relative_to(ROOT)})')
    args = ap.parse_args()
    
    index = build_index()
    
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    
    print(f"\n📄 Index written to: {args.output.relative_to(ROOT)}")
    print(f"   Size: {args.output.stat().st_size:,} bytes")
    
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
