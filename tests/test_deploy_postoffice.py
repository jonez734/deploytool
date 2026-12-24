"""Postoffice is a Deploytool project; mistermcfeely remains its checkout alias."""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

lib = importlib.import_module("deploytool.lib")


@pytest.mark.unit
def test_postoffice_is_canonical_with_mistermcfeely_alias():
    assert lib.ALIASES["mistermcfeely"] == "postoffice"
    assert "postoffice" in lib.DEPENDENCIES
    assert "postoffice" in lib.TARGETS
    assert lib.TARGETS["postoffice"] == ["venv", "tui"]
    assert lib.DEPENDENCIES["postoffice"] == []
    assert "mistermcfeely" not in lib.DEPENDENCIES
    assert lib.PROJECT_DIRS["postoffice"] == "mistermcfeely"


@pytest.mark.unit
def test_postoffice_and_mistermcfeely_resolve_to_the_same_venv_target():
    expected = [("postoffice", "venv")]
    assert lib.resolve(["postoffice.venv"], with_deps=False) == expected
    assert lib.resolve(["mistermcfeely.venv"], with_deps=False) == expected


@pytest.mark.unit
def test_postoffice_prod_is_not_a_deploytool_target():
    with pytest.raises(SystemExit):
        lib.resolve(["postoffice.prod"], with_deps=False)


@pytest.mark.unit
def test_postoffice_venv_uses_the_same_layout_and_make_alias_as_empyre():
    expected_venv = "/home/zoid6/venv"
    assert lib.VENV_LAYOUT["postoffice"] == lib.VENV_LAYOUT["empyre"] == expected_venv
    assert lib.get_venv_layout("mistermcfeely") == expected_venv
    assert lib.MAKE_TARGET_ALIASES[("postoffice", "venv")] == "venv"


@pytest.mark.unit
def test_postoffice_with_deps_prepares_zoid6_venv_through_zoid6_target():
    assert lib.CONDITIONAL_DEPENDENCIES["postoffice"]["venv"] == [
        ("zoid6", "venv")
    ]
    order = lib.resolve(["postoffice.venv"], with_deps=True)
    assert order[-1] == ("postoffice", "venv")
    assert ("zoid6", "venv") in order
    assert order.index(("zoid6", "venv")) < order.index(("postoffice", "venv"))


@pytest.mark.unit
def test_postoffice_venv_delegates_to_checkout_and_forwards_venv_prefix(monkeypatch):
    captured = {}

    def fake_run(cmd, *, timeout, env=None, label):
        captured.update(cmd=cmd, timeout=timeout, env=env, label=label)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(lib, "_check_venv_bin_writable", lambda *_args: None)
    monkeypatch.setattr(lib, "_run_subprocess", fake_run)
    args = SimpleNamespace(
        prefix=None,
        dry_run=False,
        editable=False,
        with_deps=False,
        upgrade=True,
        timeout=120,
    )

    assert lib.run_make_deploy(args, "postoffice", "venv") == 0
    assert captured["cmd"] == [
        "make",
        "-C",
        str(Path(lib.SOURCE_BASE) / "mistermcfeely"),
        "venv",
    ]
    assert captured["env"]["DEPLOY_PREFIX"] == "/home/zoid6/venv"


@pytest.mark.unit
def test_postoffice_venv_honors_explicit_prefix(monkeypatch, tmp_path):
    captured = {}

    def fake_run(cmd, *, timeout, env=None, label):
        captured.update(cmd=cmd, env=env)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(lib, "_check_venv_bin_writable", lambda *_args: None)
    monkeypatch.setattr(lib, "_run_subprocess", fake_run)
    args = SimpleNamespace(
        prefix=str(tmp_path / "alternate-venv"),
        dry_run=False,
        editable=False,
        with_deps=False,
        upgrade=True,
        timeout=120,
    )

    assert lib.run_make_deploy(args, "postoffice", "venv") == 0
    assert captured["env"]["DEPLOY_PREFIX"] == args.prefix
