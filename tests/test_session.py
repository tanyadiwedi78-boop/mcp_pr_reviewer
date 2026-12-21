import json
from pathlib import Path

from repair_agent import session
from repair_agent.model import ToolCall, load_calls


def test_start_writes_a_run_started_line(tmp_path):
    made = session.start(tmp_path, "proj", "tests/test_x.py::test_y")
    assert made.path.parent == tmp_path
    rows = [json.loads(line) for line in made.path.read_text().splitlines()]
    assert rows[0]["kind"] == "run_started"
    assert rows[0]["target"] == "tests/test_x.py::test_y"


def test_each_record_lands_on_disk_at_once(tmp_path):
    made = session.start(tmp_path, "proj", "target")
    made.record("model_call", step=1, call={"tool": "read_file"})
    on_disk = made.path.read_text().splitlines()
    assert len(on_disk) == 2
    assert json.loads(on_disk[-1])["call"]["tool"] == "read_file"


def test_load_reads_a_session_back(tmp_path):
    made = session.start(tmp_path, "proj", "target")
    made.record("finished", status="fixed", reason="the test passes")
    loaded = session.load(made.path)
    assert [event["kind"] for event in loaded.events] == ["run_started", "finished"]


def test_latest_picks_the_newest_file(tmp_path):
    first = session.start(tmp_path, "proj", "one")
    second = session.start(tmp_path, "proj", "two")
    if second.path == first.path:
        return  # same second, same file: nothing to choose between
    assert session.latest(tmp_path).path == second.path


def test_recorded_calls_are_ready_to_replay(tmp_path):
    made = session.start(tmp_path, "proj", "target")
    made.record("model_call", step=1, call={"tool": "read_file", "path": "calc.py"})
    made.record("model_call", step=2, call={"tool": "propose_patch", "file": "calc.py"})
    calls = session.recorded_calls(made)
    assert [call["tool"] for call in calls] == ["read_file", "propose_patch"]


def test_replay_text_says_what_happened(tmp_path):
    made = session.start(tmp_path, "proj", "target")
    made.record("model_call", step=1, call={"tool": "read_file"})
    made.record("tool_result", step=1, tool="read_file", summary="def add")
    made.record("finished", status="fixed", reason="the test passes")
    text = session.replay_text(made)
    assert "read_file" in text
    assert "finished: fixed" in text


def test_a_run_writes_a_session_and_a_resume_replays_it(tmp_path, sample_project):
    from repair_agent.guardrails import Limits
    from repair_agent.loop import run_repair
    from repair_agent.model import ReplayModel, ScriptedModel

    calls = [ToolCall(tool="read_file", path="calc.py", reason="add subtracts"),
             ToolCall(tool="propose_patch", file="calc.py", function="add",
                      replacement='def add(a: int, b: int) -> int:\n    return a + b\n',
                      reason="this is the cause")]
    first = session.start(tmp_path / "runs", str(sample_project), "tests/test_calc.py::test_add")
    report = run_repair(source_project=sample_project, target_test="tests/test_calc.py::test_add",
                        model=ScriptedModel(list(calls)), approve=lambda diff: True,
                        limits=Limits(max_attempts=3, timeout_seconds=60), session=first)
    assert report.status == "fixed"
    assert first.of_kind("model_call")
    assert first.of_kind("patch")
    assert first.of_kind("finished")[0]["status"] == "fixed"

    def no_live_model(prompt):
        raise AssertionError("the resume must not need a provider")

    saved = session.load(first.path)
    replay = ReplayModel(load_calls(session.recorded_calls(saved)), no_live_model)
    second = session.start(tmp_path / "runs", str(sample_project), "tests/test_calc.py::test_add")
    again = run_repair(source_project=sample_project, target_test="tests/test_calc.py::test_add",
                       model=replay, approve=lambda diff: True,
                       limits=Limits(max_attempts=3, timeout_seconds=60), session=second)
    assert again.status == "fixed"
    assert replay.replayed == 2
    assert len(second.of_kind("model_call")) == 2
