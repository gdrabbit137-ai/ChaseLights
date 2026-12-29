#!/usr/bin/env python3
"""Add QUALITY conditions to 12 incomplete reflection opportunities.

Strategy:
- Most: cloud_cover_total between [20, 60] (帶點雲的天空)
- Special cases handled individually
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPP_DIR = ROOT / "data/v2/opportunities"

TARGETS = [
    'tw-007-P02',  # 夜間光雕（特殊：REQUIRED已有雲量）
    'tw-007-P03',  # 白晝倒影
    'tw-018-P04',  # 白晝湖面
    'tw-054-P03',  # 白晝港池
    'tw-056-P03',  # 高山湖
    'tw-057-P03',  # 高山湖
    'tw-082-P10',  # 白晝湖面
    'tw-083-P01',  # 落羽松
    'tw-088-P04',  # 高山湖
    'tw-104-P03',  # 水杉林沼
    'tw-111-P02',  # 正午可拍（特殊）
    'us-012-P01',  # 清晨倒影（特殊）
]

# 標準 QUALITY 條件模板
STANDARD_QUALITY = {
    "role": "QUALITY",
    "domain": "WEATHER",
    "evaluation_mode": "GUIDANCE",
    "capability": "CONDITIONS",
    "metric": "cloud_cover_total",
    "operator": "between",
    "threshold": [20, 60],
    "unit": "%",
    "unknown_policy": "propagate_unknown",
    "model_binding": None,
    "validation_status": "provisional",
    "condition_tier": "MODIFIER",
    "threshold_source": "formula_derived",
    "calibration_status": "provisional",
    "rationale_i18n": {
        "zh-TW": "總雲量 20–60%（加分項）：雲與彩霞在鏡面裡的對稱構圖是倒影的加分主體；全晴只有山形、全陰無色彩。屬 MODIFIER——不單獨否決。",
        "en": "Total cloud 20-60% (advisory bonus): clouds and colored sky in the mirror provide the bonus subject for reflections; all-clear has only mountain shapes, overcast has no color. MODIFIER tier, never a lone veto.",
        "ja": "全雲量20-60%（加点項）：雲と彩空が鏡面に映る対称構図は反射の加点主題。快晴は山形のみ、曇天は色彩なし。MODIFIER——単独では否決しない。"
    }
}


def add_quality_condition(opp_id):
    """Add QUALITY condition to one opportunity."""
    opp_path = OPP_DIR / f"{opp_id}.json"
    
    with open(opp_path, encoding='utf-8') as f:
        opp = json.load(f)
    
    contract = opp['condition_contract']
    conditions = contract['conditions']
    
    # 檢查是否已有 QUALITY
    has_quality = any(c.get('role') == 'QUALITY' for c in conditions)
    if has_quality:
        print(f"⚠️  {opp_id}: Already has QUALITY, skipping")
        return False
    
    # 檢查是否 REQUIRED 已有 cloud_cover_total between（如 tw-007-P02）
    has_total_between_in_required = any(
        c.get('role') == 'REQUIRED' and 
        c.get('metric') == 'cloud_cover_total' and
        c.get('operator') == 'between'
        for c in conditions
    )
    
    if has_total_between_in_required:
        print(f"⚠️  {opp_id}: REQUIRED already has cloud_cover_total between, skipping (special case)")
        return False
    
    # 取得 claim ref
    claim_ref = conditions[0].get('claim_refs', [opp_id.replace('-', '-') + '-claim-01'])[0]
    
    # 生成 ID
    existing_ids = [c['id'] for c in conditions]
    nums = []
    for cid in existing_ids:
        parts = cid.split('-')
        if len(parts) >= 5:
            last = parts[-1]
            numeric = ''.join(filter(str.isdigit, last))
            if numeric:
                nums.append(int(numeric))
    next_num = max(nums) + 1 if nums else 1
    
    # 建立條件
    new_cond = STANDARD_QUALITY.copy()
    new_cond['id'] = f"C-{opp_id}-Q{next_num}"
    new_cond['claim_refs'] = [claim_ref]
    
    conditions.append(new_cond)
    
    # 寫回
    with open(opp_path, 'w', encoding='utf-8') as f:
        json.dump(opp, f, ensure_ascii=False, indent=2)
    
    print(f"✅ {opp_id}: Added QUALITY condition")
    print(f"   - {new_cond['id']}")
    
    return True


def main():
    print(f"Adding QUALITY conditions to {len(TARGETS)} reflection opportunities...\n")
    
    success_count = 0
    skipped_count = 0
    
    for opp_id in TARGETS:
        result = add_quality_condition(opp_id)
        if result:
            success_count += 1
        else:
            skipped_count += 1
        print()
    
    print(f"{'='*80}")
    print(f"✅ Added: {success_count}")
    print(f"⚠️  Skipped: {skipped_count} (need manual review)")
    print(f"\nNext steps:")
    print(f"  1. Regenerate index: python data/v2/tools/build_condition_readiness_index.py")
    print(f"  2. Review skipped: tw-007-P02 (night illumination)")
    print(f"  3. Check special cases: tw-111-P02, us-012-P01")
    
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
