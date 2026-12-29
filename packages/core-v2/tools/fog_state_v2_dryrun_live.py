#!/usr/bin/env python3
"""CL-DATA-73-v2: fog_state_v2 dry-run with real 168h forecast data.

Fetches real Open-Meteo forecast, compares legacy fog_states() vs new fog_state_v2(),
and outputs detailed diagnostic statistics.

Usage:
    python packages/core-v2/tools/fog_state_v2_dryrun_live.py \\
        --forecast-hours 168 \\
        --out fog_v2_dryrun_$(date +%Y%m%d_%H%M).json
"""
import argparse
import json
import sys
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime, timedelta, timezone
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'packages' / 'core-v2' / 'tools'))

# Import evaluation engine functions
from evaluate_batch import (
    fog_states,
    fog_state_v2,
    FOG_TYPE_ROUTING,
    _cell_value
)

# 17 misty opportunities
MISTY_OPPS = list(FOG_TYPE_ROUTING.keys())


def load_opportunities():
    """Load 17 misty opportunity definitions with coordinates and altitude."""
    opps = {}
    opp_dir = ROOT / 'data' / 'v2' / 'opportunities'
    
    for opp_id in MISTY_OPPS:
        opp_path = opp_dir / f'{opp_id}.json'
        if not opp_path.exists():
            print(f'⚠️  Missing: {opp_id}', file=sys.stderr)
            continue
        
        with open(opp_path, encoding='utf-8') as f:
            opp = json.load(f)
        
        # Extract camera context
        cam_ctx = opp['camera_contexts'][0]
        coords = cam_ctx['geometry']['geojson']['coordinates']
        altitude_m = cam_ctx.get('altitude_m')
        
        opps[opp_id] = {
            'name': opp['name_i18n']['zh-TW'],
            'latitude': coords[1],
            'longitude': coords[0],
            'altitude_m': altitude_m,
            'fog_type': FOG_TYPE_ROUTING.get(opp_id, 'unknown')
        }
    
    return opps


def fetch_open_meteo_forecast(lat, lon, forecast_hours=168, past_days=2):
    """Fetch Open-Meteo forecast data for one location.
    
    Args:
        lat, lon: location
        forecast_hours: forecast horizon (default 168 = 7 days)
        past_days: historical hours to fetch (for temp_range / precip_48h calculation)
    
    Returns: dict with 'hourly' key containing time-series data
    """
    # Open-Meteo API endpoint
    base_url = 'https://api.open-meteo.com/v1/forecast'
    
    # Calculate forecast_days (168h = 7 days, but API uses days)
    forecast_days = (forecast_hours + 23) // 24  # Round up
    
    # Hourly variables needed
    hourly_vars = [
        'temperature_2m',
        'relative_humidity_2m',
        'dew_point_2m',
        'precipitation',
        'cloud_cover',
        'cloud_cover_low',
        'cloud_cover_mid',
        'cloud_cover_high',
        'visibility',
        'wind_speed_10m',
        'wind_direction_10m',
    ]
    
    # Pressure-level variables for RH interpolation (CL-DATA-73-v2 #2)
    pressure_levels = ['1000hPa', '925hPa', '850hPa', '700hPa', '500hPa']
    for level in pressure_levels:
        hourly_vars.append(f'geopotential_height_{level}')
        hourly_vars.append(f'relative_humidity_{level}')
    
    params = {
        'latitude': lat,
        'longitude': lon,
        'hourly': ','.join(hourly_vars),
        'forecast_days': forecast_days,
        'past_days': past_days,  # Include past days for prev_day_data calculation
        'timezone': 'UTC'
    }
    
    url = f'{base_url}?{urllib.parse.urlencode(params)}'
    
    print(f'  Fetching: {lat:.4f}, {lon:.4f} ({forecast_days}d + {past_days}d past)', end='... ')
    
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'ChaseLights/fog_v2_dryrun'})
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode())
        
        print('✓')
        return data
    
    except Exception as e:
        print(f'✗ {e}')
        return None


def interpolate_rh_at_altitude(altitude_m, hourly, hour_index):
    """Interpolate relative humidity at viewpoint altitude using pressure-level data.
    
    Args:
        altitude_m: viewpoint elevation in meters
        hourly: Open-Meteo hourly dict (with pressure-level data)
        hour_index: index of current hour in hourly arrays
    
    Returns: float (RH% at altitude_m), or None if interpolation fails
    
    Implementation (CL-DATA-73-v2 #2):
    - Linear interpolation between two pressure levels that bracket altitude_m
    - Pressure levels: 1000hPa (~110m), 925hPa (~760m), 850hPa (~1450m), 
                       700hPa (~3000m), 500hPa (~5570m)
    - Fallback to RH_2m if altitude_m < lowest level or data missing
    """
    if altitude_m is None:
        return None
    
    # Pressure levels in descending altitude order
    levels = ['1000hPa', '925hPa', '850hPa', '700hPa', '500hPa']
    
    # Extract geopotential heights and RH for all levels at this hour
    heights = []
    rh_values = []
    
    for level in levels:
        h_key = f'geopotential_height_{level}'
        rh_key = f'relative_humidity_{level}'
        
        h_data = hourly.get(h_key, [])
        rh_data = hourly.get(rh_key, [])
        
        if hour_index < len(h_data) and hour_index < len(rh_data):
            h = h_data[hour_index]
            rh = rh_data[hour_index]
            
            if h is not None and rh is not None:
                heights.append(h)
                rh_values.append(rh)
        else:
            # Data missing for this level
            heights.append(None)
            rh_values.append(None)
    
    # Remove None entries
    valid_data = [(h, rh) for h, rh in zip(heights, rh_values) if h is not None and rh is not None]
    
    if len(valid_data) < 2:
        # Not enough data for interpolation
        return None
    
    # Sort by height (ascending)
    valid_data.sort(key=lambda x: x[0])
    
    heights_sorted = [d[0] for d in valid_data]
    rh_sorted = [d[1] for d in valid_data]
    
    # Check if altitude_m is below lowest level
    if altitude_m < heights_sorted[0]:
        # Use ground-level RH_2m
        rh_2m_data = hourly.get('relative_humidity_2m', [])
        if hour_index < len(rh_2m_data) and rh_2m_data[hour_index] is not None:
            return rh_2m_data[hour_index]
        return None
    
    # Check if altitude_m is above highest level
    if altitude_m > heights_sorted[-1]:
        # Use highest level RH
        return rh_sorted[-1]
    
    # Find bracketing levels
    for i in range(len(heights_sorted) - 1):
        h_lower = heights_sorted[i]
        h_upper = heights_sorted[i + 1]
        
        if h_lower <= altitude_m <= h_upper:
            rh_lower = rh_sorted[i]
            rh_upper = rh_sorted[i + 1]
            
            # Linear interpolation
            if h_upper == h_lower:
                # Avoid division by zero
                rh_interpolated = rh_lower
            else:
                weight = (altitude_m - h_lower) / (h_upper - h_lower)
                rh_interpolated = rh_lower + weight * (rh_upper - rh_lower)
            
            return rh_interpolated
    
    # Should not reach here, but fallback to None
    return None


def build_hour_rows(open_meteo_data, start_offset_hours=48):
    """Convert Open-Meteo hourly data to hour_row format used by evaluate_batch.py.
    
    Args:
        open_meteo_data: dict from Open-Meteo API
        start_offset_hours: skip first N hours (past_days history) to align with forecast start
    
    Returns: list of hour_row dicts with 'values' key
    """
    hourly = open_meteo_data.get('hourly', {})
    times = hourly.get('time', [])
    
    if not times:
        return []
    
    # Build hour rows
    hour_rows = []
    
    for i in range(start_offset_hours, len(times)):
        values = {}
        
        # Map Open-Meteo keys to evaluate_batch.py cell format
        for key in ['temperature_2m', 'relative_humidity_2m', 'dew_point_2m',
                    'precipitation', 'cloud_cover', 'cloud_cover_low',
                    'cloud_cover_mid', 'cloud_cover_high', 'visibility',
                    'wind_speed_10m', 'wind_direction_10m']:
            
            raw_value = hourly.get(key, [])[i] if i < len(hourly.get(key, [])) else None
            
            # Convert to cell format
            if raw_value is not None:
                # NOTE: Open-Meteo visibility is already in meters, but evaluate_batch expects km
                # Convert visibility from meters to km
                if key == 'visibility' and raw_value is not None:
                    raw_value = raw_value / 1000.0  # m → km
                
                values[key] = {
                    'state': 'AVAILABLE',
                    'value': raw_value
                }
            else:
                values[key] = {
                    'state': 'UNKNOWN',
                    'value': None
                }
        
        hour_rows.append({
            'time': times[i],
            'values': values
        })
    
    return hour_rows


def compute_prev_day_data(open_meteo_data, current_hour_index):
    """Compute prev_day_data for radiation fog scoring (CL-DATA-73-v2 #4).
    
    Fixed calculation aligned with v5.3 spec (not sliding window):
    
    Args:
        open_meteo_data: dict from Open-Meteo API (includes past_days history)
        current_hour_index: index of current hour in hourly array (includes past offset)
    
    Returns: dict with keys:
        - temp_range: 前一日（D-1）白天 06-18 最高溫 − 當日（D）清晨 00-06 最低溫
        - cloud_night_avg: 當日（D）00-06 平均總雲量
        - precip_48h: 前 48h 累積降水
    """
    hourly = open_meteo_data.get('hourly', {})
    times = hourly.get('time', [])
    
    if current_hour_index >= len(times):
        # Out of bounds, return default
        return {
            'temp_range': 0.0,
            'cloud_night_avg': 100.0,
            'precip_48h': 0.0
        }
    
    from datetime import datetime, timedelta
    
    # Parse current hour time (ISO 8601, e.g. "2026-12-30T12:00")
    current_time_str = times[current_hour_index]
    current_dt = datetime.fromisoformat(current_time_str.replace('Z', '+00:00'))
    
    # === temp_range: 前一日白天最高溫 - 當日清晨最低溫 ===
    # 當日 00:00 (midnight)
    today_midnight = current_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    
    # 前一日 06:00-18:00 (白天)
    prev_day_daytime_start = today_midnight - timedelta(hours=18)  # 前日 06:00
    prev_day_daytime_end = today_midnight - timedelta(hours=6)     # 前日 18:00
    
    # 當日 00:00-06:00 (清晨)
    morning_start = today_midnight
    morning_end = today_midnight + timedelta(hours=6)
    
    # Find indices for prev_day daytime (06-18)
    temps = hourly.get('temperature_2m', [])
    prev_day_daytime_temps = []
    morning_temps = []
    
    for idx, t_str in enumerate(times):
        t_dt = datetime.fromisoformat(t_str.replace('Z', '+00:00'))
        
        if prev_day_daytime_start <= t_dt < prev_day_daytime_end:
            if idx < len(temps) and temps[idx] is not None:
                prev_day_daytime_temps.append(temps[idx])
        
        if morning_start <= t_dt < morning_end:
            if idx < len(temps) and temps[idx] is not None:
                morning_temps.append(temps[idx])
    
    temp_range = 0.0
    if prev_day_daytime_temps and morning_temps:
        temp_max_prev_day = max(prev_day_daytime_temps)
        temp_min_morning = min(morning_temps)
        temp_range = temp_max_prev_day - temp_min_morning
    
    # === cloud_night_avg: 當日 00-06 平均總雲量 ===
    clouds = hourly.get('cloud_cover', [])
    morning_clouds = []
    
    for idx, t_str in enumerate(times):
        t_dt = datetime.fromisoformat(t_str.replace('Z', '+00:00'))
        
        if morning_start <= t_dt < morning_end:
            if idx < len(clouds) and clouds[idx] is not None:
                morning_clouds.append(clouds[idx])
    
    cloud_night_avg = sum(morning_clouds) / len(morning_clouds) if morning_clouds else 100.0
    
    # === precip_48h: 前 48h 累積降水 ===
    precips = hourly.get('precipitation', [])
    precip_48h_start = current_hour_index - 48
    precip_48h_vals = []
    
    for idx in range(max(0, precip_48h_start), current_hour_index):
        if idx < len(precips) and precips[idx] is not None:
            precip_48h_vals.append(precips[idx])
    
    precip_48h = sum(precip_48h_vals) if precip_48h_vals else 0.0
    
    return {
        'temp_range': temp_range,
        'cloud_night_avg': cloud_night_avg,
        'precip_48h': precip_48h
    }


def compare_fog_states(opp_id, altitude_m, hour_rows, open_meteo_data, start_offset=48):
    """Compare legacy fog_states() vs new fog_state_v2() for one opportunity.
    
    Returns: dict with comparison statistics
    """
    # Legacy fog_states
    legacy_states = fog_states(hour_rows)
    
    # New fog_state_v2 (need to call per hour)
    v2_results = []
    hourly = open_meteo_data.get('hourly', {})
    
    for i, hour_row in enumerate(hour_rows):
        values = hour_row.get('values', {})
        
        # CL-DATA-73-v2 #2: Compute rh_at_altitude and inject into values
        if altitude_m is not None and altitude_m > 0:
            rh_at_alt = interpolate_rh_at_altitude(altitude_m, hourly, start_offset + i)
            if rh_at_alt is not None:
                # Inject as a special cell for evaluate_batch to read
                values['rh_at_altitude'] = {
                    'state': 'AVAILABLE',
                    'value': rh_at_alt,
                    'diagnostic': {'altitude_m': altitude_m, 'method': 'pressure_level_interpolation'}
                }
        
        # Compute prev_day_data for this hour
        prev_day_data = compute_prev_day_data(open_meteo_data, start_offset + i)
        
        result = fog_state_v2(opp_id, altitude_m, values, prev_day_data)
        v2_results.append(result)
    
    # Compare
    stats = {
        'total_hours': len(hour_rows),
        'legacy_fog': 0,
        'legacy_forming': 0,
        'legacy_not_forming': 0,
        'legacy_no_fog': 0,
        'legacy_unknown': 0,
        'v2_pass': 0,
        'v2_fail': 0,
        'v2_pending': 0,
        'v2_unknown': 0,
        'white_wall_count': 0,
        'vis_zero_count': 0,
        'vis_rh_conflict_count': 0,
        'vis_cloud_conflict_count': 0,
        'cloud_only_pass_count': 0,
        'radiation_4of5_count': 0,
        'radiation_5of5_count': 0,
        'fog_density_optimal_count': 0,  # CL-DATA-73-v2 #6: 0.1-0.35km (100-350m)
        'differences': [],
        'white_wall_samples': [],
        'conflict_samples': [],
        'cloud_only_samples': [],
        'radiation_samples': []
    }
    
    for i, (legacy_cell, v2_result) in enumerate(zip(legacy_states, v2_results)):
        hour_row = hour_rows[i]
        time_str = hour_row.get('time', 'unknown')
        vis = _cell_value(hour_row.get('values', {}), 'visibility')
        
        # Legacy
        legacy_state = legacy_cell.get('state')
        legacy_value = legacy_cell.get('value')
        
        if legacy_state == 'AVAILABLE':
            if legacy_value == 'fog':
                stats['legacy_fog'] += 1
            elif legacy_value == 'forming':
                stats['legacy_forming'] += 1
            elif legacy_value == 'not_forming':
                stats['legacy_not_forming'] += 1
            elif legacy_value == 'no_fog':
                stats['legacy_no_fog'] += 1
        elif legacy_state == 'UNKNOWN':
            stats['legacy_unknown'] += 1
        
        # V2
        v2_pass = v2_result.get('pass')
        v2_diagnostic = v2_result.get('diagnostic', {})
        
        # Count vis == 0
        if vis == 0:
            stats['vis_zero_count'] += 1
        
        if v2_pass is True:
            stats['v2_pass'] += 1
            
            # CL-DATA-73-v2 #6: fog_density_optimal (0.1-0.35km / 100-350m)
            if vis is not None and 0.1 <= vis <= 0.35:
                stats['fog_density_optimal_count'] += 1
            
            # Check cloud_only_pass flag
            if v2_diagnostic.get('cloud_only_pass'):
                stats['cloud_only_pass_count'] += 1
                
                # Sample (keep first 3)
                if len(stats['cloud_only_samples']) < 3:
                    stats['cloud_only_samples'].append({
                        'time': time_str,
                        'vis_km': vis,
                        'rh': _cell_value(hour_row.get('values', {}), 'relative_humidity_2m'),
                        'cloud_low': _cell_value(hour_row.get('values', {}), 'cloud_cover_low'),
                        'reason': v2_result.get('reason', '')
                    })
            
            # Check radiation fog score
            if 'score' in v2_diagnostic:
                score = v2_diagnostic['score']
                if score == 4:
                    stats['radiation_4of5_count'] += 1
                    if len(stats['radiation_samples']) < 2:
                        stats['radiation_samples'].append({
                            'time': time_str,
                            'score': score,
                            'breakdown': v2_diagnostic.get('breakdown', [])
                        })
                elif score >= 5:
                    stats['radiation_5of5_count'] += 1
                    if len(stats['radiation_samples']) < 2:
                        stats['radiation_samples'].append({
                            'time': time_str,
                            'score': score,
                            'breakdown': v2_diagnostic.get('breakdown', [])
                        })
        
        elif v2_pass is False:
            stats['v2_fail'] += 1
            
            # Check white-wall
            if v2_result.get('precheck_status') == 'fail_white_wall':
                stats['white_wall_count'] += 1
                
                # Sample
                if len(stats['white_wall_samples']) < 2:
                    stats['white_wall_samples'].append({
                        'time': time_str,
                        'vis_km': vis,
                        'reason': v2_result.get('reason', '')
                    })
        
        elif v2_pass is None:
            stats['v2_pending'] += 1
            
            # Check conflict
            if v2_result.get('precheck_status') == 'pending':
                conflicts = v2_diagnostic.get('conflicts', [])
                
                if 'vis-rh_conflict' in conflicts:
                    stats['vis_rh_conflict_count'] += 1
                
                if 'vis-cloud_conflict' in conflicts:
                    stats['vis_cloud_conflict_count'] += 1
                
                if conflicts and len(stats['conflict_samples']) < 3:
                    stats['conflict_samples'].append({
                        'time': time_str,
                        'vis_km': vis,
                        'rh': _cell_value(hour_row.get('values', {}), 'relative_humidity_2m'),
                        'cloud_low': _cell_value(hour_row.get('values', {}), 'cloud_cover_low'),
                        'conflicts': conflicts
                    })
        
        # Detect differences (legacy pass vs v2 pass)
        legacy_pass_flag = (legacy_state == 'AVAILABLE' and legacy_value in ['fog', 'forming'])
        
        if legacy_pass_flag != (v2_pass is True):
            # Keep first 5 differences per opportunity
            if len(stats['differences']) < 5:
                stats['differences'].append({
                    'time': time_str,
                    'legacy': f'{legacy_state}:{legacy_value}',
                    'v2_pass': v2_pass,
                    'v2_reason': v2_result.get('reason', ''),
                    'vis_km': vis,
                    'rh': _cell_value(hour_row.get('values', {}), 'relative_humidity_2m')
                })
    
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--forecast-hours', type=int, default=168, help='Forecast hours (default: 168)')
    parser.add_argument('--out', type=str, required=True, help='Output report path (absolute or relative)')
    
    args = parser.parse_args()
    
    print('=' * 70)
    print('CL-DATA-73-v2: fog_state_v2 Dry-Run (Live 168h Forecast)')
    print('=' * 70)
    print()
    
    # Load opportunities
    print('📂 Loading 17 misty opportunities...')
    opportunities = load_opportunities()
    print(f'✅ Loaded {len(opportunities)} opportunities\n')
    
    # Fetch forecast data for all opportunities
    print(f'📡 Fetching {args.forecast_hours}h forecast data from Open-Meteo...\n')
    
    forecasts = {}
    for opp_id, opp_data in opportunities.items():
        om_data = fetch_open_meteo_forecast(
            opp_data['latitude'],
            opp_data['longitude'],
            forecast_hours=args.forecast_hours,
            past_days=2
        )
        
        if om_data:
            hour_rows = build_hour_rows(om_data, start_offset_hours=48)  # Skip past 48h
            forecasts[opp_id] = {
                'open_meteo_data': om_data,
                'hour_rows': hour_rows
            }
    
    print()
    
    # Compare for each opportunity
    print('🔍 Comparing legacy fog_states() vs fog_state_v2()...\n')
    
    all_stats = {}
    aggregate_stats = {
        'total_opportunities': len(opportunities),
        'total_hours_evaluated': 0,
        'legacy_total_pass': 0,
        'v2_total_pass': 0,
        'v2_total_fail': 0,
        'v2_total_pending': 0,
        'white_wall_total': 0,
        'vis_zero_total': 0,
        'vis_rh_conflict_total': 0,
        'vis_cloud_conflict_total': 0,
        'cloud_only_pass_total': 0,
        'radiation_4of5_total': 0,
        'radiation_5of5_total': 0,
        'difference_count_total': 0
    }
    
    for opp_id, opp_data in opportunities.items():
        forecast_data = forecasts.get(opp_id)
        
        if not forecast_data:
            print(f'⚠️  {opp_id}: No forecast data (skipped)')
            continue
        
        hour_rows = forecast_data['hour_rows']
        om_data = forecast_data['open_meteo_data']
        
        stats = compare_fog_states(opp_id, opp_data['altitude_m'], hour_rows, om_data)
        all_stats[opp_id] = {
            **opp_data,
            **stats
        }
        
        # Aggregate
        aggregate_stats['total_hours_evaluated'] += stats['total_hours']
        aggregate_stats['legacy_total_pass'] += stats['legacy_fog'] + stats['legacy_forming']
        aggregate_stats['v2_total_pass'] += stats['v2_pass']
        aggregate_stats['v2_total_fail'] += stats['v2_fail']
        aggregate_stats['v2_total_pending'] += stats['v2_pending']
        aggregate_stats['white_wall_total'] += stats['white_wall_count']
        aggregate_stats['vis_zero_total'] += stats['vis_zero_count']
        aggregate_stats['vis_rh_conflict_total'] += stats['vis_rh_conflict_count']
        aggregate_stats['vis_cloud_conflict_total'] += stats['vis_cloud_conflict_count']
        aggregate_stats['cloud_only_pass_total'] += stats['cloud_only_pass_count']
        aggregate_stats['radiation_4of5_total'] += stats['radiation_4of5_count']
        aggregate_stats['radiation_5of5_total'] += stats['radiation_5of5_count']
        aggregate_stats['difference_count_total'] += len(stats['differences'])
        
        # Print summary
        legacy_pass = stats['legacy_fog'] + stats['legacy_forming']
        print(f'{opp_id} ({opp_data["name"][:20]}):')
        print(f'  Legacy: pass={legacy_pass}/{stats["total_hours"]}, no_fog={stats["legacy_no_fog"]}, unknown={stats["legacy_unknown"]}')
        print(f'  V2:     pass={stats["v2_pass"]}, fail={stats["v2_fail"]}, pending={stats["v2_pending"]}')
        print(f'  White-wall: {stats["white_wall_count"]}, vis==0: {stats["vis_zero_count"]}')
        print(f'  Conflicts: vis-rh={stats["vis_rh_conflict_count"]}, vis-cloud={stats["vis_cloud_conflict_count"]}')
        print(f'  Cloud-only pass (>1km): {stats["cloud_only_pass_count"]}')
        if stats['radiation_4of5_count'] > 0 or stats['radiation_5of5_count'] > 0:
            print(f'  Radiation: 4/5={stats["radiation_4of5_count"]}, 5/5={stats["radiation_5of5_count"]}')
        print(f'  Differences: {len(stats["differences"])} hours')
        print()
    
    # Output report
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'forecast_hours': args.forecast_hours,
        'aggregate_statistics': aggregate_stats,
        'per_opportunity_stats': all_stats
    }
    
    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    print('=' * 70)
    print(f'✅ Dry-run report saved: {output_path.absolute()}')
    print('=' * 70)
    print()
    print('【Summary】')
    print(f'Total opportunities: {aggregate_stats["total_opportunities"]}')
    print(f'Total hours evaluated: {aggregate_stats["total_hours_evaluated"]}')
    print()
    print('【Legacy vs V2 Pass Counts】')
    print(f'Legacy pass (fog+forming): {aggregate_stats["legacy_total_pass"]}')
    print(f'V2 pass:                   {aggregate_stats["v2_total_pass"]}')
    print(f'V2 fail:                   {aggregate_stats["v2_total_fail"]}')
    print(f'V2 pending:                {aggregate_stats["v2_total_pending"]}')
    print()
    print('【V2 Diagnostic Counts】')
    print(f'White-wall (<50m):         {aggregate_stats["white_wall_total"]}')
    print(f'vis == 0 (as missing):     {aggregate_stats["vis_zero_total"]}')
    print(f'vis-rh conflicts:          {aggregate_stats["vis_rh_conflict_total"]}')
    print(f'vis-cloud conflicts:       {aggregate_stats["vis_cloud_conflict_total"]}')
    print(f'Cloud-only pass (>1km):    {aggregate_stats["cloud_only_pass_total"]}')
    print(f'Radiation 4/5:             {aggregate_stats["radiation_4of5_total"]}')
    print(f'Radiation 5/5:             {aggregate_stats["radiation_5of5_total"]}')
    print()
    print(f'【Differences】{aggregate_stats["difference_count_total"]} hours where legacy != v2')
    print()
    print('✅ Dry-run完成 w/ real Open-Meteo 168h forecast')


if __name__ == '__main__':
    main()
