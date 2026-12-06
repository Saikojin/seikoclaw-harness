import os
import sys
import json
import glob
import re
import csv
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from .memory_engine import MemoryEngine
from .watchdog import HealthPatrol
from .llm_provider import get_llm_provider, LLMProvider

def parse_iso_datetime(dt_str: str) -> Optional[datetime]:
    """Parses various ISO-8601 or SQLite datetime string formats to a UTC-aware datetime object."""
    if not dt_str:
        return None
    dt_str = dt_str.strip()
    try:
        # SQLite CURRENT_TIMESTAMP format: "YYYY-MM-DD HH:MM:SS"
        if " " in dt_str and "T" not in dt_str:
            dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
            return dt.replace(tzinfo=timezone.utc)
        
        # Standard ISO 8601 with Z or offset
        if dt_str.endswith("Z"):
            dt_str = dt_str[:-1] + "+00:00"
        return datetime.fromisoformat(dt_str).astimezone(timezone.utc)
    except Exception:
        return None

def clean_user_content(content: str) -> str:
    """Strips system prompts, metadata, and user settings changes from user input content."""
    if not content:
        return ""
    # Extract inside <USER_REQUEST> if present
    req_match = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", content, re.DOTALL)
    if req_match:
        return req_match.group(1).strip()
    
    # Remove <ADDITIONAL_METADATA>...</ADDITIONAL_METADATA>
    content = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", content, flags=re.DOTALL)
    # Remove <USER_SETTINGS_CHANGE>...</USER_SETTINGS_CHANGE>
    content = re.sub(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", "", content, flags=re.DOTALL)
    # Remove <user_information>...</user_information>
    content = re.sub(r"<user_information>.*?</user_information>", "", content, flags=re.DOTALL)
    return content.strip()


_REFLECTION_MARKER_RE = re.compile(
    r"\[(?:SEIKOCLAW|AGY):(LEARN|EVOLVE|REFLECT|CHECK)(?:\s+skill=[\"']?([^\]\"'\s]+)[\"']?)?\]"
    r"|<!--\s*agy:reflect(?:\s+skill=[\"']?([^\s\"'\->]+)[\"']?)?\s*-->",
    re.IGNORECASE,
)
_LEADING_SLASH_LEARN_RE = re.compile(r"^\s*/(learn|retro)\b", re.IGNORECASE)
_USER_CORRECTION_PATTERNS = (
    re.compile(
        r"\b(don't|do not|never|stop)\s+(ever\s+)?(do|run|edit|touch|use|skip|commit|push|delete)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\balways\s+(check|verify|run|use|test|ask)\b", re.IGNORECASE),
    re.compile(r"\bthat('s| is)\s+wrong\b", re.IGNORECASE),
)


def detect_user_corrections(turns: List[Dict[str, Any]]) -> bool:
    """Detect explicit [SEIKOCLAW:CHECK]/[AGY:CHECK] markers or strong user-correction phrasing."""
    for turn in turns:
        markers = turn.get("reflection_markers") or []
        if any(m.get("kind") == "check" for m in markers):
            return True
        user_req = turn.get("user_request") or ""
        if isinstance(user_req, str) and user_req:
            if any(pat.search(user_req) for pat in _USER_CORRECTION_PATTERNS):
                return True
    return False


def extract_reflection_markers(text: str) -> List[Dict[str, str]]:
    """
    Extracts reflection/learn/evolve markers from user requests or model responses.
    Returns a list of dicts: {"kind": "learn"|"evolve"|"reflect", "skill": "<name>"}.
    """
    if not text or not isinstance(text, str):
        return []

    markers: List[Dict[str, str]] = []
    seen = set()

    for m in _REFLECTION_MARKER_RE.finditer(text):
        if m.group(1):
            kind = m.group(1).lower()
            skill = (m.group(2) or "").strip()
        else:
            kind = "reflect"
            skill = (m.group(3) or "").strip()
        key = (kind, skill)
        if key not in seen:
            seen.add(key)
            markers.append({"kind": kind, "skill": skill})

    if _LEADING_SLASH_LEARN_RE.match(text):
        key = ("learn", "")
        if key not in seen:
            seen.add(key)
            markers.append({"kind": "learn", "skill": ""})

    return markers


class ClaudeCodeTranscriptAdapter:
    """Adapter for parsing Claude Code JSONL transcripts into normalized turn dicts."""

    @staticmethod
    def _extract_content_and_tools(
        content: Any,
    ) -> tuple[List[str], List[str], List[str]]:
        texts: List[str] = []
        tool_actions: List[str] = []
        errors: List[str] = []

        if isinstance(content, str):
            if content.strip():
                texts.append(content.strip())
        elif isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type", "")
                if btype == "text":
                    t = block.get("text", "")
                    if t and isinstance(t, str) and t.strip():
                        texts.append(t.strip())
                elif btype == "tool_use":
                    t_name = block.get("name", "tool")
                    inp = block.get("input") or {}
                    summary = ""
                    if isinstance(inp, dict):
                        summary = (
                            inp.get("description")
                            or inp.get("command")
                            or inp.get("file_path")
                            or inp.get("path")
                            or ""
                        )
                    tool_actions.append(f"{t_name}: {str(summary)[:120]}" if summary else t_name)
                elif btype == "tool_result" and block.get("is_error"):
                    err_c = block.get("content", "")
                    errors.append(str(err_c)[:300])
                elif btype == "error":
                    errors.append(str(block.get("error") or block.get("message") or block)[:300])

        return texts, tool_actions, errors

    @classmethod
    def parse_turns(
        cls,
        transcript_path: str,
        since_time: Optional[datetime] = None,
        since_step: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Parses Claude Code JSONL (`type` in ("user", "assistant")) into normalized turns.
        """
        if not os.path.exists(transcript_path):
            return []

        entries: List[Dict[str, Any]] = []
        try:
            with open(transcript_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            print(f"[HistorySync] Failed to read Claude transcript {transcript_path}: {e}")
            return []

        if not entries:
            return []

        turns: List[Dict[str, Any]] = []
        current_turn: Optional[Dict[str, Any]] = None

        for idx, entry in enumerate(entries, start=1):
            etype = entry.get("type", "")
            if etype not in ("user", "assistant"):
                continue

            ts_raw = entry.get("timestamp", "") or ""
            ts = parse_iso_datetime(ts_raw)
            msg = entry.get("message") or {}
            content = msg.get("content") if isinstance(msg, dict) else entry.get("content")
            texts, tool_actions, block_errors = cls._extract_content_and_tools(content)

            if entry.get("isError"):
                err_txt = " ".join(texts) or str(entry.get("error", "Claude Code error"))
                block_errors.append(err_txt[:300])

            if etype == "user":
                if current_turn:
                    turns.append(current_turn)
                req_text = clean_user_content("\n".join(texts))
                current_turn = {
                    "start_step": idx,
                    "end_step": idx,
                    "created_at_raw": ts_raw,
                    "created_at": ts,
                    "user_request": req_text,
                    "tool_actions": list(tool_actions),
                    "model_responses": [],
                    "errors": list(block_errors),
                    "steps_count": 1,
                    "reflection_markers": extract_reflection_markers(req_text),
                    "phases": [],
                }
            else:  # assistant
                if current_turn is None:
                    current_turn = {
                        "start_step": idx,
                        "end_step": idx,
                        "created_at_raw": ts_raw,
                        "created_at": ts,
                        "user_request": "System / Initial Turn",
                        "tool_actions": [],
                        "model_responses": [],
                        "errors": [],
                        "steps_count": 0,
                        "reflection_markers": [],
                        "phases": [],
                    }
                current_turn["end_step"] = idx
                current_turn["steps_count"] += 1
                if ts:
                    current_turn["created_at"] = ts
                    current_turn["created_at_raw"] = ts_raw
                current_turn["tool_actions"].extend(tool_actions)
                current_turn["errors"].extend(block_errors)
                if texts:
                    joined = "\n".join(texts)
                    current_turn["model_responses"].append(joined[:400])
                    for m in extract_reflection_markers(joined):
                        if m not in current_turn["reflection_markers"]:
                            current_turn["reflection_markers"].append(m)

        if current_turn:
            turns.append(current_turn)

        filtered: List[Dict[str, Any]] = []
        for turn in turns:
            turn_time = turn.get("created_at")
            turn_step = turn.get("end_step", 0)
            is_newer_time = True
            if since_time and turn_time:
                is_newer_time = turn_time > since_time
            is_newer_step = turn_step > since_step
            if is_newer_time and is_newer_step:
                if turn.get("user_request") or turn.get("tool_actions"):
                    filtered.append(turn)

        return filtered


class DecisionTrailAdapter:
    """Adapter for parsing and ingesting decision trail TSV files (show-me-your-work & legacy)."""

    @staticmethod
    def parse_tsv(tsv_path: str) -> List[Dict[str, Any]]:
        if not os.path.exists(tsv_path):
            return []

        rows: List[Dict[str, Any]] = []
        try:
            with open(tsv_path, "r", encoding="utf-8", errors="ignore", newline="") as f:
                reader = csv.DictReader(f, delimiter="\t")
                if not reader.fieldnames:
                    return []
                fields = {c.strip() for c in reader.fieldnames if c}
                is_show_me = "ts" in fields or "why" in fields or "phase" in fields
                for raw in reader:
                    if not raw:
                        continue
                    if is_show_me:
                        decision = (raw.get("decision") or "").strip()
                        if not decision:
                            continue
                        rows.append({
                            "schema": "show-me-your-work",
                            "timestamp": (raw.get("ts") or "").strip(),
                            "task_id": (raw.get("phase") or "show-me-your-work").strip(),
                            "decision": decision,
                            "rationale": (raw.get("why") or "").strip(),
                            "alternatives": (raw.get("evidence") or "").strip(),
                            "tradeoffs": (raw.get("result") or "").strip(),
                        })
                    else:
                        decision = (raw.get("decision") or "").strip()
                        if not decision:
                            continue
                        rows.append({
                            "schema": "legacy",
                            "timestamp": (raw.get("timestamp") or "").strip(),
                            "task_id": (raw.get("task_id") or "").strip(),
                            "decision": decision,
                            "rationale": (raw.get("rationale") or "").strip(),
                            "alternatives": (raw.get("alternatives") or "").strip(),
                            "tradeoffs": (raw.get("tradeoffs") or "").strip(),
                        })
        except Exception as e:
            print(f"[HistorySync] Failed to parse TSV {tsv_path}: {e}")
            return []

        return rows

    @classmethod
    def ingest(
        cls,
        tsv_path: str,
        memory_engine: MemoryEngine,
        runtime: str = "cli",
        project_name: Optional[str] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        rows = cls.parse_tsv(tsv_path)
        tags_parts = ["decision", "decision-trail", f"runtime:{runtime}"]
        if project_name:
            tags_parts.append(project_name)
        tags = ",".join(tags_parts)

        rows_ingested = 0
        if not dry_run:
            for r in rows:
                memory_engine.record_decision_trail(
                    decision_summary=r["decision"],
                    rationale=r["rationale"] or "Recorded via decision trail TSV",
                    alternatives=r["alternatives"],
                    tradeoffs=r["tradeoffs"],
                    task_id=r["task_id"] or None,
                    tags=tags,
                )
                rows_ingested += 1
        else:
            rows_ingested = len(rows)

        should_reflect = len(rows) >= 4
        reflection_reason = (
            f"Decision trail contains {len(rows)} decisions" if should_reflect else ""
        )
        summary_lines = [f"- {r['decision']}" for r in rows[:5]]
        trajectory_summary = "\n".join(summary_lines) if summary_lines else "No decisions recorded."

        return {
            "rows_ingested": rows_ingested,
            "runtime": runtime,
            "project_name": project_name,
            "should_reflect": should_reflect,
            "reflection_reason": reflection_reason,
            "reflection_skill": "",
            "trajectory_summary": trajectory_summary,
        }

class ConversationHistorySyncer:
    """
    Scans conversation history transcripts across projects, identifies conversation events
    newer than the latest memory timestamp, and ingests them as structured OpenBrain memories.
    """
    def __init__(
        self,
        memory_engine: Optional[MemoryEngine] = None,
        watchdog: Optional[HealthPatrol] = None,
        llm_provider: Optional[LLMProvider] = None,
        brain_dir: Optional[str] = None
    ):
        self.memory = memory_engine or MemoryEngine()
        self.watchdog = watchdog or HealthPatrol()
        self.llm = llm_provider or get_llm_provider()
        
        # Resolve brain directory
        env_brain = os.getenv("SEIKOCLAW_BRAIN_DIR")
        default_brain = os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "brain")
        self.brain_dir = brain_dir or env_brain or default_brain

    def get_latest_memory_timestamp(self) -> Optional[datetime]:
        """Returns the newest memory or sync watermark timestamp as UTC datetime."""
        ts_str = self.memory.get_latest_memory_timestamp()
        if ts_str:
            return parse_iso_datetime(ts_str)
        return None

    def find_all_transcripts(self) -> List[Dict[str, str]]:
        """
        Discovers all conversation transcript files across brain folders.
        Returns list of dicts with conversation_id, transcript_path, and dir_mtime.
        """
        if not os.path.exists(self.brain_dir):
            return []

        results = []
        for entry in os.scandir(self.brain_dir):
            if not entry.is_dir():
                continue
            conv_id = entry.name
            logs_dir = os.path.join(entry.path, ".system_generated", "logs")
            transcript_path = os.path.join(logs_dir, "transcript.jsonl")
            if not os.path.exists(transcript_path):
                # Fallback to transcript_full.jsonl
                transcript_path = os.path.join(logs_dir, "transcript_full.jsonl")
            
            if os.path.exists(transcript_path):
                mtime = os.path.getmtime(transcript_path)
                results.append({
                    "conversation_id": conv_id,
                    "conv_dir": entry.path,
                    "transcript_path": transcript_path,
                    "mtime": mtime
                })
        
        # Sort by mtime descending (most recently active conversations first)
        results.sort(key=lambda x: x["mtime"], reverse=True)
        return results

    def extract_project_name(self, steps: List[Dict[str, Any]], conv_dir: str) -> str:
        """Determines the project name from transcript steps or conversation directory."""
        from collections import Counter
        project_counter = Counter()

        # 1. Primary check: <user_information> active workspace mapping
        for step in steps:
            content = step.get("content", "")
            if isinstance(content, str) and "<user_information>" in content:
                # e.g. d:\DevWorkspace\SeikoClaw-Harness -> Saikojin/seikoclaw-harness
                m = re.search(r"d:[/\\](?:DevWorkspace|Projects|Workspace|dev)[/\\]([A-Za-z0-9_\-]+)\s*->", content, re.IGNORECASE)
                if m:
                    return m.group(1)

        # 2. Score candidate mentions across steps and tool calls
        for step in steps:
            content = step.get("content", "")
            if isinstance(content, str):
                for m in re.finditer(r"(?:[A-Za-z]:[/\\](?:DevWorkspace|Projects|Workspace|dev)[/\\]|/home/[^/]+/[^/]+[/\\])([A-Za-z0-9_\-]+)", content, re.IGNORECASE):
                    project_counter[m.group(1)] += 1

            for call in step.get("tool_calls", []):
                args = call.get("args", {})
                for k, v in args.items():
                    if isinstance(v, str):
                        for m_tool in re.finditer(r"(?:[A-Za-z]:[/\\](?:DevWorkspace|Projects|Workspace|dev)[/\\]|/home/[^/]+/[^/]+[/\\])([A-Za-z0-9_\-]+)", v, re.IGNORECASE):
                            # Give extra weight to tool target paths and working directories
                            weight = 3 if k in ("Cwd", "TargetFile", "AbsolutePath", "DirectoryPath") else 1
                            project_counter[m_tool.group(1)] += weight

        if project_counter:
            return project_counter.most_common(1)[0][0]

        # 3. Check for local markdown artifacts in conv_dir
        for root, dirs, files in os.walk(conv_dir):
            for f in files:
                if f.endswith(".md"):
                    try:
                        with open(os.path.join(root, f), "r", encoding="utf-8", errors="ignore") as fp:
                            c = fp.read()
                            m = re.search(r"d:[/\\](?:DevWorkspace|Projects|Workspace|dev)[/\\]([A-Za-z0-9_\-]+)", c, re.IGNORECASE)
                            if m:
                                return m.group(1)
                    except Exception:
                        pass

        # Fallback to current working directory name or default
        return os.path.basename(os.getcwd()) or "default-project"

    def parse_turns(
        self,
        transcript_path: str,
        since_time: Optional[datetime] = None,
        since_step: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Parses a transcript file into segmented conversation turns,
        filtering for turns newer than since_time or since_step.
        """
        if not os.path.exists(transcript_path):
            return []

        all_steps = []
        try:
            with open(transcript_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        step_data = json.loads(line)
                        all_steps.append(step_data)
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            print(f"[HistorySync] Failed to read {transcript_path}: {e}")
            return []

        if not all_steps:
            return []

        # Group into turns by USER_INPUT
        turns = []
        current_turn = None

        for step in all_steps:
            step_idx = step.get("step_index", 0)
            step_type = step.get("type", "")
            step_source = step.get("source", "")
            step_time_raw = step.get("created_at", "")
            step_time = parse_iso_datetime(step_time_raw)

            if step_type == "USER_INPUT" or step_source == "USER_EXPLICIT":
                if current_turn:
                    turns.append(current_turn)
                
                clean_req = clean_user_content(step.get("content", ""))
                current_turn = {
                    "start_step": step_idx,
                    "end_step": step_idx,
                    "created_at_raw": step_time_raw,
                    "created_at": step_time,
                    "user_request": clean_req,
                    "tool_actions": [],
                    "model_responses": [],
                    "errors": [],
                    "steps_count": 1,
                    "reflection_markers": extract_reflection_markers(clean_req),
                    "phases": [],
                }
            else:
                if current_turn is None:
                    # Turn started before logged user input
                    current_turn = {
                        "start_step": step_idx,
                        "end_step": step_idx,
                        "created_at_raw": step_time_raw,
                        "created_at": step_time,
                        "user_request": "System / Initial Turn",
                        "tool_actions": [],
                        "model_responses": [],
                        "errors": [],
                        "steps_count": 0,
                        "reflection_markers": [],
                        "phases": [],
                    }
                
                current_turn["end_step"] = step_idx
                current_turn["steps_count"] += 1
                if step_time:
                    current_turn["created_at"] = step_time
                    current_turn["created_at_raw"] = step_time_raw

                # Record tool actions
                for call in step.get("tool_calls", []):
                    t_name = call.get("name", "tool")
                    args = call.get("args", {})
                    summary = args.get("toolSummary") or args.get("toolAction") or t_name
                    current_turn["tool_actions"].append(f"{t_name}: {summary}")
                    if t_name == "exit_plan_mode" and "exit_plan_mode" not in current_turn["phases"]:
                        current_turn["phases"].append("exit_plan_mode")

                # Record errors
                if step.get("status") == "ERROR":
                    err_msg = str(step.get("content", ""))[:300]
                    current_turn["errors"].append(err_msg)

                # Record model response snippet
                content = step.get("content")
                if content and isinstance(content, str) and step_type in ("PLANNER_RESPONSE", "MODEL_RESPONSE"):
                    current_turn["model_responses"].append(content[:400])
                    for m in extract_reflection_markers(content):
                        if m not in current_turn["reflection_markers"]:
                            current_turn["reflection_markers"].append(m)
                    if "[plan review]" in content.lower() and "exit_plan_mode" not in current_turn["phases"]:
                        current_turn["phases"].append("exit_plan_mode")

        if current_turn:
            turns.append(current_turn)

        # Filter turns based on timestamp and step watermark
        filtered_turns = []
        for turn in turns:
            turn_time = turn.get("created_at")
            turn_step = turn.get("end_step", 0)

            is_newer_time = True
            if since_time and turn_time:
                is_newer_time = turn_time > since_time
            
            is_newer_step = turn_step > since_step

            # Ingest if newer than the timestamp watermark or step watermark
            if is_newer_time and is_newer_step:
                if turn.get("user_request") or turn.get("tool_actions"):
                    filtered_turns.append(turn)

        return filtered_turns

    def synthesize_turn_memory(
        self,
        project_name: str,
        conv_id: str,
        turn: Dict[str, Any],
        use_llm: bool = False
    ) -> str:
        """Formats a conversation turn into a structured memory markdown document."""
        user_req = turn.get("user_request", "").strip() or "General inquiry/task execution"
        time_str = turn.get("created_at_raw") or datetime.now(timezone.utc).isoformat()
        
        # Deduplicate actions
        actions = turn.get("tool_actions", [])
        unique_actions = []
        for a in actions:
            if a not in unique_actions:
                unique_actions.append(a)
        actions_str = "\n".join([f"  - {a}" for a in unique_actions[:8]]) if unique_actions else "  - Direct analysis & response"

        errors = turn.get("errors", [])
        error_str = f"\n• Errors/Blockers Encountered:\n" + "\n".join([f"  - {e}" for e in errors[:3]]) if errors else ""

        if use_llm and hasattr(self.llm, "generate") and getattr(self.llm, "is_neural", False) and not getattr(self.llm, "is_heuristic", False):
            prompt = (
                f"Synthesize this developer session turn into a concise 3-line memory record.\n"
                f"Project: {project_name}\n"
                f"User Request: {user_req}\n"
                f"Actions: {', '.join(unique_actions[:5])}\n"
                f"Summary:"
            )
            try:
                llm_summary = self.llm.generate(prompt, max_tokens=150)
                if llm_summary and "[Mock Response]" not in llm_summary:
                    return (
                        f"[CONVERSATION SYNC] Project: {project_name} | Conv: {conv_id[:8]} | Time: {time_str}\n"
                        f"{llm_summary.strip()}\n"
                        f"• Context: User asked: '{user_req[:120]}'"
                    )
            except Exception:
                pass

        # Deterministic structured summary
        memory_text = (
            f"[CONVERSATION SYNC] Project: {project_name} | Conv: {conv_id[:8]} | Time: {time_str}\n"
            f"• Request / Intent: {user_req[:250]}\n"
            f"• Executed Actions:\n{actions_str}{error_str}"
        )
        return memory_text

    def sync(
        self,
        project_filter: Optional[str] = None,
        since_time: Optional[str] = None,
        limit: Optional[int] = None,
        dry_run: bool = False,
        force: bool = False,
        use_llm: bool = False
    ) -> Dict[str, Any]:
        """
        Executes cross-project conversation history memory synchronization.
        """
        user_since_time = None
        if since_time:
            user_since_time = parse_iso_datetime(since_time)

        print(f"[HistorySync] Initializing Conversation History Sync...")
        print(f"[HistorySync] Brain Directory: {self.brain_dir}")
        print(f"[HistorySync] User Filter Since: {user_since_time.isoformat() if user_since_time else 'None (Per-Conversation Watermarks)'}")
        if project_filter:
            print(f"[HistorySync] Project Filter: {project_filter}")

        transcripts = self.find_all_transcripts()
        print(f"[HistorySync] Found {len(transcripts)} conversation transcripts.")

        if limit and limit > 0:
            transcripts = transcripts[:limit]
            print(f"[HistorySync] Limiting scan to {limit} conversations.")

        stats = {
            "conversations_scanned": 0,
            "conversations_updated": 0,
            "memories_created": 0,
            "mistakes_recorded": 0,
            "latest_timestamp": user_since_time.isoformat() if user_since_time else None,
            "synced_projects": set(),
            "dry_run": dry_run
        }

        newest_seen_time = user_since_time

        for item in transcripts:
            conv_id = item["conversation_id"]
            conv_dir = item["conv_dir"]
            transcript_path = item["transcript_path"]
            stats["conversations_scanned"] += 1

            watermark = self.memory.get_history_sync_watermark(conv_id) if not force else None
            since_step = watermark["last_synced_step"] if watermark else 0
            
            # Baseline watermark per conversation from history_sync_state; do not skip unseen convs based on global timestamp
            if user_since_time:
                conv_since_time = user_since_time
            elif watermark and watermark.get("last_synced_time"):
                conv_since_time = parse_iso_datetime(watermark["last_synced_time"])
            else:
                conv_since_time = None
            
            # Read first few steps to determine project
            initial_steps = []
            try:
                with open(transcript_path, "r", encoding="utf-8", errors="ignore") as f:
                    for _ in range(15):
                        line = f.readline()
                        if not line:
                            break
                        try:
                            initial_steps.append(json.loads(line))
                        except Exception:
                            pass
            except Exception:
                continue

            project_name = self.extract_project_name(initial_steps, conv_dir)

            # Apply project filter
            if project_filter and project_filter.lower() not in project_name.lower():
                continue

            # Parse turns newer than watermark
            turns = self.parse_turns(
                transcript_path,
                since_time=conv_since_time if not force else None,
                since_step=since_step
            )

            if not turns:
                continue

            stats["conversations_updated"] += 1
            stats["synced_projects"].add(project_name)
            last_turn_step = turns[-1]["end_step"]
            last_turn_time_raw = turns[-1]["created_at_raw"]
            last_turn_time = turns[-1]["created_at"]

            if last_turn_time:
                if newest_seen_time is None or last_turn_time > newest_seen_time:
                    newest_seen_time = last_turn_time

            print(f"  -> [{project_name}] Conv {conv_id[:8]}: Ingesting {len(turns)} new turn(s)...")

            conv_memories_created = 0
            for turn in turns:
                memory_text = self.synthesize_turn_memory(project_name, conv_id, turn, use_llm=use_llm)
                tier = "Midterm" if len(turn.get("tool_actions", [])) > 1 else "Shortterm"
                tags = f"conversation,history-sync,{project_name},conv:{conv_id},runtime:agy,role:agent"

                if dry_run:
                    print(f"\n[DRY RUN MEMORY ({tier}) - {project_name}]")
                    print(memory_text)
                else:
                    self.memory.save_memory(
                        text=memory_text,
                        tier=tier,
                        source="conversation-history",
                        tags=tags,
                        created_at=turn.get("created_at_raw")
                    )
                    stats["memories_created"] += 1
                    conv_memories_created += 1

                # If blockers or severe errors present, save mistake record
                if turn.get("errors") and not dry_run:
                    err_joined = "\n".join(turn["errors"])
                    self.memory.save_mistake(
                        task_id=f"{project_name}-conv-{conv_id[:8]}",
                        error_trace=err_joined,
                        context=f"Conversation turn in {project_name}: {turn.get('user_request', '')[:100]}",
                        hypothesis="Investigate failed tool call or step error from conversation history."
                    )
                    stats["mistakes_recorded"] += 1

            if not dry_run:
                self.memory.update_history_sync_state(
                    conversation_id=conv_id,
                    project_name=project_name,
                    last_step=last_turn_step,
                    last_time=last_turn_time_raw or datetime.now(timezone.utc).isoformat(),
                    new_memories_count=conv_memories_created
                )

        if newest_seen_time:
            stats["latest_timestamp"] = newest_seen_time.isoformat()

        stats["synced_projects"] = list(stats["synced_projects"])

        if not dry_run:
            self.watchdog.record_action(
                action_type="history_sync",
                target=f"{len(stats['synced_projects'])} projects",
                result_snippet=f"Ingested {stats['memories_created']} memories across {stats['conversations_updated']} conversations.",
                success=True
            )

        print("\n=== [OpenBrain] Conversation History Sync Complete ===")
        print(f"Scanned Conversations: {stats['conversations_scanned']}")
        print(f"Updated Conversations: {stats['conversations_updated']}")
        print(f"Memories Ingested: {stats['memories_created']}")
        print(f"Mistakes Recorded: {stats['mistakes_recorded']}")
        print(f"Projects Synced: {', '.join(stats['synced_projects']) if stats['synced_projects'] else 'None'}")
        print(f"New Watermark Timestamp: {stats['latest_timestamp']}")
        if dry_run:
            print("[NOTE: Ran in dry-run mode. No database records were modified.]")

        return stats

    @staticmethod
    def _detect_runtime(transcript_path: str, runtime: str = "auto") -> str:
        if runtime in ("agy", "claude"):
            return runtime
        norm_path = transcript_path.replace("\\", "/").lower()
        if "/.claude/projects/" in norm_path:
            return "claude"
        try:
            with open(transcript_path, "r", encoding="utf-8", errors="ignore") as f:
                for _ in range(10):
                    line = f.readline()
                    if not line:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        if "sessionId" in obj or obj.get("type") in ("user", "assistant"):
                            return "claude"
                    except json.JSONDecodeError:
                        continue
        except Exception:
            pass
        return "agy"

    def _detect_agy_role_and_linked(
        self,
        transcript_path: str,
        conv_dir: str,
        conversation_id: str,
        role_override: Optional[str] = None,
        swarm_id: Optional[str] = None,
    ) -> tuple[str, Optional[str], List[str], List[Dict[str, Any]]]:
        steps: List[Dict[str, Any]] = []
        try:
            with open(transcript_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        steps.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        except Exception:
            pass

        role: Optional[str] = None
        detected_swarm_id = swarm_id

        swarm_plan_path = os.path.join(conv_dir, ".system_generated", "swarm", "plan.json")
        if os.path.exists(swarm_plan_path):
            role = "swarm-coordinator"
            detected_swarm_id = detected_swarm_id or conversation_id

        uuid_re = re.compile(
            r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
            re.IGNORECASE,
        )
        linked_ids: List[str] = []

        for step in steps:
            for call in step.get("tool_calls", []):
                t_name = call.get("name", "")
                if t_name == "swarm":
                    role = "swarm-coordinator"
                    detected_swarm_id = detected_swarm_id or conversation_id
                elif t_name == "exit_plan_mode" and role != "swarm-coordinator":
                    role = "orchestrator"

                if t_name in ("invoke_subagent", "swarm"):
                    call_str = json.dumps(call)
                    for uid in uuid_re.findall(call_str):
                        if uid != conversation_id and uid not in linked_ids:
                            if os.path.isdir(os.path.join(self.brain_dir, uid)):
                                linked_ids.append(uid)

            content = step.get("content", "")
            if isinstance(content, str):
                if "[plan review]" in content.lower() and role not in ("swarm-coordinator", "orchestrator"):
                    role = "orchestrator"
                for uid in uuid_re.findall(content):
                    if uid != conversation_id and uid not in linked_ids:
                        if os.path.isdir(os.path.join(self.brain_dir, uid)):
                            linked_ids.append(uid)

        if role is None:
            role = role_override or "agent"

        return role, detected_swarm_id, linked_ids, steps

    @staticmethod
    def _evaluate_reflection(
        turns: List[Dict[str, Any]],
        role: str,
        linked_synced: int,
        correction_detected: bool = False,
    ) -> tuple[bool, str, str]:
        for turn in turns:
            markers = turn.get("reflection_markers") or []
            if markers:
                first = markers[0]
                return (
                    True,
                    f"Explicit reflection marker ({first.get('kind', 'reflect')})",
                    first.get("skill", ""),
                )

        if correction_detected:
            return (
                True,
                "User correction detected — promote to deterministic check (Rule 05)",
                "",
            )

        total_tools = sum(len(t.get("tool_actions", [])) for t in turns)
        total_errors = sum(len(t.get("errors", [])) for t in turns)
        all_phases = {p for t in turns for p in t.get("phases", [])}

        if role == "swarm-coordinator" and (total_tools >= 1 or linked_synced >= 1):
            return True, "Swarm coordinator completed with tool/worker activity", ""

        if total_tools >= 4 and (total_errors >= 1 or "exit_plan_mode" in all_phases):
            reason = (
                "High tool activity with errors"
                if total_errors >= 1
                else "High tool activity with plan-execute phase"
            )
            return True, reason, ""

        return False, "", ""

    def sync_transcript(
        self,
        transcript_path: str,
        conversation_id: Optional[str] = None,
        runtime: str = "auto",
        project_name: Optional[str] = None,
        cwd: Optional[str] = None,
        swarm_id: Optional[str] = None,
        role_override: Optional[str] = None,
        dry_run: bool = False,
        force: bool = False,
        use_llm: bool = False,
        follow_linked: bool = True,
    ) -> Dict[str, Any]:
        """
        Syncs a single transcript (AGY or Claude Code) into OpenBrain memories,
        detecting runtime, role, linked swarm/subagent workers, and reflection triggers.
        """
        detected_runtime = self._detect_runtime(transcript_path, runtime=runtime)

        norm_path = os.path.abspath(transcript_path)
        logs_suffix = os.path.join(".system_generated", "logs")
        parent_dir = os.path.dirname(norm_path)
        if parent_dir.endswith(logs_suffix):
            conv_dir = os.path.dirname(os.path.dirname(parent_dir))
        else:
            conv_dir = parent_dir

        conv_id = conversation_id or os.path.basename(conv_dir) or "unknown-conv"

        watermark = self.memory.get_history_sync_watermark(conv_id) if not force else None
        since_step = watermark["last_synced_step"] if watermark else 0
        conv_since_time = (
            parse_iso_datetime(watermark["last_synced_time"])
            if watermark and watermark.get("last_synced_time")
            else None
        )

        linked_ids: List[str] = []
        if detected_runtime == "claude":
            role = role_override or "agent"
            detected_swarm_id = swarm_id
            turns = ClaudeCodeTranscriptAdapter.parse_turns(
                transcript_path,
                since_time=conv_since_time if not force else None,
                since_step=since_step,
            )
            resolved_project = (
                project_name
                or (os.path.basename(os.path.abspath(cwd)) if cwd else None)
                or os.path.basename(os.getcwd())
                or "default-project"
            )
        else:
            role, detected_swarm_id, linked_ids, raw_steps = self._detect_agy_role_and_linked(
                transcript_path=transcript_path,
                conv_dir=conv_dir,
                conversation_id=conv_id,
                role_override=role_override,
                swarm_id=swarm_id,
            )
            turns = self.parse_turns(
                transcript_path,
                since_time=conv_since_time if not force else None,
                since_step=since_step,
            )
            resolved_project = (
                project_name
                or self.extract_project_name(raw_steps[:15], conv_dir)
            )

        memories_created = 0
        mistakes_recorded = 0
        conversations_updated = 1 if turns else 0

        if turns:
            last_turn_step = turns[-1]["end_step"]
            last_turn_time_raw = turns[-1]["created_at_raw"]

            for turn in turns:
                memory_text = self.synthesize_turn_memory(
                    resolved_project, conv_id, turn, use_llm=use_llm
                )
                tier = "Midterm" if len(turn.get("tool_actions", [])) > 1 else "Shortterm"
                tags = (
                    f"conversation,history-sync,{resolved_project},conv:{conv_id},"
                    f"runtime:{detected_runtime},role:{role}"
                )
                if detected_swarm_id:
                    tags += f",swarm:{detected_swarm_id}"

                if not dry_run:
                    self.memory.save_memory(
                        text=memory_text,
                        tier=tier,
                        source="conversation-history",
                        tags=tags,
                        created_at=turn.get("created_at_raw"),
                    )
                    memories_created += 1

                    if turn.get("errors"):
                        self.memory.save_mistake(
                            task_id=f"{resolved_project}-conv-{conv_id[:8]}",
                            error_trace="\n".join(turn["errors"]),
                            context=f"Conversation turn in {resolved_project}: {turn.get('user_request', '')[:100]}",
                            hypothesis="Investigate failed tool call or step error from conversation history.",
                        )
                        mistakes_recorded += 1

            if not dry_run:
                self.memory.update_history_sync_state(
                    conversation_id=conv_id,
                    project_name=resolved_project,
                    last_step=last_turn_step,
                    last_time=last_turn_time_raw or datetime.now(timezone.utc).isoformat(),
                    new_memories_count=memories_created,
                )

        linked_synced = 0
        if follow_linked and linked_ids:
            for child_id in linked_ids:
                child_logs = os.path.join(self.brain_dir, child_id, ".system_generated", "logs")
                child_transcript = os.path.join(child_logs, "transcript.jsonl")
                if not os.path.exists(child_transcript):
                    child_transcript = os.path.join(child_logs, "transcript_full.jsonl")
                if os.path.exists(child_transcript):
                    child_res = self.sync_transcript(
                        transcript_path=child_transcript,
                        conversation_id=child_id,
                        runtime="agy",
                        project_name=resolved_project,
                        swarm_id=detected_swarm_id or conv_id,
                        role_override="swarm-worker",
                        dry_run=dry_run,
                        force=force,
                        use_llm=use_llm,
                        follow_linked=False,
                    )
                    linked_synced += 1
                    memories_created += child_res.get("memories_created", 0)
                    mistakes_recorded += child_res.get("mistakes_recorded", 0)
                    conversations_updated += child_res.get("conversations_updated", 0)

        correction_detected = detect_user_corrections(turns)
        should_reflect, reflection_reason, reflection_skill = self._evaluate_reflection(
            turns=turns,
            role=role,
            linked_synced=linked_synced,
            correction_detected=correction_detected,
        )

        trajectory_summary = "\n".join(
            f"- {t.get('user_request', '')[:120]}" for t in turns[:5]
        ) if turns else "No new turns."

        return {
            "conversations_updated": conversations_updated,
            "memories_created": memories_created,
            "mistakes_recorded": mistakes_recorded,
            "linked_synced": linked_synced,
            "conversation_id": conv_id,
            "project_name": resolved_project,
            "runtime": detected_runtime,
            "role": role,
            "swarm_id": detected_swarm_id,
            "should_reflect": should_reflect,
            "reflection_reason": reflection_reason,
            "reflection_skill": reflection_skill,
            "correction_detected": correction_detected,
            "correction_check_recommended": correction_detected,
            "trajectory_summary": trajectory_summary,
        }
