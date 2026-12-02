# CL-PHYS-11 — derive true meteorological visibility from CAMS AOD (backlog)

## Why

`visibility` from the Open-Meteo forecast grid saturates near **24.1 km** over East Asia.
Every Taiwan place reports ≥ 24 km in every evaluated hour, so any threshold written on
that column is either always-true or always-false — neither is a gate. The ✦ badge
already dropped its `visibility ≥ 24 km` term for this reason (owner ruling
2026-12-02, CL-PHYS-10b); the column is still used by other subjects and still
misleads anyone reading the detail page.

## Proposed model

Koschmieder's relation, with the aerosol extinction implied by the 550 nm optical depth:

```
V [km] ≈ 3.912 / β_ext        (β in km⁻¹)
β_ext  ≈ AOD_550 / H_eff      (H_eff = aerosol scale height, ~1.2 km default)
  ⇒ V ≈ 3.912 · H_eff / AOD_550
```

Sanity anchors to validate against before shipping (do NOT assume the formula alone
is right — the scale height is the whole ballgame):

| AOD_550 | H_eff 1.0 km | H_eff 1.2 km | H_eff 2.0 km |
|---|---|---|---|
| 0.05 | 78 km | 94 km | 156 km |
| 0.10 | 39 km | 47 km | 78 km |
| 0.30 | 13 km | 16 km | 26 km |
| 0.60 | 6.5 km | 7.8 km | 13 km |

## What must be true before this lands

1. Pick `H_eff` from real soundings (or a seasonal climatology per region), not a guess;
   a single global constant will be wrong by 2× between a humid marine boundary layer
   and a continental winter haze.
2. Cross-check against **station visibility observations** (CWA surface stations in TW,
   JMA in JP) on at least 200 station-hours before it influences any verdict.
3. Publish it as a separate derived field (`visibility_derived_km`), never by
   overwriting the provider column — the raw value must stay auditable.
4. Only after 1–3 pass: migrate subject contracts that currently gate on `visibility`,
   one genre at a time, each with a before/after hour-count diff.

## Status

Backlog. Not scheduled. The badge no longer depends on the capped column, so nothing
is blocked on this.
