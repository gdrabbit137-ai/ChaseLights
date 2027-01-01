"""Generate catalog.places.json for App from region weather files.

App needs: place_id, name_i18n, name_local, admin_areas, lat, lon, 
           timezone, elevation, view_azimuth, scenes, themes, access_note_i18n

Source: tw_weather.json, jp_weather.json, us_weather.json (spots[])

Usage:
    python data/v2/tools/build_catalog_places.py
    
Output: apps/web-v2/catalog.places.json
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "apps/web-v2/catalog.places.json"

PUBLIC_TIER = ROOT / "data" / "v2" / "public-tier.json"


def load_public_tier():
    """對外顯示範圍（owner 2027-01-02 決策）。沒有設定檔時回傳空 dict = 全部照舊。"""
    if not PUBLIC_TIER.exists():
        return {"core": {}, "elevation": {}}
    doc = json.loads(PUBLIC_TIER.read_text(encoding="utf-8"))
    core = {entry["place_id"]: entry.get("why", "") for entry in doc.get("core", [])}
    elev = {pid: v for pid, v in (doc.get("elevation_overrides") or {}).items()
            if isinstance(v, dict)}
    return {"core": core, "elevation": elev}


def main():
    tier = load_public_tier()
    regions = ["tw", "jp", "us"]
    all_places = []
    
    for region in regions:
        weather_file = ROOT / f"{region}_weather.json"
        if not weather_file.exists():
            print(f"Warning: {weather_file} not found, skipping {region}")
            continue
            
        with open(weather_file, encoding="utf-8") as f:
            data = json.load(f)
        
        spots = data.get("spots", [])
        print(f"{region}: {len(spots)} places")
        
        for spot in spots:
            place = {
                "place_id": spot["spot_id"],
                "name_i18n": spot["name_i18n"],
                "name_local": spot.get("name_local"),
                "admin_areas": spot.get("admin_areas", []),
                "lat": spot["lat"],
                "lon": spot["lon"],
                "timezone": spot.get("timezone"),
                "elevation": (tier["elevation"].get(spot["spot_id"], {}).get("elevation_m")
                              if spot.get("elevation") is None else spot.get("elevation")),
                "elevation_source": (tier["elevation"].get(spot["spot_id"], {}).get("source")
                                     if spot.get("elevation") is None else spot.get("elevation_source")),
                "public_tier": ("core" if spot["spot_id"] in tier["core"] else
                                ("hidden" if tier["core"] else "core")),
                "view_azimuth": spot.get("view_azimuth"),
                "scenes": spot.get("scenes", []),
                "themes": spot.get("themes", []),
                "access_note_i18n": spot.get("access_note_i18n"),
            }
            all_places.append(place)
    
    output_data = {
        "schema_version": "app-catalog-places@1",
        "generated": "2026-12-28T00:00:00Z",  # Will be updated by CI
        "places": all_places
    }
    
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    
    print(f"\n✅ Generated {OUTPUT}")
    print(f"   Total places: {len(all_places)}")
    print(f"   Size: {OUTPUT.stat().st_size / 1024:.1f} KB")

if __name__ == "__main__":
    main()
