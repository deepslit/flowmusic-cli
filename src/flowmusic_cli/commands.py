import inspect
from dataclasses import dataclass
from typing import Annotated, Any, Literal

import click
from pydantic import BaseModel, ConfigDict, Field, create_model

from .presets import STYLES


@dataclass(frozen=True)
class Param:
    annotation: Any = str
    default: Any = None
    positional: bool = False
    bounds: tuple[int, int] | None = None
    choices: tuple[str, ...] = ()

    def typed(self) -> Any:
        if self.choices:
            literal: Any = Literal
            hint: Any = literal[self.choices]
        elif self.bounds:
            lo, hi = self.bounds
            hint = Annotated[self.annotation, Field(strict=True, ge=lo, le=hi)]
        else:
            hint = self.annotation
        return hint | None if self.default is None else hint

    def cli(self, name: str) -> click.Parameter:
        typ: Any = self.annotation
        if self.bounds:
            typ = (click.IntRange if typ is int else click.FloatRange)(*self.bounds)
        if self.choices:
            typ = click.Choice(self.choices)
        if self.positional:
            return click.Argument([name], type=typ, required=self.default is ...)
        flag = "--" + name.replace("_", "-")
        if name == "public":
            flag = "--public/--private"
        return click.Option(
            [flag],
            type=typ,
            default=None if self.default is ... else self.default,
            is_flag=typ is bool,
            required=self.default is ...,
        )


Params = dict[str, Param]
REQ = Param(str, ..., True)
TEXT = Param()
BOOL = Param(bool, False)
LIMIT = Param(int, 25, bounds=(1, 1000))
COST = {"max_credits": Param(int, None, bounds=(1, 86400)), "request_id": TEXT}
MODEL = {
    "model": Param(choices=("lyria4", "lyria3.5", "lyria3-pro")),
    "provider": Param(choices=("flowmusic", "gemini")),
}
FORMAT = {"format": Param(choices=("wav", "m4a", "both"))}
DEST = FORMAT | {"out_file": TEXT}
MUSIC = {
    "title": TEXT,
    "bpm": Param(int, None, bounds=(20, 300)),
    "lyrics": TEXT,
    "lyrics_file": TEXT,
    "instrumental": BOOL,
    "ref": TEXT,
}
SECONDS = Param(int, None, bounds=(1, 300))
RENDER = DEST | COST | MODEL | {"public": BOOL}
PROJECT = {"file": REQ, "out_dir": TEXT, "version": TEXT}
CUTS = PROJECT | {"lengths": Param(str, "15,30,60"), "music_only": BOOL}
OUTPUT = Param(str, ...)
RATING = Param(int, None, bounds=(0, 5))
RUN = PROJECT | {"dry_run": BOOL, "resume": BOOL, "max_credits": COST["max_credits"]}
COMMANDS: dict[str, tuple[str, Params]] = {
    "score_align": (
        "Snap adjacent music cues to measured beats or onsets and save a new TOML.",
        {
            "file": REQ,
            "out_file": OUTPUT,
            "out_dir": TEXT,
            "window_ms": Param(int, 120, bounds=(1, 500)),
            "mode": Param(str, "beats", choices=("beats", "onsets")),
        },
    ),
    "audio_audition": (
        "Loop the same edit region in two local files. Save a standalone A/B HTML player.",
        {
            "file": REQ,
            "revision": REQ,
            "start": Param(float, ..., bounds=(0, 1800)),
            "end": Param(float, ..., bounds=(0, 1800)),
            "context": Param(float, 1.0, bounds=(0, 10)),
            "out_file": OUTPUT,
        },
    ),
    "audio_cut": (
        "Extract a local WAV range in seconds with optional fades.",
        {
            "file": REQ,
            "out_file": OUTPUT,
            "start": Param(float, 0.0, bounds=(0, 1800)),
            "end": Param(float, ..., bounds=(0, 1800)),
            "fade_in": Param(float, 0.0, bounds=(0, 30)),
            "fade_out": Param(float, 0.0, bounds=(0, 30)),
        },
    ),
    "audio_beats": (
        "Estimate tempo and transients locally. Optional CSV for editors.",
        {"file": REQ, "out_file": TEXT},
    ),
    "audio_validate": (
        "Check duration, silence, integrated loudness and true peak.",
        {"file": REQ, "seconds": SECONDS, "lufs": Param(int, None, bounds=(-30, -9))},
    ),
    "audio_loop": (
        "Repeat a bed with crossfades and a final fade.",
        {
            "file": REQ,
            "out_file": OUTPUT,
            "seconds": Param(int, 30, bounds=(1, 300)),
            "crossfade_ms": Param(int, 200, bounds=(1, 5000)),
        },
    ),
    "audio_remix": (
        "Mix local stems using a TOML layer list with gain, mute and solo.",
        {"file": REQ, "out_file": OUTPUT},
    ),
    "library_add": (
        "Index an audio file by content, optionally as a child of a prior version.",
        {"file": REQ, "title": TEXT, "tags": TEXT, "parent": TEXT, "rating": RATING},
    ),
    "library_list": (
        "Search local audio by title, tag and minimum rating.",
        {"query": TEXT, "tag": TEXT, "min_rating": RATING, "limit": LIMIT},
    ),
    "library_show": ("Verify a local library entry and show its revision tree.", {"asset": REQ}),
    "library_update": (
        "Change the local title, comma-separated tags or star rating.",
        {"asset": REQ, "title": TEXT, "tags": TEXT, "rating": RATING},
    ),
    "library_compare": (
        "Create an offline A/B listening page for two library versions.",
        {"first": REQ, "second": REQ, "out_dir": OUTPUT},
    ),
    "data_repair": (
        "Re-download missing audio for a delivered operation without rendering.",
        {"operation": REQ},
    ),
    "data_audit": (
        "Audit unresolved operations and missing or altered deliveries locally.",
        {"limit": LIMIT},
    ),
    "batch_campaign": (
        "Preview or run several score manifests against one total budget.",
        {k: v for k, v in RUN.items() if k != "version"},
    ),
    "score_pack": (
        "Bundle offline cuts, timeline, QA, beat CSVs and a local player in a ZIP.",
        CUTS | {"out_file": OUTPUT},
    ),
    "score_styles": ("List short-video styles, section ideas and target tempos.", {}),
    "score_template": (
        "Create an editable short-video TOML file. Media paths are relative to it.",
        {
            "file": REQ,
            "style": Param(str, "talk", choices=tuple(STYLES)),
            "seconds": Param(int, 30, bounds=(1, 300)),
            "source": TEXT,
            "asset": TEXT,
            "voice": TEXT,
            "topic": TEXT,
            "name": TEXT,
        },
    ),
    "score_cuts": (
        "Export multiple lengths offline. Re-time cues without stretching speech or music.",
        CUTS,
    ),
    "score_export": (
        "Mix existing tracks and optional voice into a WAV and timeline offline.",
        PROJECT | {"music_only": BOOL},
    ),
    "score_run": (
        "Preview with --dry-run or generate missing tracks and mix with a total budget.",
        RUN,
    ),
    "batch_run": (
        "Preview or deliver the tracks in a TOML file without mixing.",
        {k: v for k, v in RUN.items() if k != "version"},
    ),
    "audio_inspect": ("Measure duration, peak, mean level and silence offline.", {"file": REQ}),
    "audio_normalize": (
        "Normalize a local file to a target loudness using FFmpeg.",
        {"file": REQ, "out_file": Param(str, ...), "lufs": Param(int, -16, bounds=(-30, -9))},
    ),
    "credits": ("Show remaining tokens, displayed credits and subscription tier.", {}),
    "models": ("List live models and reference audio limits.", {}),
    "plan": (
        "Request a Lyria 4 song plan. May use credits. Save with out_file.",
        {"prompt": REQ, "length": SECONDS, "out_file": TEXT} | MUSIC | COST | MODEL,
    ),
    "generate": (
        "Generate from a prompt or a saved plan. Estimated 5 credits. "
        "Private disables remix, links remain accessible.",
        {"prompt": Param(str, None, True), "plan": TEXT, "duration": SECONDS, "trim": BOOL}
        | MUSIC
        | RENDER,
    ),
    "edit": (
        "Edit a clip, a region in seconds or a conversation. May use credits.",
        {
            "target": REQ,
            "instruction": REQ,
            "start": Param(float, None, bounds=(0, 86400)),
            "end": Param(float, None, bounds=(0, 86400)),
            "conversation": BOOL,
        }
        | RENDER,
    ),
    "stems": (
        "Separate and download stems. Estimated 10 tokens.",
        {"clip": REQ, "out_dir": TEXT} | FORMAT | COST,
    ),
    "clips_list": ("List recent clips for this account.", {"limit": LIMIT}),
    "clips_show": ("Show clip metadata.", {"clip": REQ}),
    "clips_download": (
        "Download an existing clip without overwriting files.",
        {"clip": REQ} | DEST,
    ),
    "clips_privacy": (
        "Set allow_public_use and verify it. Links may remain accessible.",
        {"clip": REQ, "public": Param(bool, ...)},
    ),
    "data_list": ("Show local operations and file paths.", {"limit": LIMIT}),
    "data_usage": ("Count distinct completed or partial output assets. Local records only.", {}),
    "data_resume": (
        "Recover an existing job without resubmission. May apply remix setting.",
        {"operation": REQ, "out_dir": TEXT} | DEST,
    ),
    "auth_status": ("Check local login and expiry.", {}),
}
LOCAL: dict[str, tuple[str, Params]] = {
    "data_reconcile": (
        "Record an independently confirmed charge for an unresolved operation.",
        {"operation": REQ, "confirmed_tokens": Param(int, ..., bounds=(0, 1036800))},
    ),
    "auth_login": (
        "Sign in once. The dedicated window closes automatically. "
        "Use --manual for regular Chrome and close it after sign-in. "
        "--timeout is in seconds (default 600).",
        {"manual": BOOL, "timeout": Param(int, 600, bounds=(1, 3600))},
    ),
    "auth_list": ("List local profile names.", {}),
    "auth_use": ("Select a local profile.", {"name": REQ}),
    "auth_renew": ("Rotate the session with an exclusive lock.", {}),
    "auth_logout": ("Forget this profile's local session.", {}),
    "config_get": ("Read one home configuration key.", {"key": REQ}),
    "config_set": ("Set a non-secret home configuration value.", {"key": REQ, "value": REQ}),
    "config_unset": ("Unset one home configuration key.", {"key": REQ}),
    "config_path": ("Show the home configuration path.", {}),
    "config_list": ("List stored home configuration.", {}),
}
PAID = {"plan", "generate", "edit", "stems"}


def signature(params: Params) -> inspect.Signature:
    fields = [
        inspect.Parameter(
            k,
            inspect.Parameter.KEYWORD_ONLY,
            annotation=v.typed(),
            default=inspect.Parameter.empty if v.default is ... else v.default,
        )
        for k, v in params.items()
    ]
    return inspect.Signature(fields, return_annotation=dict[str, Any])


def validator(name: str, params: Params) -> type[BaseModel]:
    fields: dict[str, Any] = {key: (p.typed(), p.default) for key, p in params.items()}
    return create_model(
        name, __config__=ConfigDict(extra="forbid", strict=True, allow_inf_nan=False), **fields
    )
