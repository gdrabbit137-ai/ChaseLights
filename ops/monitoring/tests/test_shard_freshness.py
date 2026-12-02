"""CL-CI-150: the shard-freshness heartbeat must speak up on its own.

Every case here injects the sample through a JSON fixture (``--sample-file``);
an autouse guard makes any socket/urllib connection raise, so a test that
accidentally reaches for R2 or the public data plane fails instead of depending
on the network.
"""
from __future__ import annotations

import importlib.util
import json
import socket
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "shard_freshness.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("shard_freshness", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["shard_freshness"] = module
    spec.loader.exec_module(module)
    return module


sf = _load_module()


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Any socket connect or urllib call is a test bug, not a fixture."""

    def _boom(*args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("the freshness test opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", _boom, raising=True)
    monkeypatch.setattr(socket.socket, "connect_ex", _boom, raising=True)
    monkeypatch.setattr(socket, "create_connection", _boom, raising=True)
    monkeypatch.setattr("urllib.request.urlopen", _boom, raising=True)


NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _write_sample(tmp_path: Path, ages_hours, stale_region: str = "tw") -> Path:
    """Sample fixture: one shard per age, cycled over the three regions."""
    regions = ["tw", "jp", "us"]
    shards = []
    for i, age in enumerate(ages_hours):
        region = regions[i % len(regions)]
        shards.append({
            "key": "weather_details/%s/%s-%03d.json" % (region, region, i),
            "updated_at": _iso(NOW - timedelta(hours=age)),
        })
    path = tmp_path / "sample.json"
    path.write_text(json.dumps({"sampled_at": _iso(NOW), "shards": shards}), encoding="utf-8")
    return path


def _clear_env(monkeypatch):
    monkeypatch.delenv(sf.ENV_MAX_AGE_HOURS, raising=False)
    monkeypatch.delenv(sf.ENV_SAMPLE_FILE, raising=False)


def test_network_guard_is_armed():
    """The autouse guard itself works — a live probe would fail this suite."""
    import urllib.request

    with pytest.raises(AssertionError):
        urllib.request.urlopen("https://data.chaselights.app/weather_details/tw/tw-001.json", timeout=1)


# ---------------------------------------------------------------- pass / fail
def test_fresh_sample_passes(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)
    sample = _write_sample(tmp_path, [0.5, 0.9, 1.4, 2.0, 2.6])

    code = sf.main(["--sample-file", str(sample)])

    out = capsys.readouterr()
    assert code == sf.EXIT_OK, out.err
    assert sf.OK_CODE in out.out
    assert "age=0.5h" in out.out


def test_stale_sample_fails_with_age_and_newest_timestamp(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)
    # Every shard is 15 h old — the 2026-12-02 incident.
    newest = NOW - timedelta(hours=15.5)
    sample = _write_sample(tmp_path, [15.5, 16.0, 18.5])

    code = sf.main(["--sample-file", str(sample)])

    out = capsys.readouterr()
    assert code == sf.EXIT_STALE, out.err
    message = out.err
    assert sf.STALE_CODE in message
    assert "age 15.5h" in message          # the age is named
    assert "> 6.0h threshold" in message   # against the default threshold
    assert _iso(newest).split(".")[0] in message  # the newest timestamp is named
    assert "weather_details/tw/tw-000.json" in message


def test_threshold_env_override_flips_the_verdict(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)
    sample = _write_sample(tmp_path, [3.0, 3.5, 4.0])  # newest 3 h old

    # default 6 h: fresh
    assert sf.main(["--sample-file", str(sample)]) == sf.EXIT_OK
    capsys.readouterr()

    # tighten to 2 h through the environment: now stale
    monkeypatch.setenv(sf.ENV_MAX_AGE_HOURS, "2")
    code = sf.main(["--sample-file", str(sample)])

    out = capsys.readouterr()
    assert code == sf.EXIT_STALE, out.err
    assert "> 2.0h threshold" in out.err

    # and an explicit --max-age-hours wins over the (bad) env value
    monkeypatch.setenv(sf.ENV_MAX_AGE_HOURS, "not-a-number")
    assert sf.main(["--sample-file", str(sample), "--max-age-hours", "5"]) == sf.EXIT_OK


def test_unparseable_env_threshold_is_a_config_error(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)
    sample = _write_sample(tmp_path, [0.5])
    monkeypatch.setenv(sf.ENV_MAX_AGE_HOURS, "six")

    code = sf.main(["--sample-file", str(sample)])

    out = capsys.readouterr()
    assert code == sf.EXIT_BAD_CONFIG
    assert "BAD_CONFIG" in out.err


# ------------------------------------------------------------ loud refusals
def test_empty_sample_fails_loudly(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)
    path = tmp_path / "empty.json"
    path.write_text(json.dumps({"sampled_at": _iso(NOW), "shards": []}), encoding="utf-8")

    code = sf.main(["--sample-file", str(path)])

    out = capsys.readouterr()
    assert code == sf.EXIT_NO_SAMPLE
    assert sf.NO_SAMPLE_CODE in out.err


def test_unreadable_sample_fails_loudly(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({
        "sampled_at": _iso(NOW),
        "shards": [
            {"key": "weather_details/tw/tw-001.json", "error": "ClientError: 403"},
            {"key": "weather_details/jp/jp-001.json", "updated_at": "yesterday-ish"},
        ],
    }), encoding="utf-8")

    code = sf.main(["--sample-file", str(path)])

    out = capsys.readouterr()
    assert code == sf.EXIT_NO_SAMPLE, out
    assert "readable updated_at" in out.err


def test_missing_sample_file_fails_loudly(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)

    code = sf.main(["--sample-file", str(tmp_path / "nope.json")])

    out = capsys.readouterr()
    assert code == sf.EXIT_NO_SAMPLE
    assert "unreadable" in out.err


def test_evaluate_rejects_empty_list_directly():
    with pytest.raises(sf.StaleSample):
        sf.evaluate([], NOW, 6.0)


# ------------------------------------------------------------------ sampling
def test_select_sample_spreads_across_regions():
    keys = ["weather_details/%s/%s-%03d.json" % (r, r, i)
            for r in ("tw", "jp", "us") for i in range(150)]

    picked = sf.select_sample(keys, 20)

    assert len(picked) == 20
    assert len(set(picked)) == 20
    assert {sf.region_of(k) for k in picked} == {"jp", "tw", "us"}
    assert picked == sf.select_sample(list(reversed(keys)), 20)  # order-independent


def test_partial_unreadable_entries_still_judge_the_readable_ones(tmp_path, monkeypatch, capsys):
    _clear_env(monkeypatch)
    path = tmp_path / "partial.json"
    path.write_text(json.dumps({
        "sampled_at": _iso(NOW),
        "shards": [
            {"key": "weather_details/tw/tw-001.json", "updated_at": _iso(NOW - timedelta(hours=1))},
            {"key": "weather_details/jp/jp-001.json", "error": "timeout"},
        ],
    }), encoding="utf-8")

    code = sf.main(["--sample-file", str(path)])

    out = capsys.readouterr()
    assert code == sf.EXIT_OK
    assert "unreadable shards: weather_details/jp/jp-001.json" in out.err


def test_stamp_is_read_from_the_head_bytes():
    head = b'{"schema_version":10,"updated_at":"2026-12-02T07:58:18.107063Z","region":"us",'
    assert sf._stamp_from_head(head) == "2026-12-02T07:58:18.107063Z"
    assert sf._stamp_from_head(b'{"schema_version":10}') is None
