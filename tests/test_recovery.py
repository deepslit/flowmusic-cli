import sqlite3
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from test_pipeline import Fake

from flowmusic_cli.auth import Sessions
from flowmusic_cli.errors import Problem
from flowmusic_cli.jobs import PLAN
from flowmusic_cli.store import Store


def test_no_false_free_on_disk_full(logged: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    original = Store.record

    def fail(store: Store, key: str, status: str, *args: Any) -> None:
        if status in {"DONE", "PARTIAL"}:
            raise sqlite3.OperationalError("full")
        original(store, key, status, *args)

    monkeypatch.setattr(Store, "record", fail)
    fake = Fake()
    with pytest.raises(Problem) as err:
        fake.invoke("generate", prompt="intro", out_file="cue.wav")
    assert Path("cue.wav").is_file() and fake.balance == 180
    assert err.value.operation and err.value.charged == "maybe" and not err.value.retryable
    with pytest.raises(Problem) as retry:
        fake.invoke("generate", prompt="intro", out_file="cue.wav")
    assert retry.value.operation == err.value.operation and fake.balance == 180


def test_no_identity_swap(logged: Sessions) -> None:
    other = logged.read() | {"user_id": str(UUID(int=2))}
    logged.logout()
    with pytest.raises(Problem):
        logged.save(other)
    assert not logged.path.exists()


def test_download_before_settlement(logged: Sessions) -> None:
    fake = Fake()
    fake.fail = "settle"
    op = fake.invoke("generate", prompt="light")["operation"]
    fake.fail = ""
    fake.invoke("clips_download", clip="another", out_file="other.wav")
    assert fake.invoke("data_resume", operation=op)["observed_tokens"] == 60


def test_planning_alone_not_rendered(logged: Sessions) -> None:
    class Expensive(Fake):
        def stream(self) -> httpx.Response:
            self.balance -= 15
            return super().stream()

    fake = Expensive()
    with pytest.raises(Problem) as err:
        fake.invoke("generate", prompt="night", max_credits=5)
    with pytest.raises(Problem) as resumed:
        fake.invoke("data_resume", operation=err.value.operation)
    assert resumed.value.code == "plan_only"
    assert [r["tool_name"] for r in fake.received] == [PLAN]
    assert fake.invoke("data_list")["operations"][0]["status"] != "DONE"


def test_versioned_reroll(logged: Sessions) -> None:
    fake = Fake()
    first = fake.invoke("generate", prompt="sale", request_id="v1", out_file="ad.wav")
    assert (
        fake.invoke("generate", prompt="sale", request_id="v1", out_file="ad.wav", max_credits=6)[
            "operation"
        ]
        == first["operation"]
    )
    with pytest.raises(Problem):
        fake.invoke("generate", prompt="winter", request_id="v1")
    fake.invoke("generate", prompt="sale", request_id="v2", out_file="ad2.wav")
    assert fake.balance == 120
