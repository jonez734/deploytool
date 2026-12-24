# deploytool — TODO

## Repo status (2026-08-20)

This repo is **standalone** as of 2026-08-20. It is no longer tracked
as part of the parent monorepo at `/home/opencode/data/work/`; that
tree now lists `deploytool/` in its `.gitignore`. Standalone-repo
launch event:

- `origin` → `git@github.com:jonez734/deploytool.git`
- Commit log on `main`: `2a96859` initial scaffolding →
  `9120024` SPECS → `1495025` README → `c3752b0` CHANGELOG →
  `42ff9c3` TODO update (Repo status block + path ref
  normalization) → `788cf8d` TODO accuracy fix →
  `07e8349` `make test` target → `4052068` regenerated
  `_version.py`. See [CHANGELOG.md](CHANGELOG.md).
- Project still lives **on disk** under
  `/home/opencode/data/work/deploytool/`, because the per-project
  `Makefile`s it orchestrates expect it there via the
  `SOURCE_BASE` convention documented in `SPECS.md §6`. The
  standalone `.git/` is local to that path; the parent's tree
  ignores it.

## Makefile simplification (2026-10-18)

Goal: every package deploytool supports has a deploy chain made of
`stage` and `prod`, with ops targets (FHS install, auth, release,
daemon control) split into `ops.mk`. Packages are listed in the order
deploytool's `DEPENDENCIES` declares them.

Rule for all Makefiles: comments go above the rule, never inside a
recipe (tab-indented `#` lines are passed to the shell and show up in
`make -n` output).

Each item has a short code in brackets. Reply with the code to pick an
item (for example, "implement zd6").

### Cross-cutting

[x] [rcm] **Move recipe comments** (`9e49dc2`, zoid6) — only `zoid6/src/Makefile`
    had recipe comments (32 lines). No recipe logic changed.

[x] [wwa] **wwworg alias** (`d0fce40`) — `SUB_ALIASES` in `lib.py`;
    `deploy wwworg` expands to `bbsengine6.wwworg`.

[x] [lib] **deploytool `lib.py`** (`eceac29`) — teos `prod` and `www` map to
    the `prod` target; teos `deploy` and `deploy-www` aliases removed
    (`470655b`). `deploy-engine` kept: it is a separate target that
    bbsengine6 wiring still uses.

### Packages

[ ] [ach] **achilles** — `TARGETS` is now `www` only. Its Makefile has no
    `deploy-tui` rule, so `achilles.tui` failed ("No rule to make target
    'deploy-tui'"); `tui` is removed from `TARGETS` until one exists. Still
    open: `VENV_LAYOUT["achilles"]` points at `/var/lib/zoid6/venv` (see the
    VENV_LAYOUT entries below). Makefile 64 lines.
[ ] [art] **article2** (`yummyjam/article2`) — `www`, `tui`. Makefile 150 lines.
[x] [asi] **asimov** (`2bf644e`) — `deploy` no longer runs `build`; `prod`
    stages then pushes once; removed the missing `js/` step, dead css
    install/release rules, and the `net/` clean call. Stays bare-base (no
    `TARGETS` entry) on purpose: `test_deploy_with_deps.py` pins it as the
    bare-`make deploy` example. Added `VENV_LAYOUT["asimov"] = VENV_USER`.
[ ] [atl] **atlas** — no TARGETS (bare `make deploy`). Makefile 93 lines.
[ ] [bku] **backuptools** — `www`, `tui`. Makefile 69 lines.
[x] [bbs] **bbsengine6** — `stage` (local engine/skin/php/smarty) and `prod`
    (stage + vhost `/engine/` push + library push with the delete precheck +
    markdown). `deploy` is an alias to `prod`. The old `prod` (engine +
    markdown) is gone; its markdown step now runs inside `prod`. Removed the
    duplicate `engine stage` that the umbrella ran twice. Subs `wwworg`,
    `wwwcom`, `handbook*`, `engine-*`, auth, and `deploy-tui` are unchanged.
    Still open: move auth, release, and handbook into `ops.mk` (not done here).
[x] [bed] **bed** (`707e5ab`) — `deploy-venv` (`tui` → `venv`) failed on every run:
    `PREPARE_BUILD` wrote `build.stale.$` (Make reduced `$$` to `$`), the rename
    failed silently under `|| true`, and the chmod then hit EPERM on
    `bbsengine6/py/build`. Fixed with `$$$$` and a hard-fail rename; `test_deploy_bed_tui.py`
    now passes (9/9). Left in place: `deploy-prod` (sudo umbrella, `install`) and
    `deploy`/`deploy-venv` names, which deploytool pins. Still open: the `ops.mk` split.
    Leftover `bbsengine6/py/build.stale.$` (owned by `jam`) needs removing by `jam`.
[x] [csn] **casino** (`10d5c6e`) — `stage` (local www build) and `prod`
    (stage + push) added; `deploy-www` is an alias to `prod`. Same
    commands as before.
[x] [dtl] **deploytool** — `tui` (local install into `$VIRTUAL_ENV`, with
    `VERIFY_INSTALL`), `prod` (`tui` then `repo`: rsync to `$(REPO_DEST)`,
    default `/srv/repo/deploytool/`), `stage`, `check`, `repo`, `pypi`,
    `testpypi`. `prod`, `pypi`, and `testpypi` are opt-in: never auto-expanded
    by a dependency walk, and `pypi`/`testpypi` never count toward a bare-name
    auto-pick. A bare `deploy deploytool` is now ambiguous (lists the subs).
    `SOURCE_BASE` reads `DEPLOYTOOL_SOURCE_BASE`.
    - Credentials: `testpypi` and `pypi` read `TWINE_USERNAME=__token__` and
      `TWINE_PASSWORD` from the environment. No token is stored in this repo.
      A TestPyPI token is needed before `make testpypi` can run.
    - Blocking before first real upload: confirm `deploytool` is free on
      PyPI. Upload targets also require `PYPI_CONFIRM=1`.
    - Shape and opt-in rules are pinned by `tests/test_deploy_deploytool_subs.py`.
    - Bare `deploy deploytool` is now ambiguous (`prod` counts toward it).
      Callers must name a sub.
    - `twine check` warns: this package has no README and no long
      description, so the PyPI page would be empty. Add a README before
      the first upload.
[ ] [emp] **empyre** — bare `make deploy`. Makefile 31 lines.
[x] [gdn] **getdate_next** (`f3f2b98`, `23e5134` on `prep-pypi`) — `tui`
    (`deploy-tui`, `GETDATE_SOURCE=local|pypi|<spec>`), `prod`-free; `pypi` and
    `testpypi` are opt-in (`PYPI_CONFIRM=1`, `TWINE_*` env). `repo` publishes to
    `$(REPO_DEST)` only. No hard-coded host paths. Removed the `venv` alias
    (`tui` runs `deploy-tui`). Dependency on `getdate-next` in
    `bbsengine6/py/pyproject.toml` is kept on purpose. Not yet pushed or merged
    from `prep-pypi`. Name check on PyPI still pending before any `pypi` upload.
[x] [lrt] **letteredolive** — `TARGETS` is `venv`, `prod`. `VENV_LAYOUT` is
    `/home/zoid6/venv`, so `deploy letteredolive.venv` installs there without a
    `--prefix`. Its Makefile reads `DEPLOY_PREFIX` (see CHANGELOG). Open: the
    install must run as `zoid6` (`sudo -u zoid6`), because only `zoid6` writes the venv.
[x] [mcf] **postoffice** (checkout: `mistermcfeely`) — `TARGETS` is `venv`,
    `tui`; the legacy checkout name aliases to the package name.
    `VENV_LAYOUT` defaults to `/home/zoid6/venv`, with `--prefix` overriding it.
    Its `venv` target builds/installs only the Postoffice wheel; the zoid6 venv
    owns BBS Engine and shared runtime dependencies.
[x] [min] **minotaur host operations** — explicit `postfix` and `cyrus`
    config targets live under `zoidlan/minotaur/`, separate from Postoffice's
    Python package deployment.
[ ] [mdr] **murdermotel** — bare `make deploy`. Makefile 35 lines.
[x] [teo] **teos** (`dc7e248`) — `stage` and `prod` are the real targets;
    `deploy`, `deploy-www`, `deploy-engine` kept as aliases until
    `lib.py` is updated. Makefile 47 lines.
[x] [zd6] **zoid6** — `prod` (stage + push zoid6 tree and shared chrome), `stage`
    (local), `shared`, `deploy` (alias to `prod`), `deploy-www`, `deploy-tui`,
    `deploy-prod` (sudo FHS install, kept as-is). Removed the `--dry-run` rsync
    from `markdown`; removed the duplicate php stage; removed the `art` step in
    `shared/skin` (no such directory; its `-` prefix hid the failure). Still open:
    move FHS / user-mode / PREPARE_BUILD into `ops.mk` (not done here).
[x] [zof] **zoidoffice** (`7df8087`) — `deploy-www` failed with "No rule to
    make target 'repo'" because `repo` is defined only in `src/`. Now runs
    build once, then `$(MAKE) -C src repo`, then `rename-sdist sign`.

### Not yet in deploytool

Project folders under `/home/opencode/data/work/` that are git repos with a
GitHub remote but have no entry in `DEPENDENCIES`. Adding one means a
`DEPENDENCIES` entry, plus `TARGETS` once the Makefile has real deploy rules.
Nothing here is added to `lib.py` yet.

[ ] [bs5] **bbsengine5** (`git@github.com:jonez734/bbsengine5.git`) — Makefile
    has `prod`, `www`, `release`, `handbook`, `sql`, `apidocs`, `push`. Older
    engine; check whether it still deploys before adding. Makefile 92 lines.
[ ] [mny] **moneyday** (`git@github.com:jonez734/moneyday.git`) — Makefile has
    `prod`, `push`. No `tui`/`www`. Makefile 43 lines.
[ ] [sib] **setupimagebbs** (`git@github.com:jonez734/setupimagebbs.git`) —
    Makefile has only `all`/`clean`; nothing to deploy yet. Makefile 5 lines.
[ ] [soc] **socrates** (`git@github.com:jonez734/socrates.git`) — Makefile has
    `build`, `sdist`, `version`, `prod`. Python package; likely a `tui` sub.
    Makefile 30 lines.
[ ] [stl] **soctools** (`git@github.com:jonez734/soctools.git`) — Makefile has
    only `prod`; very small. Makefile 7 lines.
[ ] [vul] **vulcan** (`git@github.com:jonez734/vulcan.git`) — Makefile has
    `version`, `backup`; no deploy target. Makefile 17 lines.
[ ] [zdl] **zoidlan** (`git@github.com:jonez734/zoidlan.git`) — no Makefile.
    Needs one before it can be deployed.

Known pre-existing test failures (5 total, not caused by this work):
bbsengine6 engine/www pins (5: `test_deploy_bbsengine6_engine.py` x2,
`test_deploy_bbsengine6_www.py` x3).
The `bed` `deploy-tui` item passes now. Run with
`PYTHONPATH=src python -m pytest tests`.

Sister projects under `/home/opencode/data/work/` (e.g. `bed/`,
`bbsengine6/`, `casino/`) are siblings of `deploytool/` in the
same monorepo on disk; they each have their own publish workflow
and are not in scope for this repo's docs beyond what `lib.py`
references.

[x] Default sub-target semantics. Resolved 2026-08-20: `deploy <project>`
    with no sub no longer picks `targets[0]` — it runs every sub in
    `TARGETS`. `TARGETS` at `src/deploytool/lib.py:96-106` is
    now an ordered list of subs to deploy, not a default-and-alternates
    registry. Caller can still pin a single sub (`deploy foo.tui`) to
    restrict.

    ```
    "zoid6":       ["www", "tui", "prod"]  # prod opt-in (sudo umbrella, alias for install-fhs)
    "teos":        ["www", "tui"]
    "achilles":    ["www", "tui"]
    "casino":      ["tui", "www"]
    "article2":    ["www", "tui"]
    "backuptools": ["www", "tui"]
    "deploytool":  ["tui"]
    "zoidoffice":  ["tui"]
    "bed":         ["tui", "venv", "prod"]  # tui aliased to venv; prod opt-in
    "bbsengine6":  ["tui", "www"]   # new entry; was implicit www via bare deploy
    ```

    **Exception:** `prod` is opt-in — auto-expanded `prod` is dropped from
    the deploy at `src/deploytool/lib.py:296` unless the user
    (or a transitive explicit dep) named it. `prod` is the sudo umbrella
    install for bed (`bed/Makefile:220-221`) and zoid6 (`zoid6/src/Makefile`
    `deploy-prod: install-fhs`) and shouldn't run by default. `deploy
    bed` runs `tui`+`venv`; `deploy bed.prod` runs just `prod`;
    `deploy bed.tui bed.prod` runs both. Same for `deploy zoid6` (auto-
    drops `prod`) vs `deploy zoid6.prod` (explicit).

    Audit each project's Makefile (especially www-only ones like
    `teos/Makefile:29` and `murdermotel/Makefile:35`) for what its
    `deploy-tui` target actually does — the new semantics mean
    `deploy teos` now triggers a wheel install the caller didn't expect.

[x] `resolve()` collapsed multiple sub-targets of the same project to the
    last one in a single deploy call. Resolved 2026-08-20 by changing
    `project_info` from `dict[str, str]` to `dict[str, list[str]]` in
    `src/deploytool/lib.py:176-263` and rebuilding the topo
    sort to seed one `visit()` call per requested sub. Plus a second
    dedup pass after `MAKE_TARGET_ALIASES` resolution so `bed.tui` and
    `bed.venv` (which both resolve to `deploy-venv`) don't double-run.
    Verify by re-running `deploy --dry-run article2.tui article2.www`
    and expecting `bbsengine6.tui, bbsengine6.www, article2.tui,
    article2.www`.

[ ] `VENV_LAYOUT` at `src/deploytool/lib.py:55-70` hardcodes
    `/var/lib/zoid6/venv` for six packages whose Makefiles do NOT
    actually install there. The registry is documentation-only (per
    `lib.py:53-54`: "Registry only: deploytool does not plumb venv
    vars into `make`; per-project Makefile defaults and `pip` handle
    venv targeting"), so the hardcoded value misleads anyone reading
    the registry about where these packages land on a `deploy` call.

    Change these six entries from `"/var/lib/zoid6/venv"` to the
    `VENV_USER` sentinel already used by `backuptools` and
    `deploytool` at `lib.py:68-69`:

      - `"casino"`        — `casino/Makefile:104` `deploy-tui: install`
                            runs `pip install -e .` against the active
                            venv. Casino has no `VENV_DIR`.
      - `"teos"`          — `teos/Makefile:29` `deploy: deploy-www` is
                            www-only (blurbs + rsync). No Python install.
      - `"murdermotel"`   — `murdermotel/Makefile:35` `deploy: www` is
                            www-only.
      - `"empyre"`        — `empyre/Makefile:29` `deploy: version` is
                            a version bump. No install path.
      - `"letteredolive"` — `letteredolive/Makefile:38` `deploy: build`
                            is a build step. No install path.
      - `"zoidoffice"`    — `zoidoffice/Makefile:34`
                            `deploy-tui: build` runs
                            `$(MAKE) -C src install`, which is
                            `pip install -e .` against the active venv.

    Leave as-is (each has a real reason to target
    `/var/lib/zoid6/venv`):

      - `"zoid6"` — matches zoid6's own deploy conventions.

    Note: `"mistermcfeely"` previously sat in this group too because
    `mistermcfeely/Makefile:73` set `VENV_DIR ?= /var/lib/zoid6/venv`.
    That decision is reversed — `mistermcfeely` is moving to a
    per-service venv (`/var/lib/mistermcfeely/venv`) matching `bed`,
    tracked under "Deploy targets and venv layout (per-service, like
    bed)" in `mistermcfeely/TODO.md`. Once that lands, the deploytool
    `VENV_LAYOUT` entry for `mistermcfeely` should change from
    `"/var/lib/zoid6/venv"` to `"/var/lib/mistermcfeely/venv"` to
    match the new Makefile default.

    Verification: `git diff src/deploytool/lib.py` shows
    six `"/var/lib/zoid6/venv"` → `VENV_USER` substitutions plus the
    sentinel comment at `lib.py:49-50`, nothing else.

[ ] `VENV_LAYOUT` cannot express sub-target variation, so the
    `bbsengine6` and `achilles` entries are wrong on the sub-targets
    that don't install Python:

      - `bbsengine6.tui` — `bbsengine6/Makefile:172`
        `deploy-tui: $(MAKE) -C py/src install` runs `pip install -e
        .` against the active venv (active at deploy time). Should
        resolve like the six above (VENV_USER).
      - `bbsengine6.www` — `bbsengine6/Makefile:160`
        `deploy-www: deploy` is rsync of www files, no Python install
        at all. Should not appear in VENV_LAYOUT.
      - `achilles.www` — `achilles/Makefile:59` `deploy: www` is
        www-only. Same.
      - `achilles.tui` — `achilles/Makefile` defines no `deploy-tui`
        target as of this writing; verify before assuming.

    The current entry `"bbsengine6": "/var/lib/zoid6/venv"` is
    accidentally right only because `bbsengine6` is pulled in as a
    transitive dep of `zoid6.tui` (per `CONDITIONAL_DEPENDENCIES` at
    `lib.py:74-78`), where the active venv IS `/var/lib/zoid6/venv`.
    Standalone `deploy bbsengine6.tui` would target whatever venv is
    active at deploy time — different behavior than the registry
    claims.

    Fix options (pick one):

      (a) Remove `"bbsengine6"` and `"achilles"` from `VENV_LAYOUT`
          entirely; let them default to `VENV_USER`. Simplest.
      (b) Extend the registry to be sub-target aware, e.g.
          `VENV_LAYOUT["bbsengine6"] = {"tui": VENV_USER, "www":
          None}`. Requires changing the type of `VENV_LAYOUT` and
          updating `get_venv_layout` at `lib.py:112-126` to consult
          the requested sub.

    Default to option (a) unless a future ticket needs (b).

    Verification: `deploytool --dry-run bbsengine6.tui` and
    `deploytool --dry-run bbsengine6.www` both produce the right
    `make` invocations from `bbsengine6/Makefile`, and the registry
    no longer claims `bbsengine6` lives in `/var/lib/zoid6/venv`.

[ ] The docstring at `src/deploytool/lib.py:49-54`
    explains `VENV_USER` and `VENV_LAYOUT` but does not warn the
    reader that the registry values are claims about where each
    project installs, which may not match the per-project Makefile
    reality (see the two preceding TODO entries for six stale
    entries and two sub-target-aware entries).

    Tighten the comment so a future maintainer reading `VENV_LAYOUT`
    understands:

      1. Each value is a CLAIM about the per-project Makefile's
         default `VENV_DIR` / `pip` target, not a deployment
         instruction. The registry is informational.
      2. `VENV_USER` means "no claim — defer to the active venv at
         deploy time." Use it for any project whose Makefile has no
         `VENV_DIR` and runs `pip install -e .` against `$VIRTUAL_ENV`
         / `$(PYTHON)`.
      3. If a project's Makefile defines multiple sub-targets with
         different install paths (see bbsengine6 above), prefer
         `VENV_USER` and document the sub-target split in that
         project's Makefile comment rather than encoding it in the
         registry.

    Suggested replacement text (replace `lib.py:49-54`):

    ```
    # Sentinel: "the user's active venv", resolved at runtime by
    # get_venv_layout(). Use this for any project whose Makefile
    # runs `pip install` against $(PYTHON) without an explicit
    # VENV_DIR.
    VENV_USER = None

    # Venv registry (project -> venv path). Registry only: deploytool
    # does not plumb venv vars into `make`; per-project Makefile
    # defaults and `pip` handle venv targeting. Each entry should
    # reflect what the project's Makefile actually does on its deploy
    # target — do NOT hardcode `/var/lib/<x>/venv` for a project
    # unless you have verified its Makefile agrees. Projects not
    # listed default to VENV_USER.
    VENV_LAYOUT = { ... }
    ```

    Verification: re-read the diff for `lib.py:49-54` and confirm
    (a) the new wording is consistent with the refactor in the two
    preceding TODO entries, and (b) no other docstring in the file
    contradicts it.

# Phase 0: standardize wheel output to `/srv/repo/<project>/`

`make build` currently writes wheels to each project's local `dist/`
(or `../dist/` from subdirs). Standardize the output to
`/srv/repo/<project>/<project>-*.whl` so all three projects share one
predictable location, the dir is setgid-`repo` so newly-dropped wheels
inherit correct group ownership, and Phase 1's `deploy` can install
from a known path.

## Destination and mechanics

[ ] **Single canonical path**: `/srv/repo/<project>/` (per-project
    subdir under `/srv/repo/`). Top-level `OUTDIR = /srv/repo/$(PROJECT)/`
    in each project's top-level Makefile. Same var in sub-Makefiles.

[ ] **Build via `python -m build --outdir $(OUTDIR)`** — drops the
    wheel straight into `/srv/repo/<project>/`. No rsync step. Build
    runner is `jam` (only user in the `repo` group), so newly-dropped
    wheels are owned `repo:repo` from the start.

[ ] **`/srv/repo/` perms**: `chgrp repo /srv/repo; chmod 2775 /srv/repo`.
    Setgid + group write so any subdir created under it inherits the
    `repo` group, and any wheel dropped into a subdir inherits group
    ownership.

[ ] **`/srv/repo/<project>/` perms**: `chgrp repo; chmod 2775`. Same
    setgid inheritance.

## Idempotent helper targets

`make build` must safely fix perms on every run, not just the first,
because perms can drift (manual edits, accidental `chmod`, etc.).
Add helpers to each top-level Makefile:

[ ] **`ensure-repo`** — guard with
    `stat -c '%G' /srv/repo | grep -qx repo` and
    `stat -c '%a' /srv/repo | grep -q '^2775$'`. Only runs
    `sudo chgrp` / `sudo chmod` if those checks fail. No-op when
    perms already correct.

[ ] **`ensure-build-dir: ensure-repo`** — `mkdir -p
    /srv/repo/$(PROJECT)/` then same `stat | grep` guards on
    `/srv/repo/$(PROJECT)/`. Idempotent.

[ ] **`build: version ensure-build-dir`** — depends on
    `ensure-build-dir` so perms are guaranteed correct before the
    build runs.

## Per-Makefile changes (8 files)

[ ] **`bed/Makefile`** (top-level) — add `ensure-repo`,
    `ensure-build-dir`. Update `.PHONY`. `build` body becomes
    `$(MAKE) ensure-build-dir` then
    `$(PYTHON) -m build --outdir $(OUTDIR)`. Already has
    `OUTDIR = /srv/repo/$(PROJECT)/`.

[ ] **`bed/src/Makefile`** — remove sub-level `build` target
    (lines 27-28). Update `.PHONY`. Update `OUTDIR` from
    `../dist/ # /srv/repo/$(PROJECT)/` to `/srv/repo/$(PROJECT)/`.
    Drop the TODO at line 54. `release:` (line 46) becomes
    `release: ; $(MAKE) -C .. release`.

[ ] **`bbsengine6/Makefile`** (top-level) — add
    `OUTDIR = /srv/repo/$(PROJECT)/` (after `PROJECT` at line 5).
    Add `version`, `rename-sdist`, `sign`, `wheel-release`, plus
    the two `ensure-*` helpers and a `build` target. Update `.PHONY`.
    **Leave `release` tarball target (lines 62-79) and
    `PROJECTRELEASEDIR` (line 9) untouched.**

[ ] **`bbsengine6/py/Makefile`** — add `OUTDIR =
    /srv/repo/$(PROJECT)/` only (already no build target).

[ ] **`bbsengine6/py/src/Makefile`** — remove sub-level `build`
    target. Update `.PHONY`. Update `OUTDIR` to
    `/srv/repo/$(PROJECT)/`. `release:` (line 33) becomes
    `release: ; $(MAKE) -C ../.. wheel-release` (delegates to top
    because top-level `release` is the unrelated tarball target).

[ ] **`casino/Makefile`** (top-level) — add `OUTDIR =
    /srv/repo/$(PROJECT)/` (around line 23). Add `rename-sdist`,
    `sign`, `release` targets (parallels bed top-level). Add
    `ensure-repo`, `ensure-build-dir` helpers. `build` and `sdist`
    bodies use `$(OUTDIR)` and depend on `ensure-build-dir`. Update
    `.PHONY` and `help` text.

[ ] **`casino/src/Makefile`** — add `PROJECT = casino` and
    `OUTDIR = /srv/repo/$(PROJECT)/` declarations (currently has
    only `all:` and `clean:`). Future-proofs sub-Makefile.

[ ] **`casino/src/casino/Makefile`** — remove sub-level `build`
    target. Update `.PHONY`. Update `OUTDIR` from `dist` to
    `/srv/repo/$(PROJECT)/`. Drop TODO at line 72. `release:` (line
    54) becomes `release: ; $(MAKE) -C ../.. release`.

## Verification

[ ] **Dry-run** each project's `make build`: `make -n build` shows
    `$(MAKE) ensure-build-dir` then
    `$(PYTHON) -m build --outdir /srv/repo/$(PROJECT)/`.

[ ] **Real run as `jam`**: `sudo -u jam make build` in each
    project, then `ls -l /srv/repo/<project>/` shows new wheel
    owned `repo:repo`, mode `0664` (inherited from setgid).

[ ] **Perms check**: `stat -c '%a %U %G' /srv/repo/` returns
    `2775 root repo`. Same for `/srv/repo/<project>/`.

[ ] **Idempotency**: run `make build` twice in a row, second run
    should be a no-op for the helper targets (stat checks pass).

[ ] **Cleanup**: `rm -rf bed/dist/ bbsengine6/dist/ casino/dist/`
    (all gitignored). `git status` shows only Makefile changes.

## Out of scope (Phase 2, deferred)

[ ] **Phase 2**: introduce `/srv/repo/<project>/dist/` subdir so
    wheels live one level deeper. Separate future change.
[ ] **Migration of pre-existing wheels** under `/srv/repo/bed/` and
    `/srv/repo/bbsengine6/`: leave them where they are.
[ ] **`bbsengine6/Makefile:PROJECTRELEASEDIR`** and the existing
    `release` tarball target: untouched.

## Phase 0 addendum: zoidoffice OUTDIR migration

Added 2026-08-20 to bring `zoidoffice` in line with the bed/bbsengine6/
casino migration to `/srv/repo/<project>/`. Same pattern as the existing
Phase 0 entries above. Prerequisite for the wider `--editable` wheel-
install path in Phase 2 (zoidoffice's `install` target needs a wheel to
install when `DEPLOY_EDITABLE` is unset).

[x] **`zoidoffice/Makefile`** (top-level) — update `OUTDIR` from
    `$(CURDIR)/dist/` (line 2) to `/srv/repo/$(PROJECT)/`. Add
    `ensure-repo`, `ensure-build-dir` helpers (parallels
    `bed/Makefile:73-82`). Update `.PHONY` (line 7) to list them.
    `build` (line 15) becomes `build: version ensure-build-dir`
    so perms are guaranteed before the build runs.

[x] **`zoidoffice/src/Makefile`** — update `OUTDIR` from
    `../dist/` (line 2) to `/srv/repo/$(PROJECT)/`. Build target
    (line 12-13) unchanged (delegated from top-level).

[x] **Verification**:
    - `make -n build` in `zoidoffice/` shows `ensure-build-dir`
      then `$(MAKE) -C src build` then
      `python3 -m build --outdir /srv/repo/zoidoffice/`.
      Confirmed 2026-08-20.
    - Real run as `jam`: not run yet (requires `sudo -u jam` and
      the `/srv/repo/zoidoffice/` dir to be chgrp'd to `repo`,
      which the `ensure-build-dir` helper will do on first
      invocation). Re-run with `sudo -u jam make build` once
      Phase 0's other projects are similarly exercised, then
      verify `ls -l /srv/repo/zoidoffice/` shows the new wheel
      owned `repo:repo`, mode `0664`.

# Phase 1: `deploy` wheel-install + `--editable` flag

Phase 1 flips the Python-installing `deploy-tui` targets across the
relevant Makefiles to install the wheel that `make build` produces
(which after Phase 0 lands in `/srv/repo/<project>/<project>-*.whl`,
or in deploytool's case `dist/<project>-*.whl`), and adds an
`--editable` flag so the install mode can be toggled between wheel
and editable. **Phase 0 must land first** — these install paths
depend on it.

Covers the projects with Python-installing `deploy-tui` targets:
`bbsengine6`, `bed`, `casino`, `zoid6`, and the `deploytool`
self-install (`deploytool.tui`). See Phase 2 for the remaining
Makefile set (`zoidoffice`, `getdate_next`, `backuptools`).

**Status (2026-08-20): deploytool side complete; per-project
Makefiles complete (bbsengine6, bed, casino, zoid6, deploytool).
Bed deploy-venv still uses inline `python -m build` to `/tmp/bed-$$/`
rather than the Phase 0 `/srv/repo/bed/` wheel — that's a Phase 0
question, left as a separate item below.**

## Install pattern: explicit single wheel

The install target must hand `pip` one explicit wheel filename, not
a glob. The chosen recipe globs `$(OUTDIR)/$(PROJECT)-*.whl` (where
`$(PROJECT)` is the package name from `pyproject.toml`, **not** the
top-level Makefile's `$(VERSION)` shell var) and picks the newest
entry via `ls -t | head -1` at recipe execution time (after `build`
has dropped the wheel):

```make
deploy-tui: build
ifeq ($(DEPLOY_EDITABLE),1)
	$(PIP) install --no-cache-dir -e .
	-rm -rf src/$(PROJECT).egg-info
else
	@WHEEL=$$(ls -t $(OUTDIR)/$(PROJECT)-*.whl 2>/dev/null | head -1); \
	if [ -z "$$WHEEL" ]; then \
		echo "no wheel matching $(PROJECT)-*.whl in $(OUTDIR)" >&2; \
		exit 1; \
	fi; \
	$(PIP) install --no-cache-dir $$WHEEL
endif
```

- The glob omits the version stamp because the wheel filename
  embeds the version from `pyproject.toml`'s
  `[tool.setuptools.dynamic] version = ...` (typically read from
  `src/<package>/_version.py`, which the `version:` target writes
  fresh at build time). Top-level Makefiles' `$(VERSION)` is often
  a separate semantic version (e.g. bbsengine6 sets `VERSION = 6`)
  and does **not** match the wheel filename.
- `ls -t | head -1` sorts by mtime so the most recently built wheel
  wins — robust to multiple wheels accumulating in `/srv/repo/`
  over time (Phase 0 lands wheels there, not in `/tmp`).
- `ls -t | head -1` runs at recipe time (after `build` has dropped
  the wheel) — avoids stale-file or empty-glob issues from Make's
  parse-time variable expansion.
- Loud error message if the wheel isn't there, instead of pip
  silently failing.
- The `DEPLOY_EDITABLE=1` branch bypasses the wheel entirely and
  uses `pip install -e .` against the source tree. Editable
  installs are independent of `OUTDIR` — the source is the
  source tree, the wheel path is irrelevant.

## Per-project Makefiles: install the built wheel

[x] **bbsengine6/Makefile** — `deploy-tui` (line 215) now depends on
    `build` and delegates to `py/src/Makefile deploy-tui` with
    `DEPLOY_EDITABLE` forwarded. The inner `py/src/Makefile:22-32`
    `deploy-tui` target uses the explicit-wheel recipe (picks the
    newest wheel in `$(OUTDIR)` via `ls -t | head -1`) by default,
    or `pip install -e .` in editable mode. Wheel filename comes
    from `_version.py` written by the `version:` target
    (`py/src/Makefile:60-62`), not from top-level `$(VERSION)`
    (which is `6`), so the glob is
    `/srv/repo/bbsengine6/bbsengine6-*.whl` rather than
    `bbsengine6-$(VERSION)-*.whl`.

[ ] **bed/Makefile** — `deploy` (line 296) is `deploy: deploy-venv`,
    where `deploy-venv` (line 270-286) builds wheels for `bbsengine6`
    and `bed` itself into `/tmp/bed-$$/` then installs them into
    the active venv. (`getdate_next` is no longer built inline —
    pip resolves it as a transitive runtime dep of bbsengine6 via
    `bbsengine6/py/pyproject.toml`.) After Phase 0, the bed wheel
    produced by top-level `make build` lives at
    `/srv/repo/bed/bed-*.whl`. Confirm that
    `deploy-venv`'s inline `build --wheel` matches Phase 0's
    `make build` output, so `deploy` does not build a duplicate
    wheel into `/tmp/bed-$$/`. If the inline build is kept, factor
    it into the top-level `build` target so there is one source of
    truth for the bed wheel path.
    *(Phase 0 scope; not addressed in the Phase 1 work.)*

[x] **casino/Makefile** — `deploy-tui: build` (line 142) now uses the
    explicit-wheel recipe (picks the newest wheel in `$(OUTDIR)`
    via `ls -t | head -1`) by default, or `pip install -e .` in
    editable mode. The wheel is at
    `/srv/repo/casino/casino-*.whl` (package name from
    `pyproject.toml:6`); version comes from
    `src/casino/_version.py`.

[x] **zoid6/Makefile** — `deploy-tui` (top-level `Makefile:79-80`)
    delegates to `src/Makefile deploy-tui`. The inner `src/Makefile`
    `deploy-tui` (line 153) is now `deploy-tui: build` with the
    ifeq switch — default uses the explicit-wheel recipe
    (`pip install /srv/repo/zoid6/zoid6-*.whl`); `DEPLOY_EDITABLE=1`
    uses `pip install -e .` against the source tree.
    Note: the previous shape (`deploy-tui: install`, where
    `install` is always editable via `pip install -e .`) was
    **always** editable — the new default of "install from wheel"
    is a real behavior change for `zoid6.tui` deployments run
    without `--editable`. `zoid6.prod` (which delegates to
    `install-fhs` → `/var/lib/zoid6/venv`) is unaffected.

## `deploy --editable` — editable install

[x] **src/deploytool/lib.py** — add `--editable` to
    `buildargs()` (ArgumentParser). When set, the per-project Makefile
    should install in editable mode (`pip install -e ...`) so edits
    in the source tree are picked up on next interpreter start without
    a rebuild + reinstall.

[x] **src/deploytool/lib.py** — `run_make_deploy`
    propagates `--editable` to `make` via env var
    **`DEPLOY_EDITABLE=1`** so each per-project Makefile can swap
    `pip install $$WHEEL` for `pip install -e <source-tree>`.
    `--editable` is independent of `OUTDIR`: the editable install path
    is the source tree, not `/srv/repo/`.

[x] **bbsengine6/Makefile** — honor `DEPLOY_EDITABLE=1`: when set,
    install via `pip install -e py/`; when unset, install the
    wheel via the explicit-wheel recipe. Implemented in
    `py/src/Makefile:11-32` (the inner `deploy-tui` target that
    the outer `bbsengine6/Makefile:215` delegates to).

[x] **bed/Makefile** — honor `DEPLOY_EDITABLE=1`. **Rename the
    existing `DEV` var to `EDITABLE`** at `bed/Makefile:51-66`
    (the ifeq/else ifeq/else cascade above `clean-egg-info`);
    `EDITABLE=1` short-circuits the wheel-build path and runs
    `$(MAKE) -C src install` (editable) into the **active** venv.
    Also accept `DEPLOY_EDITABLE` as a synonym (set by
    `deploytool --editable`) and keep `DEV=1` as a legacy alias
    for one release. The behavior change vs. the previous `DEV=1`
    form — editable mode now installs into the **active** venv
    rather than `/var/lib/bed/venv` — is documented in the
    comment block above the cascade
    (`bed/Makefile:39-50`).

[x] **casino/Makefile** — honor `DEPLOY_EDITABLE=1`: when set,
    install via `pip install -e .` from the project root; when
    unset, install the wheel via the explicit-wheel recipe.
    Implemented at `casino/Makefile:135-156` (the new
    `deploy-tui: build` target with the ifeq-wrapped install
    recipe).

[x] **zoid6/Makefile** — honor `DEPLOY_EDITABLE=1`. Implemented
    at `src/Makefile:153-172`: `deploy-tui: build` with the ifeq
    switch — default uses the explicit-wheel recipe
    (`pip install /srv/repo/zoid6/zoid6-*.whl`),
    `DEPLOY_EDITABLE=1` uses `pip install -e .` against the
    source tree. The top-level `zoid6/Makefile:79-80` `deploy-tui`
    target is unchanged (it still delegates to `src/Makefile
    deploy-tui`); `zoid6/Makefile:82-83` `deploy-prod` delegates
    to `src/Makefile deploy-prod` and is also unchanged (it
    runs `install-fhs` → `/var/lib/zoid6/venv` regardless of
    `DEPLOY_EDITABLE`).

[x] **deploytool/Makefile** — honor `DEPLOY_EDITABLE=1` for the
    `deploytool.tui` self-install. Implemented at
    `Makefile:38-60`: `install: build` now has an ifeq switch —
    default uses the precomputed `$(WHEEL)` from `dist/`
    (deploytool's local `OUTDIR`, not `/srv/repo/deploytool/`),
    `DEPLOY_EDITABLE=1` uses `cd src && pip install -e .` against
    the source tree.

### Per-sub-target semantics for `--editable`

| Project.sub            | `--editable` set              | `--editable` unset                          |
|------------------------|-------------------------------|---------------------------------------------|
| `bbsengine6.tui`       | `pip install -e py/`          | Wheel from `/srv/repo/bbsengine6/`          |
| `bbsengine6.www`       | rsync only (no-op)            | rsync only (no-op)                          |
| `bed.tui` / `bed.venv` / `bed` | Editable into active venv | Wheel into active venv (`deploy-venv` uses `$(VIRTUAL_ENV)/bin/pip`) |
| `bed.prod`             | sudo umbrella, no-op          | sudo umbrella, no-op (uses `install-fhs` → `/var/lib/bed/venv`) |
| `casino.tui`           | `pip install -e .`            | Wheel from `/srv/repo/casino/`              |
| `casino.www`           | rsync only (no-op)            | rsync only (no-op)                          |
| `zoid6.tui`            | `pip install -e .`            | Wheel from `/srv/repo/zoid6/`               |
| `zoid6.www`            | rsync only (no-op)            | rsync only (no-op)                          |
| `zoid6.prod`           | sudo umbrella, no-op          | sudo umbrella, no-op (uses `install-fhs` → `/var/lib/zoid6/venv`) |
| `deploytool.tui`       | Editable into active venv     | Wheel from local `dist/` (deploytool's `OUTDIR` is `dist/`, not `/srv/repo/deploytool/`) |

[x] **Verification** (dry-run inspection):
    - `deploy --dry-run bbsengine6.tui`           → `make -C bbsengine6 deploy-tui`; inner Makefile shows `pip install /srv/repo/bbsengine6/bbsengine6-*.whl`
    - `deploy --dry-run --editable bbsengine6.tui` → `DEPLOY_EDITABLE=1 make -C bbsengine6 deploy-tui`; inner Makefile shows `cd py && pip install -e .`
    - `deploy --dry-run bed`                      → `make -C bed deploy-venv`; shows `pip install /tmp/bed-$/*.whl` (still inline; Phase 0)
    - `deploy --dry-run --editable bed`           → `DEPLOY_EDITABLE=1 make -C bed deploy-venv`; shows `cd .. && pip install -e .` (active venv)
    - `deploy --dry-run casino.tui`               → `make -C casino deploy-tui`; shows `pip install /srv/repo/casino/casino-*.whl`
    - `deploy --dry-run --editable casino.tui`    → `DEPLOY_EDITABLE=1 make -C casino deploy-tui`; shows `pip install -e .`
    - `deploy --dry-run zoid6.tui`                → `make -C zoid6 deploy-tui` → `make -C zoid6/src deploy-tui`; shows `pip install /srv/repo/zoid6/zoid6-*.whl`
    - `deploy --dry-run --editable zoid6.tui`     → `DEPLOY_EDITABLE=1 make -C zoid6 deploy-tui` → `DEPLOY_EDITABLE=1 make -C zoid6/src deploy-tui`; shows `pip install -e .`
    - `deploy --dry-run zoid6.prod`               → `make -C zoid6 deploy-prod` → `make -C zoid6/src deploy-prod ...`; runs `install-fhs` regardless of `DEPLOY_EDITABLE`
    - `deploy --dry-run --editable bbsengine6.www` → `DEPLOY_EDITABLE=1 make -C bbsengine6 deploy-www` (www-only no-op; no `pip install` line — verified separately by reading `bbsengine6/Makefile:deploy-www`)
    - `DEPLOY_EDITABLE=1` in shell but no `--editable` flag → deploytool strips the env var; per-project Makefile falls back to wheel install (env-handling strictness verified).

[x] **Update `VENV_LAYOUT`** in
    `src/deploytool/lib.py:55-70` once the Makefiles
    settle — the entries for `bbsengine6`, `bed`, `casino`,
    `zoid6`, and `deploytool` should reflect what the new
    `deploy-tui` / `deploy` targets actually do (e.g. `bed`
    may drop its per-service venv in dev mode in favor of
    the active venv).

[ ] [teos] **teos.tui has no make target.** `TARGETS["teos"]` lists `tui`, but
    `teos/Makefile` has no `tui` rule and `MAKE_TARGET_ALIASES` has no
    `("teos", "tui")` entry, so `deploy teos.tui` fails. Found by an exact
    rule-name check of every TARGETS entry. Fix in a future session: add a
    `tui` rule to teos, or drop `tui` from `TARGETS["teos"]`.

## Build cleanup and changed-only wheel build (open)

Goal: no `Permission denied` when `jam` deploys and then `zoid6` deploys. A successful deploy removes the `build/` and
`build.stale.*` trees it created, and `deploy zoid6.venv` / `zoid6.wheels` rebuild the wheels only when the repo has
changed since the staged manifest was built.

- [x] Cleanup: after every step succeeds, remove `build/` and `build.stale.*` under each named project and dependency tree
      (`cleanup_build_dirs` in `lib.py`, called from `main.py` before `deploy complete`). Test: `test_deploy_build_cleanup.py`.
- [x] Cleanup never changes a mode or an owner. An entry owned by another account is reported with that owner's command, and
      the deploy still completes.
- [x] Abort keeps `build/` for debugging.
- [x] `--keep-build` disables cleanup.
- [x] Changed-only wheel build for `zoid6.venv` and `zoid6.wheels`: rebuild when HEAD is past the commit recorded in the staged
      manifest, skip otherwise. The build runs `build_zoid6_wheels.sh` with its scratch in `$TMPDIR`, after a check that
      `$TMPDIR` is writable. Test: `test_deploy_wheel_build.py`.
- [x] Dry run of `deploy zoid6.wheels` shows whether it would rebuild or skip.
- [ ] Redeploy deploytool into `/home/zoid6/venv` through the staged route, as `zoid6` (run by the operator).
- [ ] Verify: a `jam` deploy then a `zoid6` deploy, with no `Permission denied` from `build/` or `build.stale.*`.
- Known failing, not from this change: `tests/test_deploy_bed_tui.py::test_deploy_bed_tui_make_target_succeeds` fails on the untouched source too.
- Known limit: cleanup cannot remove a tree another account made unwritable by the group; it reports the owner's command.
- The first deploy after this change rebuilds, because the staged set predates the stamp (`zoid6-build.stamp`).
