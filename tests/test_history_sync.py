import os
import json
import tempfile
import pytest
from datetime import datetime, timezone

from openbrain.memory_engine import MemoryEngine
from openbrain.watchdog import HealthPatrol
from openbrain.history_sync import (
    ConversationHistorySyncer,
    ClaudeCodeTranscriptAdapter,
    DecisionTrailAdapter,
    extract_reflection_markers,
    parse_iso_datetime,
    clean_user_content
)

def test_parse_iso_datetime():
    # SQLite CURRENT_TIMESTAMP format
    dt_sqlite = parse_iso_datetime("2026-09-26 05:01:18")
    assert dt_sqlite is not None
    assert dt_sqlite.year == 2026
    assert dt_sqlite.month == 9
    assert dt_sqlite.day == 26
    assert dt_sqlite.hour == 5
    assert dt_sqlite.tzinfo == timezone.utc

    # ISO format with Z
    dt_z = parse_iso_datetime("2026-09-25T22:02:35Z")
    assert dt_z is not None
    assert dt_z.year == 2026
    assert dt_z.hour == 22

    # ISO format with offset
    dt_offset = parse_iso_datetime("2026-09-25T15:02:35-07:00")
    assert dt_offset is not None
    assert dt_offset.astimezone(timezone.utc).hour == 22

    # Invalid / empty
    assert parse_iso_datetime("") is None
    assert parse_iso_datetime("not-a-date") is None

def test_clean_user_content():
    raw = (
        "<USER_REQUEST>\n"
        "Build a new feature for SeikoClaw.\n"
        "</USER_REQUEST>\n"
        "<ADDITIONAL_METADATA>\n"
        "Current local time: 2026-09-25\n"
        "</ADDITIONAL_METADATA>\n"
        "<USER_SETTINGS_CHANGE>\n"
        "Model switched\n"
        "</USER_SETTINGS_CHANGE>"
    )
    cleaned = clean_user_content(raw)
    assert cleaned == "Build a new feature for SeikoClaw."

def test_extract_project_name():
    syncer = ConversationHistorySyncer()
    
    steps = [
        {
            "step_index": 0,
            "type": "USER_INPUT",
            "content": "<user_information> d:\\DevWorkspace\\Tactical-Adberrain -> Saikojin/Tactical-Adberrain </user_information>"
        },
        {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [
                {
                    "name": "view_file",
                    "args": {"AbsolutePath": "d:\\DevWorkspace\\Tactical-Adberrain\\src\\main.py"}
                }
            ]
        }
    ]
    
    proj = syncer.extract_project_name(steps, "/tmp/dummy_conv")
    assert proj == "Tactical-Adberrain"

def test_conversation_sync_lifecycle():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        db_path = os.path.join(temp_dir, "test_openbrain.db")
        chroma_path = os.path.join(temp_dir, "test_chroma")
        brain_dir = os.path.join(temp_dir, "brain")
        os.makedirs(brain_dir, exist_ok=True)

        memory = MemoryEngine(db_path=db_path, chroma_path=chroma_path)
        watchdog = HealthPatrol(db_path=db_path)
        syncer = ConversationHistorySyncer(memory_engine=memory, watchdog=watchdog, brain_dir=brain_dir)

        # Baseline watermark on empty DB should be None
        assert syncer.get_latest_memory_timestamp() is None

        # Create mock conversation 1
        conv1_id = "conv-1111-aaaa"
        conv1_logs = os.path.join(brain_dir, conv1_id, ".system_generated", "logs")
        os.makedirs(conv1_logs, exist_ok=True)
        conv1_transcript = os.path.join(conv1_logs, "transcript.jsonl")

        conv1_steps = [
            {
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "created_at": "2026-09-20T10:00:00Z",
                "content": "<USER_REQUEST>Implement user authentication</USER_REQUEST><user_information>d:\\DevWorkspace\\AuthProject</user_information>"
            },
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-09-20T10:01:00Z",
                "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": "d:\\DevWorkspace\\AuthProject\\auth.py", "toolSummary": "Write auth.py"}}]
            },
            {
                "step_index": 2,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "created_at": "2026-09-20T12:00:00Z",
                "content": "<USER_REQUEST>Add password hashing</USER_REQUEST>"
            },
            {
                "step_index": 3,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-09-20T12:02:00Z",
                "status": "ERROR",
                "content": "Fatal: bcrypt module missing",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest", "toolSummary": "Run pytest"}}]
            }
        ]

        with open(conv1_transcript, "w", encoding="utf-8") as f:
            for s in conv1_steps:
                f.write(json.dumps(s) + "\n")

        # 1. Dry Run Test
        dry_stats = syncer.sync(dry_run=True)
        assert dry_stats["conversations_scanned"] == 1
        assert dry_stats["conversations_updated"] == 1
        assert dry_stats["memories_created"] == 0 # Dry run does not write

        # 2. Live Sync Test
        stats = syncer.sync()
        assert stats["conversations_scanned"] == 1
        assert stats["conversations_updated"] == 1
        assert stats["memories_created"] == 2
        assert stats["mistakes_recorded"] == 1
        assert "AuthProject" in stats["synced_projects"]

        # Check DB records
        memories = memory.retrieve_similar("authentication")
        assert len(memories) > 0
        assert "AuthProject" in memories[0]["content"]

        # Check Mistake records
        mistakes = memory.get_mistakes("bcrypt")
        assert len(mistakes) > 0

        # Check watermark state in SQLite
        watermark = memory.get_history_sync_watermark(conv1_id)
        assert watermark is not None
        assert watermark["last_synced_step"] == 3
        assert watermark["memories_count"] == 2

        # 3. Idempotency Test (Running again without new steps should not duplicate)
        stats2 = syncer.sync()
        assert stats2["conversations_updated"] == 0
        assert stats2["memories_created"] == 0

        # 4. Incremental Step Ingestion Test
        # Append a new step to conv1
        with open(conv1_transcript, "a", encoding="utf-8") as f:
            new_step_u = {
                "step_index": 4,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "created_at": "2026-09-21T08:00:00Z",
                "content": "<USER_REQUEST>Add JWT token support</USER_REQUEST>"
            }
            new_step_m = {
                "step_index": 5,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-09-21T08:05:00Z",
                "status": "DONE",
                "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": "d:\\DevWorkspace\\AuthProject\\jwt.py", "toolSummary": "Write jwt.py"}}]
            }
            f.write(json.dumps(new_step_u) + "\n")
            f.write(json.dumps(new_step_m) + "\n")

        stats3 = syncer.sync()
        assert stats3["conversations_updated"] == 1
        assert stats3["memories_created"] == 1

        updated_wm = memory.get_history_sync_watermark(conv1_id)
        assert updated_wm["last_synced_step"] == 5
        assert updated_wm["memories_count"] == 3

        # 5. Multi-Conversation Test: Older Unseen Conversation is NOT Skipped
        # conv1 has memories up to 2026-09-21. Now add conv2 with timestamp 2026-09-15 (older than conv1).
        conv2_id = "conv-2222-bbbb"
        conv2_logs = os.path.join(brain_dir, conv2_id, ".system_generated", "logs")
        os.makedirs(conv2_logs, exist_ok=True)
        conv2_transcript = os.path.join(conv2_logs, "transcript.jsonl")

        conv2_steps = [
            {
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "created_at": "2026-09-15T10:00:00Z",
                "content": "<USER_REQUEST>Initialize project documentation</USER_REQUEST><user_information>d:\\DevWorkspace\\DocsProject</user_information>"
            },
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-09-15T10:01:00Z",
                "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": "d:\\DevWorkspace\\DocsProject\\README.md", "toolSummary": "Write README.md"}}]
            }
        ]
        with open(conv2_transcript, "w", encoding="utf-8") as f:
            for s in conv2_steps:
                f.write(json.dumps(s) + "\n")

        stats4 = syncer.sync()
        assert stats4["conversations_updated"] == 1
        assert stats4["memories_created"] == 1
        assert "DocsProject" in stats4["synced_projects"]

        wm2 = memory.get_history_sync_watermark(conv2_id)
        assert wm2 is not None
        assert wm2["last_synced_step"] == 1
        assert wm2["memories_count"] == 1


def test_extract_reflection_markers():
    assert extract_reflection_markers("[SEIKOCLAW:LEARN]") == [{"kind": "learn", "skill": ""}]
    assert extract_reflection_markers("[agy:learn]") == [{"kind": "learn", "skill": ""}]
    assert extract_reflection_markers("[SEIKOCLAW:EVOLVE skill=tdd]") == [{"kind": "evolve", "skill": "tdd"}]
    assert extract_reflection_markers("[AGY:EVOLVE skill=code-review]") == [{"kind": "evolve", "skill": "code-review"}]
    assert extract_reflection_markers("[SEIKOCLAW:REFLECT]") == [{"kind": "reflect", "skill": ""}]
    assert extract_reflection_markers("<!-- agy:reflect skill=swarm -->") == [{"kind": "reflect", "skill": "swarm"}]
    assert extract_reflection_markers("/learn how to do X") == [{"kind": "learn", "skill": ""}]
    assert extract_reflection_markers("  /retro on last sprint") == [{"kind": "learn", "skill": ""}]
    assert extract_reflection_markers("normal user request") == []


def test_sync_transcript_agy_plan_execute():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        db_path = os.path.join(temp_dir, "test_openbrain.db")
        chroma_path = os.path.join(temp_dir, "test_chroma")
        brain_dir = os.path.join(temp_dir, "brain")
        conv_id = "11111111-2222-3333-4444-555555555555"
        logs_dir = os.path.join(brain_dir, conv_id, ".system_generated", "logs")
        os.makedirs(logs_dir, exist_ok=True)
        transcript_path = os.path.join(logs_dir, "transcript.jsonl")

        steps = [
            {
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "created_at": "2026-10-01T10:00:00Z",
                "content": "<USER_REQUEST>Refactor auth module</USER_REQUEST><user_information>d:\\DevWorkspace\\PlanProj</user_information>",
            },
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-10-01T10:01:00Z",
                "content": "[Plan Review] Ready to execute.",
                "tool_calls": [
                    {"name": "read_file", "args": {"toolSummary": "Read auth.py"}},
                    {"name": "exit_plan_mode", "args": {"toolSummary": "Exit plan mode"}},
                    {"name": "edit_file", "args": {"toolSummary": "Edit auth.py"}},
                    {"name": "run_command", "args": {"toolSummary": "Run pytest"}},
                ],
            },
        ]
        with open(transcript_path, "w", encoding="utf-8") as f:
            for s in steps:
                f.write(json.dumps(s) + "\n")

        memory = MemoryEngine(db_path=db_path, chroma_path=chroma_path)
        watchdog = HealthPatrol(db_path=db_path)
        syncer = ConversationHistorySyncer(memory_engine=memory, watchdog=watchdog, brain_dir=brain_dir)

        res = syncer.sync_transcript(transcript_path)
        assert res["runtime"] == "agy"
        assert res["role"] == "orchestrator"
        assert res["project_name"] == "PlanProj"
        assert res["memories_created"] == 1
        assert res["should_reflect"] is True


def test_sync_transcript_agy_swarm_and_linked_worker():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        db_path = os.path.join(temp_dir, "test_openbrain.db")
        chroma_path = os.path.join(temp_dir, "test_chroma")
        brain_dir = os.path.join(temp_dir, "brain")

        coord_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        worker_id = "ffffffff-1111-2222-3333-444444444444"

        coord_logs = os.path.join(brain_dir, coord_id, ".system_generated", "logs")
        coord_swarm = os.path.join(brain_dir, coord_id, ".system_generated", "swarm")
        worker_logs = os.path.join(brain_dir, worker_id, ".system_generated", "logs")
        os.makedirs(coord_logs, exist_ok=True)
        os.makedirs(coord_swarm, exist_ok=True)
        os.makedirs(worker_logs, exist_ok=True)

        with open(os.path.join(coord_swarm, "plan.json"), "w", encoding="utf-8") as f:
            json.dump({"title": "Swarm Plan"}, f)

        coord_transcript = os.path.join(coord_logs, "transcript.jsonl")
        with open(coord_transcript, "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "created_at": "2026-10-02T10:00:00Z",
                "content": "<USER_REQUEST>Run swarm</USER_REQUEST><user_information>d:\\DevWorkspace\\SwarmProj</user_information>",
            }) + "\n")
            f.write(json.dumps({
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-10-02T10:01:00Z",
                "content": f"Spawned worker {worker_id}",
                "tool_calls": [{"name": "swarm", "args": {"action": "add", "name": "worker"}}],
            }) + "\n")

        worker_transcript = os.path.join(worker_logs, "transcript.jsonl")
        with open(worker_transcript, "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "step_index": 0,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "created_at": "2026-10-02T10:02:00Z",
                "content": "<USER_REQUEST>Execute worker slice</USER_REQUEST>",
            }) + "\n")
            f.write(json.dumps({
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-10-02T10:03:00Z",
                "content": "Completed worker slice.",
                "tool_calls": [{"name": "write_to_file", "args": {"toolSummary": "Write output"}}],
            }) + "\n")

        memory = MemoryEngine(db_path=db_path, chroma_path=chroma_path)
        watchdog = HealthPatrol(db_path=db_path)
        syncer = ConversationHistorySyncer(memory_engine=memory, watchdog=watchdog, brain_dir=brain_dir)

        res = syncer.sync_transcript(coord_transcript)
        assert res["runtime"] == "agy"
        assert res["role"] == "swarm-coordinator"
        assert res["swarm_id"] == coord_id
        assert res["linked_synced"] == 1
        assert res["memories_created"] == 2
        assert res["should_reflect"] is True


def test_claude_code_transcript_adapter_and_sync():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        db_path = os.path.join(temp_dir, "test_openbrain.db")
        chroma_path = os.path.join(temp_dir, "test_chroma")
        claude_dir = os.path.join(temp_dir, ".claude", "projects", "my-app")
        os.makedirs(claude_dir, exist_ok=True)
        transcript_path = os.path.join(claude_dir, "session-1.jsonl")

        entries = [
            {
                "type": "user",
                "sessionId": "sess-123",
                "cwd": "d:\\DevWorkspace\\MyClaudeApp",
                "timestamp": "2026-10-03T09:00:00Z",
                "message": {"content": "Fix failing test [SEIKOCLAW:EVOLVE skill=tdd]"},
            },
            {
                "type": "assistant",
                "sessionId": "sess-123",
                "timestamp": "2026-10-03T09:01:00Z",
                "message": {
                    "content": [
                        {"type": "text", "text": "Running pytest now."},
                        {"type": "tool_use", "name": "Bash", "input": {"command": "pytest"}},
                    ]
                },
            },
        ]
        with open(transcript_path, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")

        turns = ClaudeCodeTranscriptAdapter.parse_turns(transcript_path)
        assert len(turns) == 1
        assert turns[0]["reflection_markers"] == [{"kind": "evolve", "skill": "tdd"}]
        assert len(turns[0]["tool_actions"]) == 1

        memory = MemoryEngine(db_path=db_path, chroma_path=chroma_path)
        watchdog = HealthPatrol(db_path=db_path)
        syncer = ConversationHistorySyncer(memory_engine=memory, watchdog=watchdog, brain_dir=temp_dir)

        res = syncer.sync_transcript(transcript_path, cwd="d:\\DevWorkspace\\MyClaudeApp")
        assert res["runtime"] == "claude"
        assert res["project_name"] == "MyClaudeApp"
        assert res["memories_created"] == 1
        assert res["should_reflect"] is True
        assert res["reflection_skill"] == "tdd"


def test_decision_trail_adapter_both_schemas():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        db_path = os.path.join(temp_dir, "test_openbrain.db")
        chroma_path = os.path.join(temp_dir, "test_chroma")
        memory = MemoryEngine(db_path=db_path, chroma_path=chroma_path)

        # 1. show-me-your-work schema
        smyw_tsv = os.path.join(temp_dir, "smyw.tsv")
        with open(smyw_tsv, "w", encoding="utf-8") as f:
            f.write("ts\tphase\tdecision\twhy\tevidence\tresult\n")
            f.write("2026-10-04T10:00:00Z\timpl\tUse SQLite\tFast local storage\tbench.py\tpassed\n")

        res1 = DecisionTrailAdapter.ingest(smyw_tsv, memory, runtime="claude", project_name="ProjA")
        assert res1["rows_ingested"] == 1
        assert res1["runtime"] == "claude"
        assert res1["should_reflect"] is False

        # 2. Legacy MemoryEngine schema
        legacy_tsv = os.path.join(temp_dir, "legacy.tsv")
        with open(legacy_tsv, "w", encoding="utf-8") as f:
            f.write("timestamp\ttask_id\tdecision\talternatives\trationale\ttradeoffs\n")
            for i in range(4):
                f.write(f"2026-10-04T11:0{i}:00Z\ttask-{i}\tDecision {i}\tAlt\tBecause\tNone\n")

        res2 = DecisionTrailAdapter.ingest(legacy_tsv, memory, runtime="agy", project_name="ProjB")
        assert res2["rows_ingested"] == 4
        assert res2["should_reflect"] is True


