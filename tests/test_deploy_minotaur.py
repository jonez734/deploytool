"""Minotaur's mail-service config installs are host-specific Deploytool steps."""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

lib = importlib.import_module("deploytool.lib")


@pytest.mark.unit
def test_minotaur_host_projects_expose_explicit_config_targets():
    assert lib.PROJECT_DIRS["minotaur"] == "zoidlan/minotaur"
    assert lib.TARGETS["minotaur"] == ["postfix", "cyrus"]
    assert lib.DEPENDENCIES["minotaur"] == []
    assert {"postfix", "cyrus"}.issubset(lib.OPT_IN_SUBS)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("target", "make_target"),
    [("postfix", "deploy-postfix"), ("cyrus", "deploy-cyrus")],
)
def test_minotaur_targets_route_to_host_makefile(monkeypatch, target, make_target):
    captured = {}

    def fake_run(cmd, *, timeout, env=None, label):
        captured.update(cmd=cmd, env=env)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(lib, "_run_subprocess", fake_run)
    args = SimpleNamespace(
        prefix=None,
        dry_run=False,
        editable=False,
        with_deps=False,
        upgrade=True,
        timeout=120,
    )

    assert lib.run_make_deploy(args, "minotaur", target) == 0
    assert captured["cmd"] == [
        "make",
        "-C",
        str(Path(lib.SOURCE_BASE) / "zoidlan" / "minotaur"),
        make_target,
    ]


@pytest.mark.unit
def test_cyrus_admin_override_passes_through_to_host_make(monkeypatch):
    captured = {}

    def fake_run(cmd, *, timeout, env=None, label):
        captured.update(cmd=cmd, env=env)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setenv("POSTOFFICE_ADMIN_MONIKER", "jam")
    monkeypatch.setattr(lib, "_run_subprocess", fake_run)
    args = SimpleNamespace(
        prefix=None,
        dry_run=False,
        editable=False,
        with_deps=False,
        upgrade=True,
        timeout=120,
    )

    assert lib.run_make_deploy(args, "minotaur", "cyrus") == 0
    assert captured["env"]["POSTOFFICE_ADMIN_MONIKER"] == "jam"


@pytest.mark.unit
def test_minotaur_makefiles_keep_service_activation_separate():
    root = Path(lib.SOURCE_BASE) / "zoidlan" / "minotaur"
    postfix = (root / "postfix" / "Makefile").read_text(encoding="utf-8")
    cyrus = (root / "cyrus" / "Makefile").read_text(encoding="utf-8")
    assert "postfix check" in postfix
    assert "systemctl reload postfix" in postfix
    assert "systemctl restart cyrus-imapd" in cyrus
    install_postfix = postfix.split("install:", 1)[1].split("\n\n", 1)[0]
    install_cyrus = cyrus.split("install:", 1)[1].split("\n\n", 1)[0]
    assert "systemctl reload postfix" not in install_postfix
    assert "systemctl restart cyrus-imapd" not in install_cyrus
