#!/usr/bin/env python3
"""Quick query tool for condition readiness index.

Usage examples:
  # Show overall summary
  python query_condition_readiness.py

  # Show specific genre stats
  python query_condition_readiness.py --genre cloud_sea

  # List all incomplete genres
  python query_condition_readiness.py --incomplete-only

  # Show specific opportunity status
  python query_condition_readiness.py --opportunity tw-024-P07
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
INDEX_PATH = ROOT / "data/v2/indexes/condition-readiness.json"


def load_index():
    """Load the readiness index."""
    if not INDEX_PATH.exists():
        print(f"❌ Index not found: {INDEX_PATH.relative_to(ROOT)}")
        print(f"   Run: python data/v2/tools/build_condition_readiness_index.py")
        return None
    
    with open(INDEX_PATH, encoding='utf-8') as f:
        return json.load(f)


def show_summary(index):
    """Show overall summary."""
    summary = index['summary']
    print("=" * 80)
    print("ChaseLights Condition Readiness Summary")
    print("=" * 80)
    print(f"Generated: {index['generated_at']}")
    print(f"\nTotal opportunities: {summary['total_opportunities']}")
    print(f"  ✅ Complete (R+Q):  {summary['complete_count']:4d} ({summary['complete_percentage']:5.1f}%)")
    print(f"  ❌ Incomplete:      {summary['incomplete_count']:4d}")
    print(f"\nGenres: {len(index['by_genre'])}")


def show_genre_stats(index, genre=None, incomplete_only=False):
    """Show per-genre statistics."""
    by_genre = index['by_genre']
    
    if genre:
        # Show specific genre
        if genre not in by_genre:
            print(f"❌ Genre '{genre}' not found.")
            print(f"   Available: {', '.join(sorted(by_genre.keys()))}")
            return
        
        stats = by_genre[genre]
        print(f"\n{'=' * 80}")
        print(f"Genre: {genre}")
        print("=" * 80)
        print(f"Total: {stats['total']}")
        print(f"  ✅ Complete: {stats['complete']:3d} ({stats['complete_percentage']:5.1f}%)")
        print(f"  ❌ Incomplete: {stats['incomplete']:3d}")
        
        if stats['incomplete'] > 0:
            print(f"\nIncomplete opportunities ({len(stats['incomplete_opportunities'])}):")
            for opp_id in stats['incomplete_opportunities']:
                print(f"  • {opp_id}")
    else:
        # Show all genres
        print(f"\n{'=' * 80}")
        print("By Genre:")
        print("=" * 80)
        print(f"{'Genre':30s} {'Total':>6s} {'Complete':>8s} {'%':>6s} Status")
        print("-" * 80)
        
        genres = sorted(by_genre.items(), 
                       key=lambda x: (x[1]['complete_percentage'], x[0]))
        
        for genre_name, stats in genres:
            pct = stats['complete_percentage']
            
            if incomplete_only and pct == 100:
                continue
            
            if pct == 100:
                status = "✅"
            elif pct == 0:
                status = "❌"
            else:
                status = "⚠️ "
            
            print(f"{genre_name:30s} {stats['total']:6d} "
                  f"{stats['complete']:3d}/{stats['incomplete']:3d} "
                  f"{pct:5.1f}% {status}")


def show_opportunity(index, opp_id):
    """Show specific opportunity status."""
    opps = index['opportunities']
    
    if opp_id not in opps:
        print(f"❌ Opportunity '{opp_id}' not found.")
        return
    
    opp = opps[opp_id]
    status_icon = "✅" if opp['is_complete'] else "❌"
    
    print(f"\n{'=' * 80}")
    print(f"Opportunity: {opp_id} {status_icon}")
    print("=" * 80)
    print(f"Genre:         {opp['genre_template']}")
    print(f"Place:         {opp['place_id']}")
    print(f"Status:        {'Complete' if opp['is_complete'] else 'INCOMPLETE'}")
    print(f"\nConditions:")
    print(f"  REQUIRED:    {opp['required_count']:3d} {'✅' if opp['has_required'] else '❌'}")
    print(f"  QUALITY:     {opp['quality_count']:3d} {'✅' if opp['has_quality'] else '❌'}")
    print(f"  Total:       {opp['condition_count']:3d}")
    
    if not opp['is_complete']:
        print(f"\n⚠️  Missing: {'REQUIRED conditions' if not opp['has_required'] else 'QUALITY conditions'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--genre', help='Show specific genre stats')
    ap.add_argument('--opportunity', help='Show specific opportunity status')
    ap.add_argument('--incomplete-only', action='store_true',
                    help='Only show incomplete genres')
    args = ap.parse_args()
    
    index = load_index()
    if not index:
        return 1
    
    if args.opportunity:
        show_opportunity(index, args.opportunity)
    elif args.genre:
        show_summary(index)
        show_genre_stats(index, genre=args.genre)
    else:
        show_summary(index)
        show_genre_stats(index, incomplete_only=args.incomplete_only)
    
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
