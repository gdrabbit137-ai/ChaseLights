"""CL-CI-149: the postmerge catalog gate compares catalog vs W2 index.

The gate used to compare the shipped catalog against frozen world-size
literals (459 places / 721 opportunities). Any legitimate catalog growth then
red-lit a clean main and blocked correct branches. The check must instead
compare two computed values, and must still fail when they genuinely differ.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from postmerge_verify import verify_catalog_projection

REVISION = "sha256:" + "a" * 64
BROWSE_SHA = "b" * 40


def artifacts(places, opportunities):
    """Synthetic catalog/index pair; W4 catalog is a full-record projection."""
    index_places = [{"place_id": pid} for pid in places]
    index_opps = [{"opportunity_id": oid, "place_id": oid.split("-P")[0]}
                  for oid in opportunities]
    catalog = {
        "source_index_revision": REVISION,
        "source_index_commit_sha": BROWSE_SHA,
        "places": [dict(row) for row in index_places],
        "opportunities": [dict(row) for row in index_opps],
    }
    index = {"places": index_places, "opportunities": index_opps}
    manifest = {"index_revision": REVISION}
    return catalog, index, manifest


class CatalogProjectionTests(unittest.TestCase):
    def test_equal_counts_pass_even_when_they_are_not_the_frozen_literals(self):
        # The current tree's real shape: 459 places / 724 opportunities. The
        # old literal (721) made this exact tree red with no data defect.
        catalog, index, manifest = artifacts(
            [f"p{i:03d}" for i in range(459)],
            [f"p{i:03d}-P{j:02d}" for i in range(400) for j in (1, 2)][:724])
        self.assertNotEqual(len(catalog["opportunities"]), 721)
        self.assertIsNone(
            verify_catalog_projection(catalog, index, manifest, BROWSE_SHA))

    def test_any_equal_world_shape_passes(self):
        catalog, index, manifest = artifacts(["p-1", "p-2"], ["p-1-P01", "p-2-P01"])
        self.assertIsNone(
            verify_catalog_projection(catalog, index, manifest, BROWSE_SHA))

    def test_one_extra_catalog_opportunity_still_fails_with_both_counts(self):
        catalog, index, manifest = artifacts(
            [f"p{i:03d}" for i in range(459)],
            [f"p{i:03d}-P{j:02d}" for i in range(400) for j in (1, 2)][:724])
        catalog["opportunities"].append(
            {"opportunity_id": "p999-P01", "place_id": "p999"})
        with self.assertRaises(ValueError) as caught:
            verify_catalog_projection(catalog, index, manifest, BROWSE_SHA)
        message = str(caught.exception)
        self.assertIn("725", message)                      # catalog count
        self.assertIn("724", message)                      # index count
        self.assertIn("apps/web-v2/catalog.v2.json", message)
        self.assertIn("data/v2/indexes/research/place-index.json", message)
        self.assertIn("W4 catalog is not the admitted W2 index", message)

    def test_equal_counts_with_a_swapped_id_still_fail(self):
        catalog, index, manifest = artifacts(
            ["p-1", "p-2"], ["p-1-P01", "p-2-P01"])
        catalog["opportunities"][1]["opportunity_id"] = "p-3-P01"
        with self.assertRaises(ValueError) as caught:
            verify_catalog_projection(catalog, index, manifest, BROWSE_SHA)
        message = str(caught.exception)
        self.assertIn("p-3-P01", message)
        self.assertIn("p-2-P01", message)

    def test_source_revision_mismatch_still_fails(self):
        catalog, index, manifest = artifacts(["p-1"], ["p-1-P01"])
        manifest["index_revision"] = "sha256:" + "c" * 64
        with self.assertRaises(ValueError) as caught:
            verify_catalog_projection(catalog, index, manifest, BROWSE_SHA)
        self.assertIn("index_revision", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
