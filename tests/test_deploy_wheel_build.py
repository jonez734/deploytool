"""The zoid6 wheel step rebuilds only when the repo has changed, and builds from a writable $TMPDIR.

The staged set records the commit it was built from in a stamp beside the manifest (zoid6-build.stamp). A deploy rebuilds when
the stamp is missing or names a different HEAD, and skips otherwise. The build needs $TMPDIR writable; the check runs before the
build starts and refuses with a clear message if it is not.
"""

import importlib
import os
from argparse import Namespace

import pytest

from deploytool import lib

wheel = importlib.import_module("deploytool.lib")


HEADS = {"": "abc123", "bed": "b1", "bbsengine6/py": "b2", "casino": "c1", "zoid6/src": "z1"}


def _heads(overrides=None):
    h = dict(HEADS, **(overrides or {}))
    return lambda repo: h.get(repo, "")


@pytest.fixture
def stage(tmp_path, monkeypatch):
    s = tmp_path / "dist-wheels"
    s.mkdir()
    monkeypatch.setattr(lib, "_zoid6_stage_dir", lambda: str(s))
    return s


def test_no_stamp_means_rebuild(stage, monkeypatch):
    monkeypatch.setattr(lib, "_repo_head", _heads())
    assert lib.zoid6_build_needed() is True


def test_a_stamp_for_the_current_heads_means_skip(stage, monkeypatch):
    monkeypatch.setattr(lib, "_repo_head", _heads())
    (stage / lib.ZOID6_STAMP).write_text(_stamp_text(HEADS))
    assert lib.zoid6_build_needed() is False


def test_a_stamp_for_an_older_head_means_rebuild(stage, monkeypatch):
    monkeypatch.setattr(lib, "_repo_head", _heads({"bed": "newer"}))
    (stage / lib.ZOID6_STAMP).write_text(_stamp_text(HEADS))
    assert lib.zoid6_build_needed() is True


def test_the_tmpdir_check_refuses_when_tmpdir_is_not_writable(tmp_path, monkeypatch):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    monkeypatch.setenv("TMPDIR", str(locked))
    try:
        ok, message = lib.check_build_tmpdir()
    finally:
        locked.chmod(0o700)
    assert ok is False
    assert str(locked) in message
    assert "TMPDIR" in message


def test_the_tmpdir_check_passes_when_tmpdir_is_writable(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    ok, message = lib.check_build_tmpdir()
    assert ok is True
    assert message == ""


def test_the_stamp_records_every_source_head(stage):
    lib.write_zoid6_stamp(_stamp_text(HEADS), str(stage))
    text = (stage / lib.ZOID6_STAMP).read_text()
    for repo, head in HEADS.items():
        assert f"{repo or '.'} {head}" in text.splitlines()


def _stamp_text(heads):
    return "".join(f"{repo or '.'} {head}\n" for repo, head in heads.items())


def test_force_wheels_is_parsed_and_defaults_off():
    parser = lib.buildargs()
    assert parser.parse_args(["--force-wheels", "zoid6"]).force_wheels is True
    assert parser.parse_args(["zoid6"]).force_wheels is False
