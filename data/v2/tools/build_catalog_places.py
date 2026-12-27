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

def main():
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
                "elevation": spot.get("elevation"),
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
