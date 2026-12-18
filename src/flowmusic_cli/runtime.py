from pathlib import Path

import httpx
from pydantic import ValidationError

from .api import Api, identifier
from .auth import Row
from .commands import COMMANDS, LOCAL, validator
from .config import load, profile_name, validate
from .dotenv_file import KEYS, home, layer, update
from .errors import invalid
from .lease import lease
from .redaction import clean
from .service import Service, clip_summary, prepare, problem
from .store import Store


def config_command(kind: str, p: Row) -> Row:
    path = home() / ".env"
    if kind == "config_path":
        return {"path": str(path)}
    if kind == "config_list":
        return layer(path)
    key = p["key"].upper().removeprefix("FLOWMUSIC_")
    if key not in KEYS:
        raise invalid("Unknown configuration key.")
    if kind == "config_set":
        validate(key, p["value"])
        update(path, key, p["value"])
    if kind == "config_unset":
        update(path, key, None)
    return {key: layer(path).get(key)}


def auth_command(api: Api, kind: str, p: Row) -> Row:
    session = api.sessions
    cfg = api.cfg
    if kind == "auth_status":
        return session.status()
    if kind == "auth_list":
        return {
            "active": cfg.profile,
            "profiles": sorted(
                path.parent.name for path in (cfg.root / "profiles").glob("*/session.json")
            ),
        }
    if kind == "auth_use":
        name = profile_name(p["name"])
        if not (cfg.root / "profiles" / name / "session.json").is_file():
            raise invalid("No session for that profile.")
        update(cfg.root / ".env", "PROFILE", name)
        return {"profile": name}
    if kind == "auth_login":
        return session.login(manual=p["manual"], timeout=p["timeout"])
    if kind == "auth_logout":
        return session.logout()
    if kind == "auth_renew":
        session.session(api.client, force=True)
        return session.status()
    raise invalid("Unknown auth command.")


def perform(api: Api, kind: str, p: Row, root: Path | None) -> Row:
    if kind.startswith("auth_"):
        return auth_command(api, kind, p)
    if kind == "credits":
        return api.credits() | {
            "tier": api.get("billing/subscription")["data"]["subscription_tier"]
        }
    if kind == "models":
        return {"models": api.get("models")["models"]}
    if kind == "clips_list":
        uid = api.sessions.read()["user_id"]
        clips = api.get("clips/user/" + uid)["clips"]
        return {"clips": [clip_summary(item) for item in clips[: p["limit"]]]}
    if kind == "clips_show":
        return clip_summary(api.clip(identifier(p["clip"])))
    if kind == "clips_privacy":
        return clip_summary(api.privacy(identifier(p["clip"]), p["public"]))
    if kind == "data_list":
        return {"operations": Store(api.cfg.directory).rows(p["limit"])}
    if kind == "data_usage":
        return Store(api.cfg.directory).usage()
    if kind.startswith("library_"):
        from .library import library

        return library(api.cfg.directory, kind, p, root)
    if kind == "data_repair":
        from .audit import repair

        with lease(api.cfg.directory / "operation.lock", timeout=1):
            return repair(api, p["operation"], root)
    if kind in {"data_audit", "data_reconcile"}:
        from .audit import audit

        return audit(api.cfg.directory, kind, p, root)
    if kind.startswith("audio_"):
        from .studio import studio

        return studio(kind, p, root)
    if kind == "score_align":
        from .align import align

        return align(api, p, root)
    if kind == "batch_campaign":
        from .campaign import campaign

        return campaign(api, p, root)
    if kind.startswith(("score_", "batch_")):
        from .score import dispatch

        return dispatch(api, kind, p, root)
    prepare(api, kind, p, root)
    with lease(api.cfg.directory / "operation.lock", timeout=1):
        return Service(api).process(kind, p)


class Offline(httpx.BaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise invalid("Network calls are disabled for local audio tools and previews.")


def run(
    kind: str,
    params: Row,
    *,
    profile: str | None = None,
    env_file: str | None = None,
    sandbox: Path | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Row:
    try:
        _, options = (COMMANDS | LOCAL)[kind]
        p = validator(kind, options).model_validate(params).model_dump(exclude_none=True)
        if kind.startswith("config_"):
            return config_command(kind, p)
        flags = {
            key.upper(): str(p[key])
            for key in ("provider", "model", "format", "max_credits")
            if key in p
        }
        cfg = load(profile, env_file, **flags)
        if sandbox and cfg.values["PROVIDER"] == "gemini" and kind == "generate":
            import os

            if os.getenv("FLOWMUSIC_MCP_GEMINI") != "1":
                raise invalid("Gemini billing is disabled for this MCP server.")
        if (
            kind.startswith(("audio_", "library_"))
            or kind
            in {
                "score_align",
                "score_styles",
                "score_template",
                "score_export",
                "score_cuts",
                "score_pack",
                "data_audit",
                "data_reconcile",
            }
            or p.get("dry_run")
        ):
            transport = Offline()
        with httpx.Client(timeout=60, transport=transport) as client:
            return clean(perform(Api(cfg, client), kind, p, sandbox))
    except ValidationError:
        raise invalid("Check required arguments, ranges and types.") from None
    except Exception as exc:
        error = problem(exc)
        if not error.operation:
            error.free()
        raise error from None
