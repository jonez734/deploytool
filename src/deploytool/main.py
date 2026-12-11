from bbsengine6 import io

from . import lib


def buildargs(args, **kwargs):
    return lib.buildargs(args, **kwargs)


def init(args, **kwargs) -> bool:
    return True


def access(args, op, **kwargs) -> bool:
    return True


def main(args, **kwargs):
    if getattr(args, "fill_wheelhouse", None):
        try:
            return lib.run_fill_wheelhouse(args.fill_wheelhouse, args)
        except (lib.DeployFailed, ValueError, FileNotFoundError, KeyError) as e:
            io.echo(f"deploy aborted: {e}", level="error")
            return 1
    if not args.projects:
        io.echo("deploy: name a project, or use --fill-wheelhouse INSTANCE", level="error")
        return 2
    projects = lib.resolve(args.projects, with_deps=getattr(args, "with_deps", False))

    # Group subs by base so callers see what's being built per project
    # (e.g. "bbsengine6 (tui, www)" rather than two flat entries).
    grouped = []
    current_base = None
    for project, sub in projects:
        if project != current_base:
            grouped.append((project, []))
            current_base = project
        grouped[-1][1].append(sub)

    order_parts = []
    for base, subs in grouped:
        if any(s is None for s in subs):
            order_parts.append(base)
        else:
            order_parts.append(f"{base} ({', '.join(subs)})")
    io.echo(f"{{bold}}deploy order:{{/all}} {', '.join(order_parts)}")

    for project, sub in projects:
        label = f"{project}.{sub}" if sub else project
        io.echo(f"{{f6}}{{bold}}=== {label} ==={{/all}}")
        try:
            lib.run_make_deploy(args, project, sub)
        except lib.DeployFailed as e:
            io.echo(
                f"deploy aborted: {{bold}}{e.label}{{/all}} exited with rc={e.rc}",
                level="error",
            )
            return 1

    if getattr(args, "verify", False):
        io.echo(f"{{f6}}{{bold}}=== verify ==={{/all}}")
        project_names = [name for name, _ in projects]
        try:
            lib.run_verify(args, project_names)
        except lib.DeployFailed as e:
            io.echo(
                f"deploy aborted: {{bold}}{e.label}{{/all}} exited with rc={e.rc}",
                level="error",
            )
            return 1

    if not getattr(args, "keep_build", False):
        removed, warnings = lib.cleanup_build_dirs(projects)
        for path in removed:
            io.echo(f"cleanup: removed {path}")
        for message in warnings:
            io.echo(f"{{yellow}}cleanup warning:{{/all}} {message}", level="warn")
    io.echo(f"{{f6}}{{green}}deploy complete{{/all}}")
    return 0
