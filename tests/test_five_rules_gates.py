import json
import sys
import pytest

from openbrain.task_graph import TaskGraph
from openbrain.gates import GateEngine


@pytest.fixture
def graph(tmp_path):
    return TaskGraph(db_path=str(tmp_path / "test_five_rules_gates.db"))


@pytest.fixture
def gates(graph):
    return GateEngine(graph)


def test_require_evidence_rejects_missing_evidence_and_command(graph, gates):
    task_id = graph.create_task(title="Rule 01 missing evidence")
    gates.attach_gate(task_id, "qa")

    ok, msg = gates.certify_qa_gate(task_id, require_evidence=True)
    assert ok is False
    assert "Evidence artifact or verification command is required" in msg


def test_require_evidence_rejects_nonexistent_and_empty_file(graph, gates, tmp_path):
    task_id = graph.create_task(title="Rule 01 bad artifact")
    gates.attach_gate(task_id, "qa")

    ok, msg = gates.certify_qa_gate(
        task_id,
        evidence_path=str(tmp_path / "does_not_exist.json"),
        require_evidence=True,
    )
    assert ok is False
    assert "not found" in msg

    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("", encoding="utf-8")
    ok, msg = gates.certify_qa_gate(
        task_id,
        evidence_path=str(empty_file),
        require_evidence=True,
    )
    assert ok is False
    assert "empty" in msg


def test_require_evidence_rejects_failing_json_and_failing_command(graph, gates, tmp_path):
    task_id = graph.create_task(title="Rule 01 failing json/cmd")
    gates.attach_gate(task_id, "qa")

    bad_json = tmp_path / "report.json"
    bad_json.write_text(json.dumps({"ok": False, "passed": False}), encoding="utf-8")
    ok, msg = gates.certify_qa_gate(
        task_id,
        evidence_path=str(bad_json),
        require_evidence=True,
    )
    assert ok is False
    assert "failure" in msg.lower()

    fail_cmd = f'"{sys.executable}" -c "import sys; sys.exit(2)"'
    ok, msg = gates.certify_qa_gate(
        task_id,
        verify_command=fail_cmd,
        require_evidence=True,
    )
    assert ok is False
    assert "Verification command failed (exit 2)" in msg


def test_require_evidence_passes_with_valid_artifact_and_command(graph, gates, tmp_path):
    t1 = graph.create_task(title="Rule 01 valid artifact")
    gates.attach_gate(t1, "qa")
    good_json = tmp_path / "ok.json"
    good_json.write_text(json.dumps({"ok": True, "passed": True}), encoding="utf-8")

    ok, msg = gates.certify_qa_gate(
        t1,
        evidence_path=str(good_json),
        require_evidence=True,
    )
    assert ok is True, msg
    meta1 = graph.get_task(t1)["gate_metadata"]
    assert "evidence_sha256" in meta1
    assert len(meta1["evidence_sha256"]) == 64

    t2 = graph.create_task(title="Rule 01 valid command")
    gates.attach_gate(t2, "qa")
    pass_cmd = f'"{sys.executable}" -c "print(\'verified\')"'
    ok, msg = gates.certify_qa_gate(
        t2,
        verify_command=pass_cmd,
        require_evidence=True,
    )
    assert ok is True, msg
    meta2 = graph.get_task(t2)["gate_metadata"]
    assert meta2["verify_exit_code"] == 0
    assert "verified" in meta2["verify_output_snippet"]


def test_require_author_fails_closed_when_no_author_recorded(graph, gates):
    t1 = graph.create_task(title="Rule 03 no author flag")
    gates.attach_gate(t1, "qa")
    ok, msg = gates.certify_qa_gate(t1, engineer_signature="reviewer-1", require_author=True)
    assert ok is False
    assert "no recorded author_id/claimed_by" in msg

    t2 = graph.create_task(title="Rule 03 no author metadata")
    gates.attach_gate(t2, "qa", metadata={"require_independent_author": True})
    ok, msg = gates.certify_qa_gate(t2, engineer_signature="reviewer-1")
    assert ok is False
    assert "no recorded author_id/claimed_by" in msg


def test_require_author_rejects_matching_session_and_passes_independent(graph, gates):
    task_id = graph.create_task(title="Rule 03 session check")
    gates.attach_gate(
        task_id,
        "qa",
        metadata={"author_id": "builder-1", "author_session_id": "sess-abc"},
    )

    ok, msg = gates.certify_qa_gate(
        task_id,
        engineer_signature="reviewer-1",
        require_author=True,
        reviewer_session_id="sess-abc",
    )
    assert ok is False
    assert "matches author session" in msg

    ok, msg = gates.certify_qa_gate(
        task_id,
        engineer_signature="reviewer-1",
        require_author=True,
        reviewer_session_id="sess-xyz",
    )
    assert ok is True, msg
