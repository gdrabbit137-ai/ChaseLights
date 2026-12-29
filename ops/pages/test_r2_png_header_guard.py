"""Regression tests for r2_png_header_guard.

The guard exists because a producer outside this repo re-stamps weathergrid PNG
metadata as immutable. These tests pin the two behaviours that matter: only
drifted objects are touched, and a rotation under the same key gets corrected
without changing the object body.
"""
import importlib.util
import pathlib

import pytest

MODULE_PATH = pathlib.Path(__file__).with_name("r2_png_header_guard.py")
spec = importlib.util.spec_from_file_location("r2_png_header_guard", MODULE_PATH)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class FakeS3:
    def __init__(self, objects):
        # key -> {"CacheControl": str, "ContentType": str}
        self.objects = objects
        self.copies = []
        self.pages = 0

    def list_objects_v2(self, Bucket, Prefix, MaxKeys, ContinuationToken=None):
        self.pages += 1
        keys = sorted(k for k in self.objects if k.startswith(Prefix))
        # emulate two pages regardless of size, to exercise the token loop
        half = max(1, len(keys) // 2)
        chunk = keys[:half] if ContinuationToken is None else keys[half:]
        out = {"Contents": [{"Key": k} for k in chunk]}
        if ContinuationToken is None:
            out["IsTruncated"] = True
            out["NextContinuationToken"] = "page2"
        return out

    def head_object(self, Bucket, Key):
        return self.objects[Key]

    def copy_object(self, **kwargs):
        self.copies.append(kwargs)
        self.objects[kwargs["Key"]]["CacheControl"] = kwargs["CacheControl"]


def _objects(**cache_control_by_key):
    return {
        key: {"CacheControl": cc, "ContentType": "image/png"}
        for key, cc in cache_control_by_key.items()
    }


def test_list_keys_walks_every_page():
    s3 = FakeS3(_objects(**{f"weathergrid/png/tw/gfs/x/f{i:03d}.png":
                            guard.TARGET_CACHE_CONTROL for i in range(6)}))
    assert len(list(guard.list_keys(s3, "bucket"))) == 6
    assert s3.pages == 2


def test_restamp_leaves_correct_objects_alone():
    key = "weathergrid/png/tw/gfs/x/f000.png"
    s3 = FakeS3(_objects(**{key: guard.TARGET_CACHE_CONTROL}))
    assert guard.restamp(s3, "bucket", key, apply=True) == "ok"
    assert s3.copies == []


def test_restamp_dry_run_reports_drift_without_writing():
    key = "weathergrid/png/tw/gfs/x/f000.png"
    s3 = FakeS3(_objects(**{key: "public, max-age=31536000, immutable"}))
    assert guard.restamp(s3, "bucket", key, apply=False) == "drift"
    assert s3.copies == []


def test_restamp_rewrites_metadata_only():
    key = "weathergrid/png/tw/gfs/x/f000.png"
    s3 = FakeS3(_objects(**{key: "public, max-age=31536000, immutable"}))
    assert guard.restamp(s3, "bucket", key, apply=True) == "fixed"
    assert s3.objects[key]["CacheControl"] == guard.TARGET_CACHE_CONTROL
    assert s3.objects[key]["ContentType"] == "image/png"
    assert s3.copies[0]["MetadataDirective"] == "REPLACE"
    assert s3.copies[0]["CopySource"] == {"Bucket": "bucket", "Key": key}


def test_target_cache_control_is_mutable():
    # a one-year immutable cache on a rotating key is exactly the bug
    assert "immutable" not in guard.TARGET_CACHE_CONTROL
    assert "max-age=600" in guard.TARGET_CACHE_CONTROL


def test_prefix_is_the_png_tree_only():
    assert guard.PREFIX == "weathergrid/png/"
    # weathergrid/v2/** stays immutable on purpose
    assert not "weathergrid/v2/" in guard.PREFIX
