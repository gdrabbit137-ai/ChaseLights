# CORRECTION — CL-CLONE+SIGHTLINE figures

Appended 2026-12-03 after review. The claims in commit `6440183ec3`
("data(v2): blue_tears sightlines + per-place overlook rationales") and in the
docstrings of `cl_clone_overlook_rationale.py` /
`test_cl_clone_overlook_rationale.py` were off by one. History is left as it
is; this file is the corrected record.

## Overlook `cloud_cover_low <= 30` clone

Enumeration used: every live (`lifecycle_status != retired`) contract with
`condition_contract.genre_template == "overlook"` and a condition of
`metric = cloud_cover_low`, `threshold = 30`; groups are byte-identical
`rationale_i18n` values per language (`zh-TW` / `en` / `ja`, 738 canonical
records).

| quantity | claimed | actual |
|---|---|---|
| contracts carrying `cloud_cover_low <= 30` | 97 | **96** |
| contracts sharing the one identical rationale on main | 95 | **94** |
| max identical group on this branch | — | **1** |

The two bespoke rationales the commit says it brought onto the same footing
are the remainder: 94 clones + 2 bespoke = 96. The
enumeration ran over `origin/main` (`a83345924`) and over this branch's HEAD;
both report 96 contracts and, respectively, a largest group of 94 and 1. The
claimed 95/97 do not reproduce from either tree; the stale local `main` ref
(Nov 25, 82 contracts / group 80) is not the comparison base either.

Where 97 came from: `cl_clone_overlook_rationales.json` carries 97 keys, one of
them `us-075-P01`, which is `lifecycle_status: retired` (CL-DATA-62) and so is
excluded by the linter's live-contract filter. 97 table keys - 1 retired = 96
live contracts; 96 - the 2 bespoke rationales = 94 clones. The table itself is
left at 97: the generator keeps the retired record's entry harmless and
`changed: 0` on a rerun.

Corrected in the two source docstrings in this branch. The commit message of
`6440183ec3` is not rewritten.

## blue_tears sightlines

| contract | claimed | re-measured |
|---|---|---|
| tw-121-P01 | 0.5 m | **0.5 m** — exact |
| tw-122-P01 | 31.3 m | 31.3 m — not disputed |
| tw-123-P01 | 66.4 m | **66.7 m** (0.3 m low) |
| tw-124-P01 | 8.8 m | **8.9 m** (0.1 m low) |

The stored `distance_m` and `derivation_method` text for tw-123 / tw-124 are
**not** changed here: re-writing those two records means a fresh canonical
re-pin, a source-lock blob/sha256 update and a full artifact chain
(research index → catalog → web bundle → integration pins). Both errors are
inside the contracts' own stated uncertainty (`+/-25 m` coastline
digitisation), so the near-field classification is unaffected. A follow-up
ticket should re-measure and re-pin; until then the numbers above are the
honest ones.
