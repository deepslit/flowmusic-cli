import json
import sys
from typing import Any

import click
from rich.console import Console

from .auth import Row
from .commands import COMMANDS, LOCAL, Params
from .errors import Problem, invalid
from .redaction import audit, clean
from .runtime import run


def emit(payload: Row, as_json: bool) -> None:
    if as_json:
        # A pipe may inherit a legacy Windows encoding. Keep JSON decodable by UTF-8 agents.
        escape = (sys.stdout.encoding or "").lower() not in {"utf-8", "utf8"}
        click.echo(json.dumps(clean(payload), ensure_ascii=escape, allow_nan=False))
    else:
        Console().print_json(data=clean(payload), ensure_ascii=False)


def globals_first(args: list[str]) -> list[str]:
    first: list[str] = []
    rest: list[str] = []
    tokens = iter(args)
    for token in tokens:
        if token == "--":  # noqa: S105
            rest.extend([token, *tokens])
            break
        if token in ("--env-file", "--profile"):
            first.extend([token, next(tokens, "")])
        elif token in ("--json", "--verbose") or token.startswith(("--env-file=", "--profile=")):
            first.append(token)
        else:
            rest.append(token)
    return first + rest


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--profile", help="Independent Flow Music profile.")
@click.option("--env-file", type=str, help="Replace the working directory .env.")
@click.option("--json", "as_json", is_flag=True, help="Print one JSON result.")
@click.option("--verbose", is_flag=True, help="Write structured diagnostics to stderr.")
@click.version_option(package_name="flowmusic-cli")
@click.pass_context
def cli(ctx: click.Context, **options: Any) -> None:
    """Create and manage music in a dedicated Flow Music account."""
    ctx.obj = options


def command(name: str, desc: str, params: Params) -> click.Command:
    @click.pass_obj
    def callback(opts: Row, **kwargs: Any) -> None:
        if opts["verbose"]:
            audit("command", name=name)
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        data = run(name, kwargs, profile=opts["profile"], env_file=opts["env_file"])
        emit(data, opts["as_json"])

    return click.Command(
        name.split("_")[-1],
        callback=callback,
        help=desc,
        params=[p.cli(k) for k, p in params.items()],
    )


def commands() -> None:
    groups: dict[str, click.Group] = {}
    for name, (desc, params) in (COMMANDS | LOCAL).items():
        parent = cli
        if "_" in name:
            prefix = name.split("_")[0]
            if prefix not in groups:
                groups[prefix] = click.Group(prefix)
                cli.add_command(groups[prefix])
            parent = groups[prefix]
        parent.add_command(command(name, desc, params))


commands()


def serve(opts: Row, port: int | None, allow_generation: bool, root: str | None) -> None:
    from .server import start

    start(opts["profile"], opts["env_file"], port, allow_generation, root)


@cli.group("mcp", invoke_without_command=True)
@click.pass_context
def mcp_group(ctx: click.Context) -> None:
    """Start a local MCP server (stdio by default)."""
    if ctx.invoked_subcommand is None:
        serve(ctx.obj, None, False, None)


@mcp_group.command("run")
@click.option("--allow-generation", is_flag=True)
@click.option("--root")
@click.pass_obj
def stdio(opts: Row, allow_generation: bool, root: str | None) -> None:
    """Serve tools over stdio."""
    serve(opts, None, allow_generation, root)


@cli.command("serve")
@click.option("--port", type=click.IntRange(1, 65535), default=8765)
@click.option("--allow-generation", is_flag=True)
@click.option("--root")
@click.pass_obj
def http_server(opts: Row, port: int, allow_generation: bool, root: str | None) -> None:
    """Serve authenticated Streamable HTTP on loopback."""
    serve(opts, port, allow_generation, root)


def main() -> int:
    argv = globals_first(sys.argv[1:])
    try:
        cli.main(args=argv, prog_name="flowmusic", standalone_mode=False)
        return 0
    except click.UsageError as exc:
        parameter = exc.param.name if isinstance(exc, click.BadParameter) and exc.param else None
        problem = invalid(
            "Check command arguments" + (" for " + parameter if parameter else "") + ". Use --help."
        )
    except Problem as exc:
        problem = exc
    except (click.Abort, KeyboardInterrupt):
        return 130
    except Exception:
        problem = Problem("internal", "Unexpected failure. Check data list before retrying.")
    emit(problem.result(), "--json" in argv)
    return problem.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
