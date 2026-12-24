import argparse
import getpass
import importlib.resources
import json
import os
import shutil
import re
import subprocess
import sys

from bbsengine6 import io, module

from deploytool._version import __version__


PACKAGENAME = "deploytool"
# Root directory containing the project checkouts. Overridable so the
# sysop can point deploytool elsewhere without editing this file.
SOURCE_BASE = os.environ.get("DEPLOYTOOL_SOURCE_BASE", "/home/opencode/data/work")
DEFAULT_HOST = "merlin"
# Cyrus IMAP lives on a different host than the Dovecot / BBS host.
# Used by the bbsengine6 auth install targets (which push to both
# hosts) and by the etc-postoffice install (which goes to CYRUS_HOST
# only). The CYRUS_HOST install is invoked via
# `deploy bbsengine6.cyrus-on-falcon --host CYRUS_HOST`.
CYRUS_HOST = "falcon"
DEFAULT_TIMEOUT_SECONDS = 600


class DeployFailed(Exception):
    """Raised when a deploy step (make subprocess or verify) exits non-zero.

    Carries the failing return code and the step's user-facing label so
    main() can surface a single, structured abort message and tests can
    assert on the failure without running real make.
    """

    def __init__(self, rc, label):
        self.rc = rc
        self.label = label
        super().__init__(f"deploy failed for {label} (rc={rc})")

# Projects that live outside {SOURCE_BASE}/{name}; resolved relative to SOURCE_BASE.
PROJECT_DIRS = {
    "article2": "yummyjam/article2",
    # Public Deploytool name is the distribution/package name; the checkout keeps its repository name.
    "postoffice": "mistermcfeely",
    # Host service configuration is maintained in the zoidlan host tree.
    "minotaur": "zoidlan/minotaur",
}

# (project, sub) pairs whose bare DEPENDENCIES edges are NOT followed. Their explicit
# CONDITIONAL_DEPENDENCIES edges say exactly what they need. bed.venv needs only
# bbsengine6.venv; the bare bbsengine6 edge would run bbsengine6's default sub (prod).
BARE_DEPS_SKIPPED_FOR = {("bed", "venv"), ("zoid6", "venv"), ("letteredolive", "venv"), ("aolbonics", "venv")}

# (project, sub) pairs whose make target runs as another account. zoid6.venv builds the venv in the
# zoid6 account's home, so it runs as zoid6 (the install-wheels target checks this).
RUN_AS = {
    ("zoid6", "venv"): "zoid6",
}

DEPENDENCIES = {
    "getdate_next": [],
    "bbsengine6": [],
    "zoid6": [ "bbsengine6"],
    "teos": ["bbsengine6", "zoid6"],
    "murdermotel": ["bbsengine6", "zoid6"],
    "moneyday": ["bbsengine6"],
    "playingcarddata": [],
    "empyre": ["bbsengine6", "zoid6"],
    "casino": ["bbsengine6", "bed"],
    "bed": ["bbsengine6"],
    "postoffice": [],
    "minotaur": [],
    "achilles": ["bbsengine6", "zoid6"],
    "asimov": ["bbsengine6", "zoid6"],
    "letteredolive": ["bbsengine6"],
    "zoidoffice": ["bbsengine6"],
    "article2": [],
    "backuptools": ["bbsengine6"],
    "deploytool": [],
    "atlas": [],
    # jargon's client needs bed; its sub-router needs zoid6 only on the host that runs the zoid6 daemon.
    "aolbonics": ["bed"],
}

ALIASES = {
    "mistermcfeely": "postoffice",
}

# Whole-target aliases: a bare name that expands to a full `project.sub`
# target. Applied before the `project.sub` split, so `deploy wwworg` is
# exactly `deploy bbsengine6.wwworg`. A `.sub` typed after the alias is
# not supported (it would be ambiguous).
SUB_ALIASES = {
    "wwworg": "bbsengine6.wwworg",
}

_ALIAS_PATTERNS = []

ALIAS_PATTERNS = [(re.compile(pattern), canonical) for pattern, canonical in _ALIAS_PATTERNS]

# Sentinel: "the user's active venv", resolved at runtime by get_venv_layout().
VENV_USER = None

# Venv registry (project -> venv path). Deploytool passes the selected path
# as DEPLOY_PREFIX to a project's venv/prod Make target; the Makefile decides
# how to install into it. Projects not listed default to VENV_USER.
VENV_LAYOUT = {
    # setupimagebbs installs into the calling user's venv by default; it is exempt from the --prefix requirement.
    "setupimagebbs": VENV_USER,
    # The zoid6 account owns its venv under its home; the daemon unit runs from here.
    "zoid6": "/home/zoid6/venv",
    # bed is listed (it installs into a managed venv) but has no fixed path: without
    # --prefix it uses the installer's active venv, resolved by get_venv_layout().
    "bed": VENV_USER,
    "bbsengine6": VENV_USER,
    # Bed-loaded programs use the zoid6 runtime venv.
    "murdermotel": "/home/zoid6/venv",
    # moneyday is loaded by the zoid6 bed's shell as a module, so it installs into that venv.
    "moneyday": "/home/zoid6/venv",
    # playingcarddata is installed into the zoid6 venv as the card art package asimov and casino read.
    "playingcarddata": "/home/zoid6/venv",
    # asimov is loaded by the zoid6 bed alongside its other modules, so it installs into that venv.
    "asimov": "/home/zoid6/venv",
    "empyre": "/home/zoid6/venv",
    "postoffice": "/home/zoid6/venv",
    "casino": VENV_USER,
    "letteredolive": "/home/zoid6/venv",
    # aolbonics installs into each BBS's active venv (or --prefix). Hosts that run the zoid6 daemon pass
    # --prefix /home/zoid6/venv; no host path is fixed here.
    "aolbonics": VENV_USER,
    "backuptools": VENV_USER,
    "deploytool": VENV_USER,
}

# `bed` is pulled in only for tui targets (the tui/WebSocket wheel requires
# bed); a www-only deploy should not force a bed rebuild.
# Sub-targets match down the chain: bed.tui -> bbsengine6.tui
# so every consumer of bbsengine6's tui build sees the same artifacts.
# `bed.tui` aliases to `deploy-venv` via MAKE_TARGET_ALIASES, so the make
# target is still `deploy-venv` — the sub name just keeps the topo chain
# self-describing.
#
# `getdate-next` is declared in `bbsengine6/py/pyproject.toml` as a
# runtime dep and is resolved by pip when bbsengine6 installs. deploytool
# does NOT orchestrate a separate `getdate_next` install — getdate_next's
# local source build lives in `getdate_next/Makefile deploy-venv` for
# developer/CI use, but the deploy chain doesn't call it.
CONDITIONAL_DEPENDENCIES = {
    "setupimagebbs": {"venv": [("bbsengine6", "venv")]},
    # Postoffice is a separate package installed into the zoid6-owned venv.
    # When deps are requested, let zoid6's own venv target prepare that env;
    # Postoffice itself only builds/installs its own wheel.
    "postoffice": {"venv": [("zoid6", "venv")]},
    "zoid6": {
        # Updated 2026-09-29 — bare-string "bbsengine6" replaced by
        # explicit ("bbsengine6", "prod"). The bare-string form relied
        # on transitive bare-base bbsengine6 resolving to the umbrella
        # `make -C bbsengine6 deploy` rule (which has no `deploy-` prefix
        # and isn't exposed as a TARGETS sub). Now that bbsengine6.prod
        # is a real sub with the umbrella alias, the explicit edge makes
        # the chain self-documenting and removes the implicit dependency
        # on DEPENDENCIES[zoid6]=["bbsengine6"] (kept for the bare-base
        # case but unused here).
        "www": [("bbsengine6", "prod")],
        "tui": [("bbsengine6", "tui"), ("bed", "tui")],
        # zoid6.venv installs the engine into the account's venv (bbsengine6's venv sub, not prod),
        # then syncs and installs the staged wheels.
        "venv": [("bbsengine6", "venv"), ("zoid6", "wheels")],
    },
    "casino": {
        # Updated 2026-09-29 — ("bbsengine6", "www") was an invalid edge:
        # bbsengine6 has no "www" sub (the legacy www sub was removed in
        # 2025 and replaced by wwworg/wwwcom). The resolver emitted it
        # anyway because visit() doesn't validate transitive edges, so
        # `make -C bbsengine6 deploy-www` ran at deploy time and errored
        # with "No rule to make target deploy-www". The chain was
        # effectively broken; replacing with ("bbsengine6", "prod") —
        # the new umbrella sub — fixes it.
        "www": [("bbsengine6", "prod")],
    },
    "article2": {
        "tui": [("bbsengine6", "tui")],
        # Same fix as casino.www above.
        "www": [("bbsengine6", "prod")],
    },
    "deploytool": {
        # deploytool.venv needs bbsengine6's local venv (the bare DEPENDENCIES["deploytool"] is empty).
        "venv": [("bbsengine6", "venv")],
    },
    "letteredolive": {
        # letteredolive.venv installs the engine locally via bbsengine6's venv target. The bare
        # DEPENDENCIES["letteredolive"] edge is skipped for venv (see BARE_DEPS_SKIPPED_FOR), so
        # bbsengine6.prod (the merlin rsync) never runs for a letteredolive venv install.
        "venv": [("bbsengine6", "venv")],
    },
    "moneyday": {
        # moneyday.venv installs the engine into the zoid6 venv via bbsengine6's venv target, so the
        # module's bbsengine6 dependency is met before its own wheel installs.
        "venv": [("bbsengine6", "venv")],
    },
    "bed": {
        "tui": [("bbsengine6", "tui")],
        # bed.venv installs the engine locally via bbsengine6's venv target. The bare
        # DEPENDENCIES["bed"] edge is skipped for venv (see BARE_DEPS_SKIPPED_FOR), so
        # bbsengine6.prod (the merlin rsync) never runs for a bed venv install.
        "venv": [("bbsengine6", "venv")],
    },
    # aolbonics.venv needs the engine installed locally (bbsengine6's venv target), not bbsengine6's prod
    # umbrella. The bare DEPENDENCIES["aolbonics"] edge is skipped for venv (BARE_DEPS_SKIPPED_FOR).
    "aolbonics": {
        "venv": [("bbsengine6", "venv")],
    },
    # @since 2026-09-27 — `deploy teos.www` must land zoid6's shared
    # chrome (skin/tmpl/page.tmpl and friends) before teos's
    # vhost config. Otherwise Smarty renders page.tmpl from
    # zoid6's tree but the teos config's SHAREDPAGEMARKER define
    # (and any other shared-page-fingerprint constants) land on
    # merlin in the wrong order, producing a window where
    # curl-grep on a freshly-deployed teos URL sees the new
    # config but the old shared template -- masking whether the
    # marker or the FA Kit fix is actually live. Walking
    # ("zoid6", "shared") first ensures the topo order is
    # correct. The dependency is conditional because teos.tui
    # does NOT depend on the shared templates (the TUI deploys
    # its own bundled chrome).
    #
    # Updated 2026-09-29 — ("bbsengine6", "prod") is now an explicit
    # edge so the bbsengine6 engine-library install (php + engine +
    # skin + smarty) lands before teos's vhost rsync, replacing the
    # previous implicit reliance on DEPENDENCIES['teos']=['bbsengine6', ...]
    # walking bare-base bbsengine6 (which silently emitted
    # ('bbsengine6', None) and ran `make -C bbsengine6 deploy` —
    # worked by accident, undocumented in the lib). Same edge applies
    # to teos.prod below.
    "teos": {
        "www": [
            ("bbsengine6", "prod"),
            ("zoid6", "shared"),
            # @since 2026-09-27 — `deploy teos.www` must also land the
            # bbsengine6 engine entry-points onto the zoidtechnologies.com
            # vhost (the vhost teos lives under) before teos's own vhost
            # rsync. The `("teos", "engine")` sub runs `make deploy-engine`
            # in teos/Makefile, which delegates to `bbsengine6 engine-deploy-prod`
            # (the existing stage+prod push umbrella at bbsengine6/Makefile:233-234
            # -> bbsengine6/engine/Makefile:19-20). No standalone `bbsengine6.engine-stage`
            # dep is needed because engine-deploy-prod runs the stage rule
            # internally. ENGINE_DOCROOT env var flows through the same plumbing
            # used by bbsengine6.engine-stage / bbsengine6.engine-prod; see
            # run_make_deploy below. Wired in the "www" sub only — teos.tui
            # does NOT need the engine install (the TUI doesn't render
            # engine-rendered templates).
            ("teos", "engine"),
        ],
        # Added 2026-09-29 — `deploy teos.prod` is the single-command
        # surface for "stage and install everything required for teos".
        # Walks the same chain as teos.www (bbsengine6.prod →
        # zoid6.shared → teos.engine → teos.prod) so the two subs
        # produce identical topo orders under --with-deps. The user-
        # facing difference is intent: `www` says "I want the teos vhost
        # deployed"; `prod` says "I want the whole teos stack landed on
        # merlin". Today they alias to the same make target (`prod`
        # in teos/Makefile); future evolution could split them if
        # teos gains a vhost-only deploy.
        "prod": [
            ("bbsengine6", "prod"),
            ("zoid6", "shared"),
            ("teos", "engine"),
        ],
    },
}

TARGETS = {
    # setupimagebbs installs into the user's venv (see USER_VENV_PROJECTS); no --prefix needed.
    "setupimagebbs": ["venv"],
    # identd is a separate, explicit step: it is not part of zoid6.prod.
    "zoid6": ["www", "tui", "prod", "shared", "identd", "root", "wheels", "venv"],
    "letteredolive": ["venv", "prod"],
    # `prod` (added 2026-09-29) — the full teos stack. Aliased via
    # MAKE_TARGET_ALIASES[("teos","prod")] = "prod" (the `prod:` rule
    # in teos/Makefile: stage + rsync + templates_c). Under
    # `--with-deps teos.prod` the CONDITIONAL_DEPENDENCIES['teos']['prod']
    # entry walks bbsengine6.prod (engine library) + zoid6.shared
    # (shared chrome) + teos.engine (engine install) before teos.prod,
    # so the single command lands bbsengine6/{php,engine,skin,smarty}
    # + zoid6/shared + teos/www. Slot between `www` and `tui` so the
    # two prod-shaped deploys stay adjacent.
    "teos": ["www", "prod", "tui", "engine"],
    # achilles has no deploy-tui rule in its Makefile (only deploy-www and
    # the bare deploy: www alias), so tui is not advertised until one exists.
    "achilles": ["www"],
    "casino": ["venv", "www"],
    "article2": ["www", "tui"],
    "backuptools": ["www", "tui"],
    # `prod` publishes to /srv/repo/deploytool/; `pypi`/`testpypi` upload
    # to the package indexes. All three are opt-in: none auto-expands
    # (see the drop gate in resolve()).
    "deploytool": ["venv", "prod", "pypi", "testpypi"],
    # aolbonics (jargon) is a bed client plus a zoid6 sub-router. `venv` installs it into
    # its local venv; there is no remote host target yet, so `prod` is not offered.
    "aolbonics": ["venv"],
    # empyre and murdermotel are bed-loaded programs: venv installs them into the zoid6 bed's venv.
    "empyre": ["venv", "deploy"],
    # murdermotel's deploy is not wired yet; only its venv is offered here.
    "murdermotel": ["venv"],
    # moneyday's venv installs the module into the zoid6 venv; it has no web or deploy sub.
    "moneyday": ["venv"],
    # playingcarddata has one sub: its venv target installs the card package (images as package-data).
    "playingcarddata": ["venv"],
    # asimov has one sub: its venv target installs the wheel into the zoid6 venv.
    "asimov": ["venv"],
    "zoidoffice": ["tui", "www"],
    # identd is a separate, explicit step: it is not part of bed.prod.
    "bed": ["tui", "venv", "prod", "identd"],
    # `prod` (added 2026-09-29) — the engine-library umbrella
    # (bbsengine6/Makefile `deploy:` rule at line 286: engine stage +
    # engine deploy-engine + skin stage + php-deploy + smarty rsync,
    # gated by the existing RSYNC_MAX_DELETE precheck). Aliased via
    # MAKE_TARGET_ALIASES[("bbsengine6","prod")] = "deploy" so the
    # user-facing sub name is `prod` while the make target stays
    # the existing `deploy:` rule. Replaces the legacy `www` sub
    # (removed 2025; that sub mapped to the same umbrella, but the
    # name `www` was confusing next to wwworg/wwwcom — the website
    # deploys — so the umbrella got renamed). `prod` slots between
    # `wwwcom` and `handbook` to keep the two website subs first,
    # then the engine-library deploy, then the handbook/engine-stage
    # surface at the tail.
    "bbsengine6": ["tui", "venv", "wwworg", "wwwcom", "prod", "handbook", "handbook-prod", "engine-stage", "engine-prod", "install-bbsengine6-auth-helper", "install-pam-bbsengine6-on-merlin", "install-bbsengine6-everything"],
    # `pypi`/`testpypi` upload to package indexes; opt-in (see OPT_IN_SUBS).
    "getdate_next": ["tui", "pypi", "testpypi"],
    # Postoffice keeps the repository checkout name `mistermcfeely` via PROJECT_DIRS.
    "postoffice": ["venv", "tui"],
    # Cyrus and Postfix host configuration are explicit minotaur operations,
    # not part of the Postoffice package deployment.
    "minotaur": ["postfix", "cyrus"],
    # empyre deploys with its own Makefile `deploy` target (build, then `www prod`).
    # (empyre's `venv` is listed above; a later key here would replace that list.)
}

# Sub-target -> bare make target name. When a (project, sub) pair has
# an entry here, `run_make_deploy()` invokes that make target verbatim
# WITHOUT the usual `deploy-` prefix. Used for (project, sub) pairs
# whose user-facing sub name does NOT match a `deploy-<sub>` make rule
# in the project's Makefile.
#
# ("bed", "tui") -> "venv" because bed's Makefile declares `deploy-venv`
# (not `deploy-tui`); the `tui` sub is a Python venv install.
# ("getdate_next", "tui") -> "venv" — same reason.
# ("zoid6", "shared") -> "shared" because zoid6/Makefile declares the
# target as a plain `shared:` rule (not `deploy-shared:`). It rsyncs
# zoid6's shared template directory (skin/tmpl/, css/, art/) from
# STAGEDOCROOT to PRODDOCROOT on the target host. Other vhosts that
# share chrome (te.os, achilles, empyre, etc.) depend on this sub
# landing before they deploy their own vhost config; the dependency is
# wired in CONDITIONAL_DEPENDENCIES below.
#
# Applied in two places:
#   - run_make_deploy() (lib.py:~525)  — picks the make target to run.
#   - resolve() (lib.py:~460)         — used as a dedup key so two subs
#     that resolve to the same make target don't run twice.
MAKE_TARGET_ALIASES = {
    ("bed", "tui"): "venv",
    ("zoid6", "shared"): "shared",
    # Identd mapping for the daemon login: appends managed lines to pg_hba.conf and
    # pg_ident.conf, then reloads postgresql-18. Run explicitly; not part of prod.
    ("zoid6", "identd"): "install-identd",
    # Root-only host setup: sysusers, tmpfiles and identd. Run explicitly as root;
    # not part of zoid6.prod (which is the web deploy). The account work is zoid6 --install.
    ("zoid6", "root"): "install-root",
    ("zoid6", "wheels"): "sync-wheels",
    ("zoid6", "venv"): "install-wheels",
    ("bed", "identd"): "install-identd",
    # Added 2026-09-29 — bbsengine6.prod and teos.prod are the
    # user-facing names for the two umbrella deploys that don't
    # follow the `deploy-<sub>` shape. bbsengine6.prod maps to the
    # existing `deploy:` rule at bbsengine6/Makefile:286 (engine +
    # skin + php + smarty stage+prod push); teos.prod maps to the
    # `prod:` rule in teos/Makefile (stage, then push + templates_c).
    ("bbsengine6", "prod"): "deploy",
    # Local venv install (no remote). Added so bed.venv can depend on it.
    ("bbsengine6", "venv"): "venv",
    # Local venv install of casino's wheel (casino/Makefile `venv`).
    ("casino", "venv"): "venv",
    ("teos", "prod"): "prod",
    # empyre's Makefile names its deploy target plain `deploy`, not `deploy-deploy`.
    ("empyre", "deploy"): "deploy",
    # teos.www is the vhost deploy: same target as teos.prod.
    ("teos", "www"): "prod",
    ("letteredolive", "venv"): "venv",
    ("letteredolive", "prod"): "prod",
    ("deploytool", "venv"): "venv",
    ("playingcarddata", "venv"): "venv",
    ("asimov", "venv"): "venv",
    ("aolbonics", "venv"): "venv",
    ("empyre", "venv"): "venv",
    ("postoffice", "venv"): "venv",
    ("murdermotel", "venv"): "venv",
    ("moneyday", "venv"): "venv",
}


def get_targets(base):
    return TARGETS.get(base, [])


# Subs that are never auto-expanded through a dependency walk. Each one
# either writes to a shared host path (prod) or uploads to a package index
# (pypi, testpypi). They run only when named explicitly.
OPT_IN_SUBS = frozenset({"prod", "pypi", "testpypi", "postfix", "cyrus"})
# Subs that upload to a package index. Never counted toward a bare-name
# auto-pick. (`prod` is excluded here on purpose; see the bare-name branch.)
UPLOAD_SUBS = frozenset({"pypi", "testpypi"})


def resolve_sub_prefix(sub, targets):
    """Resolve a user-supplied sub string to the canonical sub name in
    `targets`, allowing the shortest unique prefix.

    Match rules (case-sensitive, prefix-anchored on `sub`):

    - Exact match wins (preserves the historical contract for every
      existing sub name — `tui`, `wwworg`, `handbook`, `prod`, ...).
    - Otherwise: exactly one entry in `targets` starts with `sub` →
      that entry is returned (shortest unique prefix within this base).
    - Zero entries match → returns `None` ("unknown sub-target";
      caller emits the existing error message).
    - More than one entry starts with `sub` → returns a 2-tuple
      `(None, [matches...])` so the caller can emit a distinct
      ambiguous-prefix error listing the matches.

    This is **not** a fuzzy match: typos like `hanbook` still error.
    Per-base scoping means a prefix that resolves to `prod` in
    `zoid6` does not leak into other projects whose `TARGETS`
    happen to also contain a `prod`.

    Returns either:
      - `str` — the canonical sub name (exact or unique prefix)
      - `None` — no match
      - `(None, list[str])` — ambiguous prefix; `list` is the
        set of candidate subs that started with `sub`, in
        `TARGETS` order.
    """
    if sub in targets:
        return sub
    matches = [t for t in targets if t.startswith(sub)]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return (None, matches)
    return None


#: Projects whose venv target installs into the calling user's venv by default, without --prefix.
#: Every other project with no fixed venv path (VENV_USER) still requires --prefix.
USER_VENV_PROJECTS = frozenset({"setupimagebbs"})


def require_prefix_for_venv(project: str, *, prefix, sub: str) -> None:
    """Refuse a venv deploy for a project with no fixed venv path unless --prefix names one.

    Such a project (bed, bbsengine6, casino, and the others with a None VENV_LAYOUT entry) would otherwise fall back to
    the calling account's active venv. When there is none, the failure surfaces deep inside make. Stop here instead,
    and name --prefix.
    """
    if sub != "venv" or prefix:
        return None
    if ALIASES.get(project, project) in USER_VENV_PROJECTS:
        return None
    canonical = ALIASES.get(project, project)
    if VENV_LAYOUT.get(canonical, VENV_USER) is not None:
        return None
    bar = "=" * 72
    io.echo(
        f"{{red}}{bar}\n"
        f"  DEPLOY STOPPED: {project}.venv has no fixed venv path.\n"
        f"  --prefix is required. Without it the install would go into the calling account's active venv,\n"
        f"  and when there is none the failure only appears later, inside make.\n"
        f"  Pass the venv to install into, for example:\n"
        f"    deploy --prefix /home/zoid6/venv {project}.venv\n"
        f"{bar}{{/all}}",
        level="error",
    )
    sys.exit(1)


def get_venv_layout(base: str) -> str:
    canonical: str = ALIASES.get(base, base)
    venv = VENV_LAYOUT.get(canonical, VENV_USER)
    if venv is not None:
        return venv
    active = os.environ.get("VIRTUAL_ENV")
    if active:
        return active
    if sys.prefix != sys.base_prefix:
        return sys.prefix
    io.echo(
        "{red}no active venv: {bold}activate a virtualenv before deploying{/all}",
        level="error",
    )
    sys.exit(1)


def runmodule(args, modulename, **kwargs):
    return module.runmodule(args, f"{PACKAGENAME}.{modulename}", **kwargs)


def buildargs(args=None, **kwargs):
    parser = argparse.ArgumentParser(usage="usage: deploy.py [options] project [project ...]")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--debug", action="store_true", help="debug mode")
    parser.add_argument(
        "projects",
        nargs="*",
        help="project names to deploy (required unless --fill-wheelhouse is given)",
    )
    parser.add_argument(
        "--platform",
        default=None,
        metavar="PLATFORM",
        help="target platform for --fill-wheelhouse (default: %(default)s from wheelhouse)",
    )
    parser.add_argument(
        "--fill-wheelhouse",
        metavar="INSTANCE",
        default=None,
        help="download the external dependencies of INSTANCE's wheels into its wheelhouse "
        "(needs package-index access; rsync the wheelhouse to the deployment afterwards)",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help="target host (default: %(default)s)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print commands without executing",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        metavar="SECONDS",
        help="per-step subprocess timeout in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "--force-wheels",
        action="store_true",
        help="rebuild the zoid6 wheels even when every source HEAD matches the stamp",
    )
    parser.add_argument(
        "--keep-build",
        action="store_true",
        help="keep each project's build/ and build.stale.* after a successful deploy (default: remove them)",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="run verification after deploy",
    )
    parser.add_argument(
        "--editable",
        action="store_true",
        help="install in editable mode (pip install -e); DEPLOY_EDITABLE=1 "
             "is exported to make so per-project Makefiles can swap wheel "
             "install for editable install",
    )
    parser.add_argument(
        "--with-deps",
        action="store_true",
        help="include transitive dependencies in the deploy chain. "
             "Without this flag, only explicitly named projects are "
             "deployed (no transitive deps are pulled in). "
             "Bare-base invocation (`deploy foo` with no `.sub`) is "
             "ambiguous whenever `TARGETS[foo]` has more than one entry, "
             "regardless of this flag; the resolver lists the subs and "
             "exits 1. Name a sub explicitly (e.g. `deploy casino.tui`) "
             "to avoid the ambiguity. (default: %(default)s)",
    )
    parser.add_argument(
        "--prefix",
        dest="prefix",
        default=None,
        metavar="PATH",
        help="venv install prefix for <project>.venv and <project>.prod (passed to make as "
             "DEPLOY_PREFIX). Default: the project's own default (VENV_LAYOUT, or the Makefile's).",
    )
    parser.add_argument(
        "--upgrade",
        action=argparse.BooleanOptionalAction,
        default=True,
        dest="upgrade",
        help="pass `--upgrade` to every `pip install` in the deploy chain. "
             "Default: enabled (the deploy will `pip install --upgrade ...` "
             "for each project wheel and its runtime deps, so transitive "
             "deps track their PyPI releases between deploys). Pass "
             "`--no-upgrade` to restore the prior behavior of pinning "
             "transitive deps to whatever was already in the target venv "
             "(useful when the deploy must be hermetic and reproducible "
             "against the wheels in $(OUTDIR) only). Sets `DEPLOY_UPGRADE=1` "
             "in the subprocess env when enabled; per-project Makefiles "
             "read `DEPLOY_UPGRADE` and add `--upgrade` to their `pip install` "
             "lines accordingly.",
    )
    return parser


def resolve(projects, with_deps=False):
    # Parse and validate all project names first.
    # project_info: base -> list of requested subs (one entry per sub-target).
    # Projects without TARGETS get a single [None] entry meaning "bare deploy".
    #
    # Bare-base rules:
    #   - With TARGETS and no sub named, AND multiple subs in TARGETS:
    #     AMBIGUOUS — list the subs and exit 1. Caller must name a sub
    #     (e.g. `deploy casino.tui`). `--with-deps` does NOT change this;
    #     the flag only controls dep walking, not sub expansion.
    #   - With TARGETS and no sub named, AND exactly one sub in TARGETS:
    #     auto-pick that single sub (no ambiguity possible). E.g.
    #     `deploy getdate_next` -> `getdate_next.tui`.
    #   - Without TARGETS (e.g. `asimov`, `letteredolive`, `atlas`): no
    #     ambiguity; runs the bare `make deploy` target.
    project_info = {}
    # Subs the caller (or a transitive explicit dep) named explicitly.
    # Used below to keep auto-expanded `prod` sub-targets out of the
    # default deploy — `prod` is the sudo umbrella install and should
    # only run when explicitly requested.
    explicit_subs = set()
    ambiguous = []  # bare bases with TARGETS that did NOT get auto-picked
    for project in projects:
        if project in SUB_ALIASES:
            project = SUB_ALIASES[project]
        parts = project.split(".", 1)
        base = parts[0]
        sub = parts[1] if len(parts) > 1 else None

        if base in ALIASES:
            base = ALIASES[base]
        else:
            for pattern, canonical in ALIAS_PATTERNS:
                if pattern.match(base):
                    base = canonical
                    break

        if base not in DEPENDENCIES:
            io.echo(f"unknown project: {{bold}}{base}", level="error")
            sys.exit(1)

        targets = get_targets(base)
        if targets:
            if sub is None:
                # Index uploads never count toward a bare-name auto-pick, so
                # adding pypi/testpypi does not change what `deploy <base>` does.
                # `prod` still counts: a bare name with prod is ambiguous, as
                # documented in CHANGELOG (mistermcfeely).
                default_subs = [t for t in targets if t not in UPLOAD_SUBS]
                if len(default_subs) == 1:
                    subs = default_subs
                    explicit_subs.add((base, subs[0]))
                else:
                    ambiguous.append((base, targets))
                    subs = []
            else:
                resolved = resolve_sub_prefix(sub, targets)
                if isinstance(resolved, tuple):
                    # Ambiguous prefix: multiple TARGETS entries start
                    # with `sub`. Surface a distinct error so the caller
                    # knows the sub string wasn't unknown — it matched
                    # too many. Listing the matches preserves the
                    # existing "available: ..." shape.
                    matches = resolved[1]
                    available = ", ".join(targets)
                    matches_str = ", ".join(matches)
                    io.echo(
                        f"ambiguous sub-target prefix {{bold}}{project}; "
                        f"`{sub}` matches: {matches_str} "
                        f"(available: {available})",
                        level="error",
                    )
                    sys.exit(1)
                if resolved is None:
                    available = ", ".join(targets)
                    io.echo(
                        f"unknown sub-target {{bold}}{project}; "
                        f"available: {available}",
                        level="error",
                    )
                    sys.exit(1)
                subs = [resolved]
                explicit_subs.add((base, resolved))
        else:
            subs = [None]

        project_info.setdefault(base, [])
        for s in subs:
            if s not in project_info[base]:
                project_info[base].append(s)

    if ambiguous:
        for base, targets in ambiguous:
            io.echo(
                f"{{bold}}{base} has multiple sub-targets "
                f"({', '.join(targets)}); choose one or more, e.g. "
                f"`deploy {base}.{targets[0]}`",
                level="error",
            )
        sys.exit(1)

    # Topological sort
    visited = set()
    order = []

    def _normalize_dep(dep):
        if isinstance(dep, tuple):
            return dep
        return (dep, None)

    requested_subs = {}
    for base, subs in project_info.items():
        requested_subs.setdefault(base, set()).update(subs)

    def visit(name, sub=None, explicit=False):
        if (name, sub) in visited:
            return
        visited.add((name, sub))
        if explicit and sub is not None:
            project_info.setdefault(name, [])
            if sub not in project_info[name]:
                project_info[name].append(sub)
            requested_subs.setdefault(name, set()).add(sub)
            explicit_subs.add((name, sub))
        if with_deps:
            bare_deps = [] if (name, sub) in BARE_DEPS_SKIPPED_FOR else DEPENDENCIES.get(name, [])
            for dep in bare_deps:
                visit(dep)
            for cond_sub, extra_deps in CONDITIONAL_DEPENDENCIES.get(name, {}).items():
                if cond_sub in requested_subs.get(name, set()):
                    for dep in extra_deps:
                        dep_name, dep_sub = _normalize_dep(dep)
                        visit(dep_name, dep_sub, explicit=(dep_sub is not None))
        order.append((name, sub))

    seed = []
    for base, subs in project_info.items():
        for s in subs:
            # Only subs the user (or a transitive explicit dep) explicitly
            # named are explicit. Auto-expanded subs (from `deploy foo`
            # with no sub) are not explicit, which keeps `prod` out of
            # the default deploy.
            seed.append((base, s, (base, s) in explicit_subs))
    for base, sub, is_explicit in seed:
        visit(base, sub, explicit=is_explicit)

    # Deduplicate. If a base appears both with a sub and with sub=None,
    # drop the sub=None entry. Preserve topological order.
    has_sub = {name for name, sub in order if sub is not None}
    seen = set()
    deduped = []
    for name, sub in order:
        if sub is None and name in has_sub:
            continue
        if (name, sub) in seen:
            continue
        seen.add((name, sub))
        deduped.append((name, sub))

    # Resolve aliases (e.g. bed.tui -> bed.venv) and dedup at the
    # make-target level so two subs that resolve to the same `deploy-*`
    # target don't run twice. Preserve the user-facing sub name in the
    # output (the first one encountered wins). Also drop auto-expanded
    # opt-in subs: `prod` (publish/sudo umbrella) and the index uploads.
    # Uploading is never a side effect of a dependency walk.
    seen_targets = set()
    final = []
    for name, sub in deduped:
        if sub in OPT_IN_SUBS and (name, sub) not in explicit_subs:
            continue
        resolved = MAKE_TARGET_ALIASES.get((name, sub), sub) if sub is not None else None
        key = (name, resolved)
        if key in seen_targets:
            continue
        seen_targets.add(key)
        final.append((name, sub))

    return final


def _run_subprocess(cmd, *, cwd=None, timeout, env=None, label):
    """Run `cmd` with subprocess hardening; raise DeployFailed on failure.

    Contract:
      - returns (returncode, stdout, stderr) on success
      - raises DeployFailed(rc=-1, label) on TimeoutExpired, FileNotFoundError,
        OSError, or any non-zero returncode
      - does NOT catch KeyboardInterrupt or SystemExit — let them propagate
      - uses encoding="utf-8" + errors="replace" so non-UTF8 subprocess
        output can't crash the parent with UnicodeDecodeError
      - uses start_new_session=True so the child has its own process group,
        which makes cleanup on signal more reliable
    """
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout,
            check=False,
            start_new_session=True,
        )
    except subprocess.TimeoutExpired as e:
        io.echo(
            f"{{bold}}{label}{{/all}} timed out after {timeout}s: {' '.join(cmd)}",
            level="error",
        )
        raise DeployFailed(-1, label) from e
    except FileNotFoundError as e:
        io.echo(
            f"{{bold}}{label}{{/all}} command not found: {e.filename or e}",
            level="error",
        )
        raise DeployFailed(-1, label) from e
    except OSError as e:
        io.echo(f"{{bold}}{label}{{/all}} OS error: {e}", level="error")
        raise DeployFailed(-1, label) from e

    if result.returncode != 0:
        io.echo(
            f"{{bold}}{label}{{/all}} exited with rc={result.returncode}",
            level="error",
        )
        # make and python -m build print their errors to stdout as often as to stderr, so show
        # whichever has content. Dropping stdout hid the cause of a failed bed build.
        output = result.stderr or result.stdout
        if output:
            io.echo(output, level="error")
        raise DeployFailed(result.returncode, label)

    return result


# Bed instances (accounts that deploy stages wheels for and installs into a venv) are defined in
# bed_instances.json, shipped as package data of deploytool. The file is read on each use, so it is
# never stale, and adding an instance is a JSON edit. See that file's "_comment" for the fields.
BED_INSTANCES_RESOURCE = "bed_instances.json"
_INSTANCE_FIELDS = (
    "account", "group", "account_dist", "venv", "installer", "installer_src",
    "build_helper", "stage", "manifest",
)


def _load_bed_instances(source=None):
    """Return {name: raw entry} from the registry, skipping the "_comment" key.

    ``source`` is a text file object for the registry; by default the packaged
    bed_instances.json is read through importlib.resources.
    """
    if source is None:
        text = importlib.resources.files("deploytool").joinpath(BED_INSTANCES_RESOURCE).read_text(encoding="utf-8")
        data = json.loads(text)
    else:
        data = json.load(source)
    return {name: entry for name, entry in data.items() if not name.startswith("_")}


#: Optional per-instance install settings. ``mode`` defaults to ``index``; ``wheelhouse`` is the
#: external-package directory, required only in ``wheelhouse`` mode (see installer.check_mode).
_OPTIONAL_INSTANCE_FIELDS = ("mode", "wheelhouse")


def _expand_instance_path(value, source_base, stage):
    """Expand the {source_base} and {stage} placeholders in one path."""
    return value.replace("{source_base}", source_base).replace("{stage}", stage)


def _instance_settings(name):
    """The resolved settings for bed instance ``name``, read from the registry at call time.

    Path placeholders are expanded here, not in the file, so SOURCE_BASE and the per-instance stage
    override (``stage_env`` names the environment variable) apply on every call.
    """
    instances = _load_bed_instances()
    if name not in instances:
        raise KeyError(f"unknown bed instance {name!r}")
    raw = instances[name]
    missing = [f for f in _INSTANCE_FIELDS if f not in raw]
    if missing:
        raise ValueError(f"bed instance {name!r} in {BED_INSTANCES_RESOURCE} is missing: {', '.join(missing)}")
    # The stage is resolved first: the env override (stage_env) wins, else the file's "stage" value.
    stage_env = raw.get("stage_env")
    stage = (os.environ.get(stage_env, "") if stage_env else "") or _expand_instance_path(raw["stage"], SOURCE_BASE, "")
    settings = {}
    for field in _INSTANCE_FIELDS:
        settings[field] = _expand_instance_path(raw[field], SOURCE_BASE, stage)
    settings["stage"] = stage
    # The supply mode and wheelhouse are per instance. Validated here so a bad registry entry fails
    # before any install starts.
    from deploytool import installer as _installer

    mode = raw.get("mode", _installer.MODE_INDEX)
    wheelhouse = raw.get("wheelhouse")
    if wheelhouse is not None:
        wheelhouse = _expand_instance_path(wheelhouse, SOURCE_BASE, stage)
    _installer.check_mode(mode, wheelhouse)
    settings["mode"] = mode
    settings["wheelhouse"] = wheelhouse
    return settings


def _bed_instance_names():
    return sorted(_load_bed_instances())


def _manifest_wheels(manifest):
    """The wheel filenames a manifest lists (comments and blank lines skipped)."""
    with open(manifest) as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]


def _writable_by_me(path):
    return os.path.isdir(path) and os.access(path, os.W_OK | os.X_OK)


def _group_fix_hint(path, group):
    return f"  chmod g+rwx {path}   (as the account owner or root; the deploy user must be in group {group})"


def _check_venv_bin_writable(label, prefix):
    """Stop a venv install whose target bin/ the deploy user cannot write, before pip runs.

    pip replaces console-script launchers in <prefix>/bin. When that directory belongs to another
    account and the deploy user has no write access, pip uninstalls a launcher and then fails to
    restore it, partway through the install. Stop first, and print the command the owning account
    runs instead. The owner is read from the directory, so nothing here names an account.
    """
    if not prefix:
        return
    bindir = os.path.join(prefix, "bin")
    if not os.path.isdir(bindir) or _writable_by_me(bindir):
        return
    try:
        import pwd

        owner = pwd.getpwuid(os.stat(bindir).st_uid).pw_name
    except (KeyError, OSError):
        owner = "the owning account"
    io.echo(f"{{red}}{label}: {bindir} is not writable by {getpass.getuser()}.{{/all}}")
    io.echo("Run the install as the owning account:")
    io.echo(f"  sudo -u {owner} {os.path.join(bindir, 'deploy')} {label.split('.')[0]}.venv --prefix={prefix}")
    raise DeployFailed(rc=2, label=label)


def _stage_file(src, dst, mode=0o644):
    """Copy src to dst by writing a temp file in dst's directory and renaming it over dst.

    The account owns the staged files, so jam cannot change their metadata (copy2 would fail with
    EPERM). A rename needs only write access to the directory, which the zoid6 group has. The bytes
    are copied and the mode is set; ownership and timestamps are left to the account.
    """
    tmp = f"{dst}.{os.getpid()}.tmp"
    shutil.copyfile(src, tmp)
    os.chmod(tmp, mode)
    os.replace(tmp, dst)


ZOID6_STAMP = "zoid6-build.stamp"


def _zoid6_stage_dir() -> str:
    """The zoid6 wheel stage, as the zoid6 instance settings resolve it (the stage_env override wins)."""
    return _instance_settings("zoid6")["stage"]


# The repos the zoid6 wheel build reads (build_zoid6_wheels.sh). The stamp records the HEAD of each, because a change in
# any one of them changes the wheels. The meta-repo is "" (SOURCE_BASE itself).
ZOID6_BUILD_REPOS = ("", "bed", "bbsengine6/py", "casino", "zoid6/src")


def _repo_head(repo: str) -> str:
    """The commit HEAD of a repo under SOURCE_BASE, or '' when it cannot be read."""
    try:
        out = subprocess.run(
            ["git", "-C", os.path.join(SOURCE_BASE, repo), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=30,
        )
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _zoid6_heads() -> str:
    """One line per repo the zoid6 build reads: '<repo> <HEAD>'. Empty when any HEAD cannot be read."""
    lines = []
    for repo in ZOID6_BUILD_REPOS:
        head = _repo_head(repo)
        if not head:
            return ""
        lines.append(f"{repo or '.'} {head}")
    return "\n".join(lines) + "\n"


def zoid6_build_needed() -> bool:
    """True when the zoid6 wheels must be rebuilt: no stamp, unreadable HEADs, or a stamp that names other HEADs."""
    heads = _zoid6_heads()
    stamp = os.path.join(_zoid6_stage_dir(), ZOID6_STAMP)
    if not heads or not os.path.isfile(stamp):
        return True
    with open(stamp, encoding="utf-8") as fh:
        return fh.read() != heads


def write_zoid6_stamp(heads: str, stage: str) -> None:
    """Record the HEADs the zoid6 wheels were built from. Written only after the build succeeds."""
    with open(os.path.join(stage, ZOID6_STAMP), "w", encoding="utf-8") as fh:
        fh.write(heads)


def check_build_tmpdir() -> tuple:
    """(ok, message). The wheel build makes its scratch directory under $TMPDIR (or $HOME); refuse early if it is not writable."""
    base = os.environ.get("TMPDIR") or os.path.expanduser("~")
    probe = os.path.join(base, f".deploytool-probe-{os.getpid()}")
    try:
        os.makedirs(probe)
        os.rmdir(probe)
    except OSError as exc:
        return False, (
            f"the wheel build needs a writable scratch directory, and {base} is not writable ({exc.strerror or exc}). "
            f"Set TMPDIR to a writable directory and rerun."
        )
    return True, ""


def run_bed_instance_wheels(name, args):
    """Build a bed instance's wheels, then stage them and its installer into the account's home.

    Generic over BED_INSTANCES. Copies exactly the manifest's wheels, removes any stale wheel the
    manifest no longer lists, and copies the instance installer. Runs as the deploy user through the
    account's group. Stops before any copy if the account directory is not writable by that group.
    """
    s = _instance_settings(name)
    label = f"{name}.wheels"
    # 1. Build the wheels from HEAD. The helper is run by this step; it is not an operator command.
    timeout = getattr(args, "timeout", DEFAULT_TIMEOUT_SECONDS)
    heads = _zoid6_heads() if name == "zoid6" else ""
    if name == "zoid6" and not getattr(args, "force_wheels", False) and not zoid6_build_needed():
        io.echo(f"{label}: wheels are current (all {len(ZOID6_BUILD_REPOS)} source HEADs match the stamp); skipping the build")
    else:
        ok, message = check_build_tmpdir()
        if not ok:
            io.echo(f"{{red}}{label}: {message}{{/all}}")
            raise DeployFailed(rc=2, label=label)
        io.echo(f"{{cyan}}helper:{{/all}} {os.path.basename(s['build_helper'])} (run by deploy {label})")
        build = _run_subprocess(["sh", s["build_helper"], s["stage"]], timeout=timeout, label=f"{label}.build")
        if build.stdout:
            io.echo(build.stdout)
        if name == "zoid6" and heads:
            write_zoid6_stamp(heads, s["stage"])

    dist = s["account_dist"]
    group = s["group"]
    if not os.path.isdir(dist):
        io.echo(f"{{red}}{label}: {dist} does not exist.{{/all}}")
        io.echo(f"Create it once, as {name} (or root):")
        io.echo(f"  sudo -u {s['account']} mkdir -p {dist} && sudo chmod g+rwx {dist}")
        raise DeployFailed(rc=2, label=label)
    if not _writable_by_me(dist):
        io.echo(f"{{red}}{label}: {dist} is not writable by group {group}.{{/all}}")
        io.echo(f"Give the {group} group write access, once, as {s['account']} or root:")
        io.echo(_group_fix_hint(dist, group))
        raise DeployFailed(rc=2, label=label)
    wanted = _manifest_wheels(s["manifest"])
    for wheel in wanted:
        src = os.path.join(s["stage"], wheel)
        if not os.path.isfile(src):
            io.echo(f"{{red}}{label}: manifest names {wheel}, which is not in {s['stage']}.{{/all}}")
            raise DeployFailed(rc=2, label=label)
    # Remove wheels the manifest no longer lists, so a stale build can never be installed.
    listed = set(wanted)
    for old in os.listdir(dist):
        if old.endswith(".whl") and old not in listed:
            os.remove(os.path.join(dist, old))
            io.echo(f"{label}: removed stale {old}")
    for wheel in wanted:
        _stage_file(os.path.join(s["stage"], wheel), os.path.join(dist, wheel), 0o644)
    _stage_file(s["installer_src"], s["installer"], 0o755)
    # The installer reads the manifest from the account directory to choose its wheels. Copy it with the
    # wheels, or the installer falls back to a stale manifest and refuses to run.
    _stage_file(s["manifest"], os.path.join(dist, os.path.basename(s["manifest"])), 0o644)
    io.echo(f"{label}: {len(wanted)} wheels, the manifest, and the installer staged in {dist}")


def run_bed_instance_venv(name, args):
    """Install a bed instance's staged wheels into its venv, as the deploy user through its group.

    Runs the account installer with DIST and VENV set. It needs the venv directory to be writable by
    the group; when it is not, it stops with the fix instead of failing partway through pip.
    """
    s = _instance_settings(name)
    label = f"{name}.venv"
    if not os.path.isfile(s["installer"]):
        io.echo(f"{label}: the installer is not staged; run deploy {name}.wheels first.")
        raise DeployFailed(rc=2, label=label)
    venv = s["venv"]
    if os.path.isdir(venv) and not _writable_by_me(venv):
        io.echo(f"{{red}}{label}: {venv} is not writable by group {s['group']}.{{/all}}")
        io.echo(f"Give the {s['group']} group write access, once, as {s['account']} or root:")
        io.echo(f"  sudo chmod -R g+rwX {venv}")
        raise DeployFailed(rc=2, label=label)
    # pip replaces the console-script launchers in bin/. When the account owns bin/ and the group
    # cannot write it, the install would fail partway through pip, so stop here and print the command
    # the account runs instead. Built from the registry fields; nothing here names a specific account.
    bindir = os.path.join(venv, "bin")
    if os.path.isdir(bindir) and not _writable_by_me(bindir):
        deploy_cmd = os.path.join(bindir, "deploy")
        io.echo(f"{{red}}{label}: {bindir} is not writable by group {s['group']}.{{/all}}")
        io.echo("Run the install as the account:")
        io.echo(f"  sudo -u {s['account']} {deploy_cmd} {name}.venv --prefix={venv}")
        raise DeployFailed(rc=2, label=label)
    # The shared installer builds the one pip call for this instance. The wheel list is the manifest's,
    # in manifest order. The mode decides where external dependencies come from.
    from deploytool import installer as _installer

    wheels = _manifest_wheels(s["manifest"])
    cmd = _installer.build_pip_command(
        venv, wheels, dist=s["account_dist"], mode=s["mode"], wheelhouse=s["wheelhouse"],
    )
    io.echo(f"{{cyan}}running:{{/all}} pip install ({_installer.describe_mode(s['mode'], s['wheelhouse'])})")
    timeout = getattr(args, "timeout", DEFAULT_TIMEOUT_SECONDS)
    result = _run_subprocess(cmd, timeout=timeout, label=label)
    if result.stdout:
        io.echo(result.stdout)
    io.echo(f"{{green}}{label} installed{{/all}}")


def run_fill_wheelhouse(name, args):
    """Fill INSTANCE's wheelhouse: download its external dependency tree, then check it is complete.

    Runs where the package index is reachable. The wheelhouse is a directory separate from the
    instance's dist directory, so refreshing external packages never touches the internal wheels.
    """
    from deploytool import wheelhouse as _wheelhouse

    s = _instance_settings(name)
    if not s["wheelhouse"]:
        raise ValueError(f"bed instance {name!r} has no wheelhouse directory; set one in {BED_INSTANCES_RESOURCE}")
    wheels = _manifest_wheels(s["manifest"])
    internal = [os.path.join(s["stage"], w) for w in wheels]
    missing = [p for p in internal if not os.path.isfile(p)]
    if missing:
        raise FileNotFoundError(f"internal wheels not staged for {name!r}: {', '.join(os.path.basename(m) for m in missing)}")
    platform = getattr(args, "platform", None) or _wheelhouse.DEFAULT_PLATFORM
    io.echo(f"{{cyan}}filling{{/all}} {s['wheelhouse']} for {name} ({platform}, python 3.12)")
    index = _wheelhouse.fill(internal, s["wheelhouse"], platform=platform)
    io.echo(f"{{green}}{len(index['files'])} distribution(s) fetched{{/all}}; index written")
    gaps = _wheelhouse.check(s["wheelhouse"])
    if gaps:
        io.echo(f"{{red}}wheelhouse is incomplete: {', '.join(gaps)}{{/all}}", level="error")
        raise DeployFailed(rc=2, label=f"{name}.wheelhouse")
    return 0


def run_zoid6_wheels(args):
    """zoid6.wheels. Kept as a name for existing call sites; see run_bed_instance_wheels."""
    return run_bed_instance_wheels("zoid6", args)


def run_zoid6_venv(args):
    """zoid6.venv. Kept as a name for existing call sites; see run_bed_instance_venv."""
    return run_bed_instance_venv("zoid6", args)


def cleanup_build_dirs(projects) -> tuple:
    """Remove ``build/`` and ``build.stale.*`` under each named project tree, after a successful deploy.

    Returns ``(removed, warnings)``. An entry this account cannot remove is reported with the command its owner should run,
    and does not fail the deploy. Never changes a mode or an owner: a removal that needs a different owner is only reported.
    """
    removed, warnings = [], []
    seen = set()
    for project, _sub in projects:
        if project in seen:
            continue
        seen.add(project)
        base = os.path.join(SOURCE_BASE, PROJECT_DIRS.get(project, project))
        if not os.path.isdir(base):
            continue
        targets = []
        build = os.path.join(base, "build")
        if os.path.isdir(build) or os.path.islink(build):
            targets.append(build)
        for name in sorted(os.listdir(base)):
            if name.startswith("build.stale"):
                targets.append(os.path.join(base, name))
        for path in targets:
            try:
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
                removed.append(path)
            except OSError as exc:
                owner = _owner_name(path)
                warnings.append(
                    f"could not remove {path} ({exc.strerror or exc}); it is owned by {owner}. "
                    f"As {owner}: rm -rf {path}"
                )
    return removed, warnings


def _owner_name(path) -> str:
    try:
        import pwd

        return pwd.getpwuid(os.stat(path).st_uid).pw_name
    except (KeyError, OSError):
        return "another account"


def run_make_deploy(args, project, sub=None):
    """Run `make deploy[-sub]` for `project.sub`; abort the deploy on failure.

    Returns 0 on success. Raises DeployFailed(rc, label) on any non-zero
    subprocess exit, timeout, or environment error. KeyboardInterrupt and
    SystemExit propagate to the caller.
    """
    if project in _bed_instance_names() and sub in ("wheels", "venv"):
        s = _instance_settings(project)
        if getattr(args, "dry_run", False):
            if sub == "wheels":
                if project == "zoid6" and not getattr(args, "force_wheels", False):
                    verdict = ("rebuild (sources changed since the stamp)" if zoid6_build_needed()
                               else "skip (wheels are current)")
                    io.echo(f"{{yellow}}dry-run:{{/all}} {project}.wheels: {verdict}; helper "
                            f"{os.path.basename(s['build_helper'])} into {s['stage']}, then stage into {s['account_dist']}")
                else:
                    io.echo(f"{{yellow}}dry-run:{{/all}} {project}.wheels: helper {os.path.basename(s['build_helper'])}, then stage into {s['account_dist']}")
            else:
                io.echo(f"{{yellow}}dry-run:{{/all}} {project}.venv: sh {s['installer']} (DIST={s['account_dist']} VENV={s['venv']})")
            return 0
        if sub == "wheels":
            run_bed_instance_wheels(project, args)
        else:
            run_bed_instance_venv(project, args)
        return 0
    project_dir = f"{SOURCE_BASE}/{PROJECT_DIRS.get(project, project)}"
    # When the (project, sub) pair has a MAKE_TARGET_ALIASES entry, the
    # alias value is the bare make target name (e.g. zoid6's `shared` rule
    # is a plain `shared:`, not `deploy-shared:`) — use it verbatim
    # without the `deploy-` prefix. Otherwise fall back to the default
    # `deploy-<sub>` shape.
    if sub is not None and (project, sub) in MAKE_TARGET_ALIASES:
        target = MAKE_TARGET_ALIASES[(project, sub)]
    else:
        sub = MAKE_TARGET_ALIASES.get((project, sub), sub) if sub is not None else sub
        target = f"deploy-{sub}" if sub else "deploy"
    cmd = ["make", "-C", project_dir, target]
    # A sub that installs into an account's own home runs as that account (no root needed for the
    # account's files). The account is the one that owns the target directory.
    label = f"{project}.{sub}" if sub else project

    # A venv install writes launchers into <prefix>/bin. Check that before make runs, so a deploy
    # the user cannot complete stops early with the owning account's command (dry runs only print).
    # A venv deploy for a project with no fixed venv must say which one with --prefix. Checked for dry runs too.
    require_prefix_for_venv(project, prefix=getattr(args, "prefix", None), sub=sub)
    if sub in ("venv", "prod") and not getattr(args, "dry_run", False):
        prefix = getattr(args, "prefix", None) or VENV_LAYOUT.get(ALIASES.get(project, project))
        _check_venv_bin_writable(label, prefix)

    # Always copy the operator's env so PATH and friends are preserved,
    # then control the editable-mode + with-deps + dry-run vars
    # explicitly so deploytool is the sole source of truth (an operator
    # who happens to have DEPLOY_EDITABLE=1, DEPLOY_WITH_DEPS=1, or
    # DEPLOY_DRY_RUN=1 in their shell does not accidentally trigger that
    # mode without passing the matching flag).
    env = os.environ.copy()
    if getattr(args, "editable", False):
        env["DEPLOY_EDITABLE"] = "1"
    else:
        # Strip every editable-mode var (canonical + legacy aliases bed
        # accepts) so the per-project Makefile falls back to its wheel
        # install path. EDITABLE/DEV are bed's existing names — once
        # bed/Makefile is updated to honor them under DEPLOY_EDITABLE,
        # this strip keeps the operator from accidentally triggering
        # editable mode via a stale shell var.
        for var in ("DEPLOY_EDITABLE", "EDITABLE", "DEV"):
            env.pop(var, None)

    # --with-deps plumbing: per-project Makefiles (specifically
    # bbsengine6/py/src/Makefile precheck-editable) read
    # DEPLOY_WITH_DEPS to decide whether to hard-fail or warn-and-
    # proceed on an editable-in-venv precondition. The flag is
    # also a no-op for projects that don't read it, which is the
    # whole point — extend the contract per-project without
    # coupling deploytool to any project's invocation semantics.
    # Match the DEPLOY_EDITABLE pattern: set explicitly when the
    # matching CLI flag is passed, strip (rather than preserve) when
    # not, so a stray shell var can't accidentally flip a Makefile
    # out of its default branch.
    if getattr(args, "with_deps", False):
        env["DEPLOY_WITH_DEPS"] = "1"
    else:
        env.pop("DEPLOY_WITH_DEPS", None)

    # ENGINE_DOCROOT plumbing: per-vhost /engine/ install override for
    # bbsengine6.engine-stage / bbsengine6.engine-prod / teos.engine. The
    # operator passes ENGINE_DOCROOT=... in their shell; deploytool reads
    # it from os.environ and exports to the make subprocess so the ?=
    # defaults in bbsengine6/Makefile (parent, exported to sub-makes) and
    # bbsengine6/engine/Makefile (sub-make) resolve to the operator's path
    # instead of the zoidtechnologies.com default. Set/strip semantics
    # mirror DEPLOY_EDITABLE: set when the operator passes the var, strip
    # when unset so a stale shell var can't silently redirect /engine/ to
    # the wrong vhost. No-op for any (project, sub) that doesn't read it
    # (other subs ignore the env var). No CLI flag — env var only, matching
    # the existing DEPLOY_* plumbing contract.
    if "ENGINE_DOCROOT" in os.environ:
        env["ENGINE_DOCROOT"] = os.environ["ENGINE_DOCROOT"]
    else:
        env.pop("ENGINE_DOCROOT", None)

    dry_run = getattr(args, "dry_run", False)
    if dry_run:
        cmd.append("--dry-run")
        env["DEPLOY_DRY_RUN"] = "1"
    else:
        env.pop("DEPLOY_DRY_RUN", None)

    # DEPLOY_UPGRADE plumbing: per-project Makefiles read DEPLOY_UPGRADE
    # and add `--upgrade` to their `pip install` lines when it equals 1.
    # Inverted default vs DEPLOY_EDITABLE / DEPLOY_WITH_DEPS: those are
    # opt-in flags, so they're set to "1" when the matching CLI flag is
    # passed and stripped when it isn't. `--upgrade` is opt-out (default
    # true) so the logic is the same shape — set when enabled, strip
    # when disabled — but `getattr(args, "upgrade", True)` defaults to
    # True instead of False, matching argparse's `BooleanOptionalAction`
    # default. This keeps a stale shell var from silently downgrading a
    # fresh deploy: if the operator passed nothing and has
    # `DEPLOY_UPGRADE=` (empty) in their shell, the strip branch leaves
    # the env empty and per-project Makefiles' `ifeq ($(DEPLOY_UPGRADE),1)`
    # falls through to the non-upgrade branch, matching the CLI intent.
    if getattr(args, "upgrade", True):
        env["DEPLOY_UPGRADE"] = "1"
    else:
        env.pop("DEPLOY_UPGRADE", None)

    # --prefix: the venv install prefix for <project>.venv / <project>.prod. Set only when the flag is
    # given; a stale DEPLOY_PREFIX in the operator's shell is stripped so it cannot redirect a deploy.
    prefix = getattr(args, "prefix", None)
    if prefix:
        env["DEPLOY_PREFIX"] = prefix
    elif sub in ("venv", "prod") and VENV_LAYOUT.get(ALIASES.get(project, project)):
        # No --prefix: the venv/prod target goes to the project's registered venv (VENV_LAYOUT),
        # not the operator's ~/.venv. A project with no registered path keeps the Makefile default.
        env["DEPLOY_PREFIX"] = VENV_LAYOUT[ALIASES.get(project, project)]
    else:
        env.pop("DEPLOY_PREFIX", None)

    if dry_run:
        io.echo(f"{{yellow}}dry-run:{{/all}} {' '.join(cmd)}")
    else:
        io.echo(f"{{cyan}}running:{{/all}} {' '.join(cmd)}")
    timeout = getattr(args, "timeout", DEFAULT_TIMEOUT_SECONDS)
    result = _run_subprocess(cmd, timeout=timeout, env=env, label=label)
    if result.stdout:
        io.echo(result.stdout)
    return 0


def run_verify(args, projects):
    """Run the post-deploy verification step; abort on non-zero exit.

    Today only `bbsengine6` has a verify step (`php test_blurb_render.php`
    in `bbsengine6/php/`). Same exception contract as run_make_deploy:
    returns 0 on success, raises DeployFailed on any non-zero exit,
    timeout, or environment error. Skips silently when `bbsengine6` is
    not in `projects`.
    """
    if "bbsengine6" not in projects:
        return 0
    label = "verify.bbsengine6"
    cmd = ["php", "test_blurb_render.php"]
    project_dir = f"{SOURCE_BASE}/bbsengine6/php"
    timeout = getattr(args, "timeout", DEFAULT_TIMEOUT_SECONDS)

    if getattr(args, "dry_run", False):
        io.echo(f"{{yellow}}dry-run:{{/all}} {' '.join(cmd)} (cwd={project_dir})")
        return 0

    io.echo(f"{{cyan}}running:{{/all}} {' '.join(cmd)} (cwd={project_dir})")
    _run_subprocess(cmd, cwd=project_dir, timeout=timeout, label=label)
    io.echo("{green}verification passed{/all}")
    return 0
