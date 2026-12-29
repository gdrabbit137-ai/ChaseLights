#!/usr/bin/env python3
"""Add QUALITY conditions to 6 incomplete cloud_sea opportunities.

Target opportunities:
- tw-024-P02 (祝山日出雲海)
- tw-047-P01 (喜多麗秋冬雲海)
- tw-049-P03 (桃山雲海)
- tw-082-P09 (鯉魚潭湖岸薄霧、低雲與山影氛圍)
- tw-086-P01 (八里崁頭里・淡江大橋觀景點：霧中淡江大橋（霧景）)
- tw-087-P02 (雲海面與稜線白晝交界)

Adds 2 QUALITY conditions to each:
1. temperature_delta_850_925_c >= 0.0 (逆溫封蓋)
2. wind_speed_850hpa < 12.0 (邊界層微風)
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPP_DIR = ROOT / "data/v2/opportunities"

TARGETS = [
    'tw-024-P02',
    'tw-047-P01', 
    'tw-049-P03',
    'tw-082-P09',
    'tw-086-P01',
    'tw-087-P02'
]

# QUALITY condition templates (based on jp-037-P01)
QUALITY_TEMPLATES = [
    {
        "role": "QUALITY",
        "domain": "WEATHER",
        "evaluation_mode": "GUIDANCE",
        "capability": "CONDITIONS",
        "metric": "temperature_delta_850_925_c",
        "operator": "gte",
        "threshold": 0.0,
        "unit": "°C",
        "unknown_policy": "propagate_unknown",
        "model_binding": None,
        "validation_status": "provisional",
        "condition_tier": "MODIFIER",
        "threshold_source": "formula_derived",
        "calibration_status": "provisional",
        "rationale_i18n": {
            "zh-TW": "逆溫封蓋：上層不比下層冷（Δ≥0 °C）即視為蓋子存在——等溫或弱逆溫已足以把水氣壓在下方，門檻由 ≥2.0 °C 放寬以降低漏報。屬加分項，不否決。氣壓層依景點高度綁定；缺欄位時誠實 not_evaluatable。",
            "en": "Inversion lid: as soon as the upper level is not colder than the lower one (delta >= 0 C) a lid exists - isothermal or weakly inverted air already traps moisture below; the threshold was relaxed from 2.0 C to cut false negatives. Advisory bonus, never a veto. Pressure levels are bound to the spot elevation; missing columns stay honestly not_evaluatable.",
            "ja": "逆転層の蓋：上位面が下位面より寒くなければ（Δ≥0 ℃）蓋があるとみなす——等温や弱い逆転でも下の湿気を押さえるには十分で、誤否定を減らすため閾値を2.0 ℃から緩和。加点項であり単独では否決しない。気圧面は地点の標高に応じて選定し、欠損時は正直にnot_evaluatable。"
        }
    },
    {
        "role": "QUALITY",
        "domain": "WEATHER",
        "evaluation_mode": "GUIDANCE",
        "capability": "CONDITIONS",
        "metric": "wind_speed_850hpa",
        "operator": "lt",
        "threshold": 12.0,
        "unit": "m/s",
        "unknown_policy": "propagate_unknown",
        "model_binding": None,
        "validation_status": "provisional",
        "condition_tier": "MODIFIER",
        "threshold_source": "formula_derived",
        "calibration_status": "provisional",
        "rationale_i18n": {
            "zh-TW": "邊界層微風（<12 m/s）有利雲海存續：風是雲海的侵蝕媒介，強風時此加分項不成立（修正項，不單獨否決）。氣壓層依景點高度綁定；地表 10 m 風不使用（三腳架作業屬攝影師判斷）。",
            "en": "Light boundary-layer wind (<12 m/s) favours persistence: wind erodes a sea of clouds, so in strong wind this bonus does not apply (advisory, never a lone veto). The pressure level is bound to the spot elevation; surface 10 m wind is excluded - tripod handling is the photographer own call.",
            "ja": "境界層の微風（<12 m/s）は雲海の維持に有利：風は雲海を侵食するため、強風時はこの加点は成立しない（参考項、単独では否決しない）。気圧面は地点標高に応じて選定。地上10m風は使用しない（三脚対応は撮影者の裁量）。"
        }
    }
]


def generate_condition_id(opp_id, existing_ids, metric_suffix):
    """Generate next available condition ID."""
    # Extract numeric IDs
    nums = []
    for cond_id in existing_ids:
        # Try to extract number from patterns like C-tw-024-P02-01, C-tw-024-P02-Q1
        parts = cond_id.split('-')
        if len(parts) >= 5:
            last_part = parts[-1]
            # Remove non-numeric prefix
            numeric = ''.join(filter(str.isdigit, last_part))
            if numeric:
                nums.append(int(numeric))
    
    # Next number
    next_num = max(nums) + 1 if nums else 1
    
    return f"C-{opp_id}-Q{next_num}"


def add_quality_conditions(opp_id):
    """Add QUALITY conditions to one opportunity."""
    opp_path = OPP_DIR / f"{opp_id}.json"
    
    with open(opp_path, encoding='utf-8') as f:
        opp = json.load(f)
    
    contract = opp['condition_contract']
    conditions = contract['conditions']
    
    # Check if already has QUALITY
    has_quality = any(c.get('role') == 'QUALITY' for c in conditions)
    if has_quality:
        print(f"⚠️  {opp_id}: Already has QUALITY conditions, skipping")
        return False
    
    # Get claim ref from first condition
    claim_ref = conditions[0].get('claim_refs', [opp_id.replace('-', '-') + '-claim-01'])[0]
    
    # Get existing IDs
    existing_ids = [c['id'] for c in conditions]
    
    # Add QUALITY conditions
    added = []
    for i, template in enumerate(QUALITY_TEMPLATES, 1):
        new_cond = template.copy()
        new_cond['id'] = generate_condition_id(opp_id, existing_ids, f"Q{i}")
        new_cond['claim_refs'] = [claim_ref]
        
        conditions.append(new_cond)
        added.append(new_cond['id'])
        existing_ids.append(new_cond['id'])
    
    # Write back
    with open(opp_path, 'w', encoding='utf-8') as f:
        json.dump(opp, f, ensure_ascii=False, indent=2)
    
    print(f"✅ {opp_id}: Added {len(added)} QUALITY conditions")
    for cond_id in added:
        print(f"   - {cond_id}")
    
    return True


def main():
    print(f"Adding QUALITY conditions to {len(TARGETS)} cloud_sea opportunities...\n")
    
    success_count = 0
    for opp_id in TARGETS:
        if add_quality_conditions(opp_id):
            success_count += 1
        print()
    
    print(f"{'='*80}")
    print(f"✅ Added QUALITY conditions to {success_count}/{len(TARGETS)} opportunities")
    print(f"\nNext steps:")
    print(f"  1. Regenerate index: python data/v2/tools/build_condition_readiness_index.py")
    print(f"  2. Verify: python data/v2/tools/query_condition_readiness.py --genre cloud_sea")
    print(f"  3. Run tests (if any)")
    
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
