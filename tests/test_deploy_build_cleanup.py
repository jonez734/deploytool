"""Build cleanup after a successful deploy (TODO.md: Build cleanup and changed-only wheel build).

A successful deploy removes the `build/` and `build.stale.*` entries under each project tree it named. An aborted deploy keeps
them for debugging. An entry this account cannot remove is reported with its owner's command and does not fail the deploy.
Cleanup never changes a mode or an owner. `--keep-build` disables it.
"""

import os
from argparse import Namespace

import pytest

import importlib

from deploytool import lib

dmain = importlib.import_module("deploytool.main")


def _tree(root, name):
    """A project tree with a build/ and two build.stale.* entries, as PREPARE_BUILD leaves them."""
    proj = root / name
    (proj / "build" / "lib").mkdir(parents=True)
    (proj / "build" / "lib" / "x.py").write_text("x")
    (proj / "build.stale.1").mkdir(parents=True)
    (proj / "build.stale.2").write_text("stale")
    (proj / "keep.txt").write_text("keep")
    return proj


@pytest.fixture
def tree(tmp_path, monkeypatch):
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.setattr(lib, "SOURCE_BASE", str(root))
    monkeypatch.setattr(lib, "PROJECT_DIRS", {"zoid6": "zoid6"})
    return root


def test_cleanup_removes_build_and_build_stale_under_the_named_project(tree):
    proj = _tree(tree, "zoid6")
    removed, warnings = lib.cleanup_build_dirs([("zoid6", None)])
    assert not (proj / "build").exists()
    assert not (proj / "build.stale.1").exists()
    assert not (proj / "build.stale.2").exists()
    assert (proj / "keep.txt").exists()
    assert warnings == []
    assert len(removed) == 3


def test_cleanup_leaves_other_projects_alone(tree):
    mine = _tree(tree, "zoid6")
    other = _tree(tree, "bed")
    lib.cleanup_build_dirs([("zoid6", None)])
    assert not (mine / "build").exists()
    assert (other / "build").exists()


def test_an_entry_owned_by_another_account_warns_with_the_owner_command_and_does_not_raise(tree, monkeypatch):
    proj = _tree(tree, "zoid6")
    real_rmtree = lib.shutil.rmtree

    def refuse(path, *a, **k):
        if os.path.basename(path) == "build":
            raise PermissionError(13, "Permission denied", path)
        return real_rmtree(path, *a, **k)

    monkeypatch.setattr(lib.shutil, "rmtree", refuse)
    removed, warnings = lib.cleanup_build_dirs([("zoid6", None)])
    assert (proj / "build").exists()
    assert not (proj / "build.stale.1").exists()
    assert len(warnings) == 1
    assert str(proj / "build") in warnings[0]
    assert "rm -rf" in warnings[0]


def test_cleanup_never_changes_a_mode_or_an_owner(tree, monkeypatch):
    proj = _tree(tree, "zoid6")
    calls = []
    monkeypatch.setattr(lib.os, "chmod", lambda *a, **k: calls.append(("chmod", a)))
    monkeypatch.setattr(lib.os, "chown", lambda *a, **k: calls.append(("chown", a)))
    lib.cleanup_build_dirs([("zoid6", None)])
    assert calls == []


def test_an_aborted_deploy_keeps_build(tree, monkeypatch):
    proj = _tree(tree, "zoid6")
    args = Namespace(projects=["zoid6"], dry_run=False, keep_build=False, editable=False, with_deps=False,
                     verify=False, prefix=None, timeout=60, upgrade=None, host=None)
    monkeypatch.setattr(dmain.lib, "resolve", lambda projects, with_deps=False: [("zoid6", None)])

    def fail(args, project, sub=None):
        raise lib.DeployFailed(rc=1, label="zoid6")

    monkeypatch.setattr(dmain.lib, "run_make_deploy", fail)
    assert dmain.main(args) == 1
    assert (proj / "build").exists()


def test_a_successful_deploy_cleans_up(tree, monkeypatch):
    proj = _tree(tree, "zoid6")
    args = Namespace(projects=["zoid6"], dry_run=False, keep_build=False, editable=False, with_deps=False,
                     verify=False, prefix=None, timeout=60, upgrade=None, host=None)
    monkeypatch.setattr(dmain.lib, "resolve", lambda projects, with_deps=False: [("zoid6", None)])
    monkeypatch.setattr(dmain.lib, "run_make_deploy", lambda args, project, sub=None: 0)
    assert dmain.main(args) == 0
    assert not (proj / "build").exists()


def test_keep_build_disables_cleanup_on_success(tree, monkeypatch):
    proj = _tree(tree, "zoid6")
    args = Namespace(projects=["zoid6"], dry_run=False, keep_build=True, editable=False, with_deps=False,
                     verify=False, prefix=None, timeout=60, upgrade=None, host=None)
    monkeypatch.setattr(dmain.lib, "resolve", lambda projects, with_deps=False: [("zoid6", None)])
    monkeypatch.setattr(dmain.lib, "run_make_deploy", lambda args, project, sub=None: 0)
    assert dmain.main(args) == 0
    assert (proj / "build").exists()


def test_the_keep_build_flag_is_parsed():
    parser = lib.buildargs()
    assert parser.parse_args(["--keep-build", "zoid6"]).keep_build is True
    assert parser.parse_args(["zoid6"]).keep_build is False
