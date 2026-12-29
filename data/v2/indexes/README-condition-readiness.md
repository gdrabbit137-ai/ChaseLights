# Condition Readiness Index

**Location**: `data/v2/indexes/condition-readiness.json`

## Purpose

This index tracks which opportunities have complete condition contracts (both REQUIRED and QUALITY conditions). It allows any AI agent or human to instantly identify gaps without scanning 887 individual opportunity files.

---

## Quick Start

### Generate the index
```bash
python data/v2/tools/build_condition_readiness_index.py
```

### Query the index
```bash
# Show summary + all genres
python data/v2/tools/query_condition_readiness.py

# Show only incomplete genres
python data/v2/tools/query_condition_readiness.py --incomplete-only

# Check specific genre (e.g., cloud_sea)
python data/v2/tools/query_condition_readiness.py --genre cloud_sea

# Check specific opportunity
python data/v2/tools/query_condition_readiness.py --opportunity tw-024-P07
```

---

## Index Schema

```json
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
```

---

## Definitions

- **REQUIRED conditions**: Must-pass gates for an opportunity to be "PLAYABLE"
- **QUALITY conditions**: Scoring conditions that determine "RECOMMEND" tier
- **Complete**: An opportunity with both REQUIRED and QUALITY conditions
- **Incomplete**: Missing QUALITY conditions (all opportunities have REQUIRED)

---

## Maintenance

**When to regenerate**:
- After adding/editing any `condition_contract` in an opportunity file
- Before assigning work to fill gaps
- As part of CI/CD validation (optional)

**Who uses this**:
- AI agents assigning condition authoring work
- Product manager tracking coverage
- RD agents checking which opportunities need QUALITY rules

---

## Current Status (as of 2026-12-28)

- **Total**: 887 opportunities
- **Complete**: 479 (54.0%)
- **Incomplete**: 408 (46.0%)

**Genres with 100% completion**:
- sunset (98/98)
- sunrise (59/59)
- waterfall (24/24)
- blue_tears (4/4)
- overcast_soft (3/3)

**Largest gaps**:
- overlook: 158 missing (1.9% complete)
- seasonal_plant: 36 missing (7.7% complete)
- city_night: 46 missing (16.4% complete)

See latest stats: `python data/v2/tools/query_condition_readiness.py`

---

## Related Files

- **Source data**: `data/v2/opportunities/*.json` (887 files)
- **Build tool**: `data/v2/tools/build_condition_readiness_index.py`
- **Query tool**: `data/v2/tools/query_condition_readiness.py`
- **This README**: `data/v2/indexes/README-condition-readiness.md`
