"""CL-CLONE+SIGHTLINE GAP 1 — record the four blue_tears camera->glow sightlines.

The four `blue_tears` contracts (tw-121..tw-124) carried `distance_m: null`, so
their near-field classification rested on an assumption. The glow of Noctiluca
sits on the water line (surf edge, flooded-tunnel water edge), so the sightline
is the distance from the contract's mapped camera point to the carved shoreline
of OpenStreetMap `natural=coastline` (or, for the flooded tunnel, the mapped
`tunnel=flooded` canal), measured 2026-12-03 with the WGS84 haversine on the
Overpass geometry of the named ways. Numbers are measurements, not estimates;
the uncertainty note carries the tide excursion and the island digitisation
error instead of silently absorbing them.

Usage: python data/v2/tools/cl_clone_blue_tears_sightline.py
Idempotent: rewrites only when a value differs.
"""
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
OPP = ROOT / "data" / "v2" / "opportunities"

QUERY_DATE = "2026-12-03"

# oid -> (distance_m, derivation_method, uncertainty_note)
SIGHTLINES = {
    "tw-121-P01": (
        0.5,
        "OSM coastline distance, measured %s: nearest segment of natural=coastline "
        "way 905566989 lies 0.5 m from the mapped camera point (26.222827, 120.00476), "
        "i.e. the admission point sits on the high-water mark of the Tanghou tombolo "
        "beach (WGS84 haversine on the Overpass geometry of the way)."
        % QUERY_DATE,
        "Near-field confirmed by measurement, not assumption: the surf line is at the "
        "standpoint. On this flat tombolo the surf edge retreats 20-40 m at low tide and "
        "Matsu coastline digitisation carries roughly +/-25 m, so the photographed glow "
        "line may sit anywhere between ~0 and ~40 m seaward depending on tide.",
    ),
    "tw-122-P01": (
        31.3,
        "OSM flooded-tunnel distance, measured %s: the nearest point of the "
        "tunnel=flooded canal inside Beihai Tunnel (way 829334484) lies 31.3 m from the "
        "mapped tunnel-mouth camera point (26.143015, 119.92881); the flooded canal "
        "segments 829334484/485/486/829340596/829343346/829343347 total 482.6 m of "
        "navigable water (WGS84 haversine on the Overpass geometry)."
        % QUERY_DATE,
        "The glow water is the flooded tunnel itself: from the tunnel mouth the water "
        "starts 31 m in, but the raft is on that water, so once aboard the lit surface is "
        "1-3 m away. Recorded value is mouth-to-water; boat distance is smaller, never larger.",
    ),
    "tw-123-P01": (
        66.4,
        "OSM coastline distance, measured %s: nearest segment of natural=coastline "
        "way 1353174133 lies 66.4 m from the mapped camera point at Fuzheng village "
        "(25.966231, 119.98215) - the width of the sand strand between the village edge "
        "and the surf line (WGS84 haversine on the Overpass geometry of the way)."
        % QUERY_DATE,
        "Measured across the beach, so it includes the strand the photographer walks "
        "over; standing at the surf line the glow is at the feet. Dongju coastline "
        "digitisation is coarse (roughly +/-25 m) and the surf edge moves with a ~4 m tide range.",
    ),
    "tw-124-P01": (
        8.8,
        "OSM coastline distance, measured %s: nearest segment of natural=coastline "
        "way 660517201 lies 8.8 m horizontally from the mapped Dahan strongpoint camera "
        "point (26.140628, 119.92906), where the Tieban rocky shore meets the sea "
        "(WGS84 haversine on the Overpass geometry of the way)."
        % QUERY_DATE,
        "Horizontal map distance only: the strongpoint platform stands roughly 10 m "
        "above the water, so the true line of sight is ~13 m and steeply down. The rocky "
        "waterline is fixed (cliffs, not sand), which is why this is the tightest of the four.",
    ),
}


def main():
    changed = []
    for oid, (dist, derivation, note) in SIGHTLINES.items():
        path = OPP / f"{oid}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        for rel in doc["observation_relations"]:
            if rel.get("distance_m") == dist and rel.get("derivation_method") == derivation:
                continue
            rel["distance_m"] = dist
            rel["geometry_mode"] = "static_derived"
            rel["derivation_method"] = derivation
            rel["uncertainty_note"] = note
            changed.append(oid)
        # Repo convention for data/v2/opportunities: 1-space indent, CRLF, trailing newline.
        path.write_bytes((json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
                         .replace("\n", "\r\n").encode("utf-8"))
    print(json.dumps({"sightlines": len(SIGHTLINES), "changed": changed}, ensure_ascii=False))


if __name__ == "__main__":
    main()
