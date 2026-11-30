# CL-DATA-132 — Japan batch-2b: why 21 of 27 camera points were 1–89 km off

Status: root cause established 2026-11-30. Fix tracked in the same ticket.

## Verdict

**Hand-entered once, by a generation pass that never geocoded.** All 27 batch-2b
coordinates (`jp-065`…`jp-091`) were written as a single literal block in
`data/v2/tools/discovery/cl_data_52_build.py` (`PLACES = [dict(place_id=…, lat=…, lon=…)]`),
commit `e68d033dc` (CL-DATA-52 stage 1, 2026-11-09), and copied into
`data/v2/audits/cl-data-52_web_evidence.json`. Nothing derived them from a table,
a list index or a cache: they are the `lat=`/`lon=` values an author typed after
reading the Japanese Wikipedia article for each name.

It is **not** an off-by-N row shift, **not** a wrong prefecture table, and **not**
a stale cache — each of those was tested and excluded (below). The defect is that
the admission pass had no geocoding step: an LLM-style "approximate coordinate"
was written with `coord_conf="medium"` (or `low`), `medium` was treated as
shippable, and nothing ever joined the name to an OSM node, a 国土地理院 position
or the municipality's own page. 15 of the 21 wrong rows say so in their own
`coord_source` text: 「座標 medium（…推定）」 or 「候補清單提供座標」.

The precise number in the field is therefore an *estimate promoted to a data
value*. The tell is in the correlation between provenance quality and accuracy:

| provenance of the coordinate | n | result |
| --- | --- | --- |
| `coord_source` quotes a real DMS string that matches the cited article (`jp-065` 富士山頂, `jp-067` 大正池, `jp-072` 白川郷, `jp-081` 鍋ヶ滝) | 4 | all 4 correct (< 0.5 km) |
| `coord_source` says 推定 / 「候補清單提供座標」 / gives no position at all | 21 | 19 wrong by 1–89 km (only `jp-066` 新倉山 and `jp-068` みくりが池 happened to land close) |
| `coord_source` quotes a DMS string that is **not** the article's position (`jp-079` 37°45′20″N for 毘沙門沼 — the pond is 37°39′; `jp-087` 36°03′38″N for 国営ひたち海浜公園 — the park is 36°23′56″N) | 2 | both wrong (11.6 km, 38.5 km) |

The two fabricated DMS strings are the smoking gun: the "web verification" step
invented precision it did not read from the page it cited, so the reviewer had
nothing to check the number against.

## How the value reached production (the propagation path)

One literal, seven artifacts. `cl_data_52_build.py` writes the opportunity
contracts; `regions.py` carries the same numbers twice (`REGIONS["jp"]` tuple and
`SPOT_OVERRIDES[name]`, plus `ELEVATION_OVERRIDES`); and `build_web_catalog.py`
derives `apps/web-v2/catalog.v2.json`, `browse-index.v2.json` and the research
index from the contracts. So a regeneration from `cl_data_52_build.py`, or a
re-run of the chain over the untouched contracts, reinstates every wrong point.
That is why the generator and its evidence file are fixed in this ticket and not
only the records.

Current footprint of the 21 superseded points (all fixed here):

* `data/v2/opportunities/jp-0{69,70,71,73..80,82..91}-P*.json` — 22 files,
  `camera_contexts[].geometry`, `targets[].geometry`, `navigation_targets[].lat/lon`
* `regions.py` — `REGIONS["jp"]` tuples, `SPOT_OVERRIDES` (lat/lon +
  `coordinate_source`), `ELEVATION_OVERRIDES`, `JP_ADMIN_AREAS` comments
* `apps/web-v2/catalog.v2.json`, `apps/web-v2/browse-index.v2.json`,
  `data/v2/indexes/research/*` — regenerated, never hand-edited
* `data/v2/tools/discovery/cl_data_52_build.py` + `data/v2/audits/cl-data-52_web_evidence.json`
  — the generator and its provenance registry

## Hypotheses tested and excluded

1. **Off-by-N row shift / wrong list.** For every one of the 21, the shipped
   coordinate was compared with all 26 other verified points and all 26 other
   shipped points of the batch: the nearest neighbour is ≥ 3.4 km away for every
   single row (median ≈ 22 km). A shift of ±1…±3 rows would have produced
   exact copies of a neighbour's point; none exist. The wrong points are also not
   duplicates of each other.
2. **Wrong prefecture table.** `regions.py:JP_ADMIN_AREAS` maps every
   `jp-069`…`jp-091` to the correct prefecture (checked line by line), and the
   wrong coordinates still cross prefectural borders anyway — `jp-070`
   (青森県 declared, point in 岩手県雫石町), `jp-071` (青森県 → 秋田県仙北市),
   `jp-073` (長野県 → 群馬県みなかみ町), `jp-078` (香川県 → 高知県いの町),
   `jp-079` (福島県 → 山形県米沢市), `jp-082` (高知県 → 愛媛県久万高原町),
   `jp-083` (群馬県沼田市 → 群馬県片品村). A bad admin table cannot move a point
   across a border the table itself assigns correctly; the coordinate, not the
   table, was wrong.
3. **Stale cache.** The values have exactly one origin (CL-DATA-52 stage 1,
   2026-11-09); `git log` shows no earlier value that a later build failed to
   refresh, and the identical numbers ship in all seven artifacts above. Nothing
   was cached from a previous revision — it was typed once and never re-derived.
4. **Datum / projection bug.** Offsets have no common translation, rotation or
   scale (bearings span the full circle, 1.0–89.2 km), which a datum or grid
   error would produce. It is per-row judgement, not a transformation.

## Why 6 rows were fine

`jp-072` 白川郷, `jp-081` 鍋ヶ滝, `jp-092` 海地獄, `jp-093` 血の池地獄, `jp-094`
湯畑, `jp-095` 地獄谷野猿公苑 are the rows where the author actually had the
position (DMS in the article, or a well-known point-of-interest centre) — they are
left untouched by this ticket.

## Guard against recurrence

The generator is already keyed by `place_id` (each `PLACES` entry is a dict with
its own `place_id`, so there is no index to shift), so the defect to guard is the
*ungrounded coordinate*, not row alignment. `data/v2/tests/test_cl_data_132_coords.py`
therefore asserts:

* every corrected coordinate in the generator's `PLACES` block is inside its
  verified anchor's tolerance, keyed by `place_id` — a duplicate / shifted key
  fails the test instead of silently re-pointing a place;
* no `PLACES` entry may carry a coordinate that is not within 1 km of its
  `anchor` (OSM/GSI reference) recorded in the same entry — an ungrounded
  estimate cannot be reintroduced;
* the 21 superseded points appear in no record, no `regions.get_spots` entry and
  no shipped catalog.

## Where the 21 wrong points actually landed

Reverse-geocoded (Nominatim, 2026-11-30) — the "ordinary roads or in the sea in a
neighbouring prefecture" pattern from the survey:

| place | shipped point lands in | offset |
| --- | --- | --- |
| jp-069 | 東神楽町志比内 (町道) | 10.2 km |
| jp-070 | 岩手県雫石町沼返 | 89.2 km |
| jp-071 | 秋田県仙北市 | 80.2 km |
| jp-073 | 群馬県みなかみ町猿ヶ京温泉 | 36.6 km |
| jp-074 | 朝来市和田山町竹田 (市街) | 1.0 km |
| jp-075 | 埼玉県小鹿野町 | 15.4 km |
| jp-076 | 阿蘇市街 | 10.0 km |
| jp-077 | 長浜市西浅井町大浦 (琵琶湖東岸) | 25.3 km |
| jp-078 | 高知県いの町 | 55.2 km |
| jp-079 | 山形県米沢市 | 11.6 km |
| jp-080 | 富士宮市 | 13.7 km |
| jp-082 | 愛媛県久万高原町 | 22.9 km |
| jp-083 | 群馬県片品村 | 25.0 km |
| jp-084 | 隠岐 西ノ島町沖の海面 | 36.3 km |
| jp-085 | 宮崎市沿岸 | 2.2 km |
| jp-086 | 長崎県西海市 | 14.6 km |
| jp-087 | 茨城県鹿嶋市 | 38.5 km |
| jp-088 | 静岡市 | 14.5 km |
| jp-089 | 長野県飯田市 | 13.3 km |
| jp-090 | 竹富町沖の海面 | 20.9 km |
| jp-091 | 屋久島町 (登山口から谷を下った河床) | 3.1 km |
