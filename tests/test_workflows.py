import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenarios, then, when
from test_pipeline import Fake, sample
from test_short_video import tone

from flowmusic_cli.auth import Row, Sessions
from flowmusic_cli.errors import Problem
from flowmusic_cli.jobs import RENDER
from flowmusic_cli.runtime import run
from flowmusic_cli.store import Store

scenarios("features/studio.feature")


@given("a library with an original and an edited revision", target_fixture="pair")
def revisions() -> tuple[Row, Row]:
    Path("one.wav").write_bytes(tone())
    Path("two.wav").write_bytes(tone(960))
    first = run("library_add", {"file": "one.wav", "tags": "ambient, travel"})
    second = run("library_add", {"file": "two.wav", "parent": first["id"], "title": "<demo>"})
    return first, second


@when("I export an A/B audition", target_fixture="ab")
def audition(pair: tuple[Row, Row]) -> Row:
    return run(
        "library_compare", {"first": pair[0]["id"], "second": pair[1]["id"], "out_dir": "ab"}
    )


@then("both versions are available and retain distinct files")
def check_ab(pair: tuple[Row, Row], ab: Row) -> None:
    html = Path(ab["preview"]).read_text(encoding="utf-8")
    assert "&lt;demo&gt;" in html and html.count("<audio ") == 2
    assert Path(ab["audio"][0]).read_bytes() == tone()
    assert Path(ab["audio"][1]).read_bytes() == tone(960)
    assert len(run("library_show", {"asset": pair[1]["id"]})["versions"]) == 2


@given("a simulated delivery whose file was lost", target_fixture="delivery")
def lost(logged: Sessions) -> tuple[Fake, str]:
    fake = Fake()
    result = fake.invoke("generate", prompt="intro", out_file="lost.wav")
    Path("lost.wav").unlink()
    return fake, result["operation"]


@when("I audit and repair the missing file")
def fix(delivery: tuple[Fake, str]) -> None:
    fake, op = delivery
    assert fake.invoke("data_audit")["deliveries"][0]["status"] == "missing"
    assert fake.invoke("data_repair", operation=op)["repaired"]
    assert not fake.invoke("data_repair", operation=op)["repaired"]


@then("the checksum matches and no generation is repeated")
def check_fix(delivery: tuple[Fake, str]) -> None:
    fake, _ = delivery
    assert Path("lost.wav").read_bytes() == sample()
    assert not fake.invoke("data_audit")["needs_attention"]
    assert len(fake.received) == 2 and fake.balance == 180


@given("two separate scores with one new track each", target_fixture="producer")
def campaign(logged: Sessions) -> Fake:
    for key in ("talk", "travel"):
        run("score_template", {"file": key + ".toml", "style": key, "seconds": 4})
    Path("campaign.toml").write_text('projects=["talk.toml","travel.toml"]')
    return Fake()


@when("I run the campaign with five credits")
def underfunded(producer: Fake) -> None:
    result = producer.invoke("batch_campaign", file="campaign.toml", dry_run=True)
    assert result["estimated_total_credits"] == 10 and not Path("out").exists()
    with pytest.raises(Problem):
        producer.invoke("batch_campaign", file="campaign.toml", max_credits=5)


@then("neither project is submitted")
def no_requests(producer: Fake) -> None:
    assert not producer.calls and not producer.received


@when("I lose the first receipt and resume after balance recovery")
def campaign_resume(producer: Fake) -> None:
    if not shutil.which("ffmpeg"):
        pytest.skip("requires ffmpeg")
    with patch("test_pipeline.sample", return_value=tone()):
        producer.fail = "settle"
        with pytest.raises(Problem) as error:
            producer.invoke("batch_campaign", file="campaign.toml", max_credits=10)
        assert error.value.code == "pending" and producer.balance == 180
        producer.fail = ""
        with pytest.raises(Problem):
            producer.invoke("batch_campaign", file="campaign.toml", resume=True, max_credits=5)
        result = producer.invoke(
            "batch_campaign", file="campaign.toml", resume=True, max_credits=10
        )
        assert len(result["projects"]) == 2 and result["project_observed_tokens"] == 120


@then("both mixes are complete and the producer rendered twice in total")
def campaign_done(producer: Fake) -> None:
    before = producer.calls.copy()
    report = producer.invoke("batch_campaign", file="campaign.toml")
    assert report["estimated_new_credits"] == 0
    assert all(p["reused_mix"] and Path(p["audio"]["path"]).exists() for p in report["projects"])
    assert (
        before == producer.calls and sum(r["tool_name"] == RENDER for r in producer.received) == 2
    )


def test_manual_reconciliation_separate_from_observation(logged: Sessions) -> None:
    fake = Fake()
    fake.fail = "settle"
    op = fake.invoke("generate", prompt="a")["operation"]
    with pytest.raises(Problem) as pending:
        fake.invoke("generate", prompt="b", out_file="next.wav")
    assert pending.value.operation == op
    assert (
        fake.invoke("data_reconcile", operation=op, confirmed_tokens=60)["confirmed_tokens"] == 60
    )
    with pytest.raises(Problem):
        fake.invoke("data_reconcile", operation=op, confirmed_tokens=50)
    usage = fake.invoke("data_usage")
    assert (
        usage["observed_tokens"] == 0 and usage["confirmed_tokens"] == 60 and not usage["pending"]
    )
    assert Store(logged.cfg.directory).find(op)["tokens_after"] is None
    fake.fail = ""
    fake.invoke("generate", prompt="b", out_file="next.wav")
    assert fake.balance == 120


def test_repair_cannot_overwrite_changed_audio(logged: Sessions) -> None:
    fake = Fake()
    op = fake.invoke("generate", prompt="x", out_file="mix.wav")["operation"]
    Path("mix.wav").write_bytes(tone())
    assert fake.invoke("data_audit")["deliveries"][0]["status"] == "changed"
    with pytest.raises(Problem) as error:
        fake.invoke("generate", prompt="x", out_file="mix.wav")
    assert error.value.code == "delivery" and fake.balance == 180
    with pytest.raises(Problem):
        fake.invoke("data_repair", operation=op)
    assert Path("mix.wav").read_bytes() == tone()
    Path("mix.wav").unlink()
    with patch("test_pipeline.sample", return_value=tone()), pytest.raises(Problem):
        fake.invoke("data_repair", operation=op)
    assert not Path("mix.wav").exists()


def test_invalid_later_project_blocks_whole_campaign(logged: Sessions) -> None:
    fake = campaign(logged)
    Path("travel.toml").write_text("not a toml")
    with pytest.raises(Problem):
        fake.invoke("batch_campaign", file="campaign.toml", max_credits=10)
    assert not fake.calls


def test_bound_library(tmp_path: Path) -> None:
    first, _ = revisions()
    assert run("library_add", {"file": "one.wav"})["reused"]
    run("library_update", {"asset": first["id"], "tags": "旅行,travel", "rating": 5})
    assert len(run("library_list", {"tag": "Travel", "min_rating": 5})["items"]) == 1
    root = tmp_path / "media"
    root.mkdir()
    assert not run("library_list", {}, sandbox=root)["items"]
    with pytest.raises(Problem):
        run("library_show", {"asset": first["id"]}, sandbox=root)
    run("score_template", {"file": "from-library.toml", "asset": first["id"], "seconds": 3})
    if shutil.which("ffmpeg"):
        assert run("score_export", {"file": "from-library.toml"})["audio"]["duration"] == 3
    Path("one.wav").write_bytes(tone(920))
    assert run("library_show", {"asset": first["id"]})["state"] == "changed"
    with pytest.raises(Problem):
        run("score_export", {"file": "from-library.toml"})
