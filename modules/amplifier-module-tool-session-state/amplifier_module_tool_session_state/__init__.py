"""Self-driving orchestrator session state management tools.

Provides read_state, write_state, append_log, list_tasks, and read_task
operations for managing JSON state files in a session directory.
"""

# Amplifier module metadata
__amplifier_module_type__ = "tool"

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from amplifier_core import ModuleCoordinator, ToolResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tool classes
# ---------------------------------------------------------------------------


class ReadStateTool:
    """Read a JSON state file from the session state directory."""

    name = "read_state"
    description = """Reads a JSON state file from the session state directory.

Usage:
- Provide the filename (e.g., 'session.json', 'config.json')
- Returns parsed JSON content as structured data
- Returns error if file doesn't exist or contains invalid JSON
"""

    def __init__(self, state_dir: str):
        self._state_dir = Path(state_dir)

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file": {
                    "type": "string",
                    "description": "Name of the state file to read (e.g., 'session.json')",
                },
            },
            "required": ["file"],
        }

    async def execute(self, input: dict[str, Any]) -> ToolResult:
        try:
            file_name = input.get("file")
            if not file_name:
                return ToolResult(success=False, error={"message": "file is required"})

            file_path = (self._state_dir / file_name).resolve()

            # Security: prevent path traversal
            if not file_path.is_relative_to(self._state_dir.resolve()):
                return ToolResult(
                    success=False, error={"message": "Path traversal not allowed"}
                )

            if not file_path.exists():
                return ToolResult(
                    success=False, error={"message": f"File not found: {file_name}"}
                )

            content = json.loads(file_path.read_text(encoding="utf-8"))
            return ToolResult(success=True, output=content)

        except json.JSONDecodeError as e:
            return ToolResult(success=False, error={"message": f"Invalid JSON: {e}"})
        except Exception as e:
            return ToolResult(
                success=False, error={"message": str(e), "type": type(e).__name__}
            )


class WriteStateTool:
    """Write a JSON state file with validation."""

    name = "write_state"
    description = """Writes content to a JSON state file in the session state directory.

Usage:
- Content must be valid JSON (object, array, string, number, or boolean)
- Overwrites existing file if present
- Creates parent directories if needed
"""

    def __init__(self, state_dir: str):
        self._state_dir = Path(state_dir)

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file": {
                    "type": "string",
                    "description": "Name of the state file to write (e.g., 'session.json')",
                },
                "content": {
                    "description": "JSON content to write (object, array, or primitive)",
                },
            },
            "required": ["file", "content"],
        }

    async def execute(self, input: dict[str, Any]) -> ToolResult:
        try:
            file_name = input.get("file")
            content = input.get("content")

            if not file_name:
                return ToolResult(success=False, error={"message": "file is required"})
            if content is None:
                return ToolResult(
                    success=False, error={"message": "content is required"}
                )

            # log.jsonl is append-only — must use append_log instead
            if file_name == "log.jsonl":
                return ToolResult(
                    success=False,
                    error={
                        "message": "Cannot write to log.jsonl directly. "
                        "Use append_log operation instead. The log is append-only."
                    },
                )

            file_path = (self._state_dir / file_name).resolve()
            if not file_path.is_relative_to(self._state_dir.resolve()):
                return ToolResult(
                    success=False, error={"message": "Path traversal not allowed"}
                )

            file_path.parent.mkdir(parents=True, exist_ok=True)

            # json.dumps validates serializability; raises TypeError if not
            serialized = json.dumps(content, indent=2)
            file_path.write_text(serialized + "\n", encoding="utf-8")

            return ToolResult(
                success=True,
                output={"written": file_name, "bytes": file_path.stat().st_size},
            )

        except TypeError as e:
            return ToolResult(
                success=False, error={"message": f"Content not JSON-serializable: {e}"}
            )
        except Exception as e:
            return ToolResult(
                success=False, error={"message": str(e), "type": type(e).__name__}
            )


class AppendLogTool:
    """Append a JSON line to the session log."""

    name = "append_log"
    description = """Appends a JSON entry as a new line to log.jsonl in the state directory.

Usage:
- Each entry becomes one line in JSONL format
- Automatically adds a _timestamp field
- Creates log.jsonl if it doesn't exist
"""

    def __init__(self, state_dir: str):
        self._state_dir = Path(state_dir)

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "entry": {
                    "description": "JSON object to append as a log entry",
                },
            },
            "required": ["entry"],
        }

    async def execute(self, input: dict[str, Any]) -> ToolResult:
        try:
            entry = input.get("entry")
            if entry is None:
                return ToolResult(success=False, error={"message": "entry is required"})

            # Normalize to dict so we can add timestamp
            if isinstance(entry, str):
                entry = {"message": entry}
            elif not isinstance(entry, dict):
                entry = {"value": entry}

            entry["_timestamp"] = datetime.now(timezone.utc).isoformat()

            log_path = self._state_dir / "log.jsonl"
            log_path.parent.mkdir(parents=True, exist_ok=True)

            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")

            return ToolResult(success=True, output={"appended": True})

        except Exception as e:
            return ToolResult(
                success=False, error={"message": str(e), "type": type(e).__name__}
            )


class ListTasksTool:
    """List task files with their status."""

    name = "list_tasks"
    description = """Lists all task files in the tasks/ subdirectory with their status.

Returns a list of task objects with id, status, and title fields.
Task files are JSON files in the tasks/ subdirectory.
"""

    def __init__(self, state_dir: str):
        self._state_dir = Path(state_dir)

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {},
        }

    async def execute(self, input: dict[str, Any]) -> ToolResult:
        try:
            tasks_dir = self._state_dir / "tasks"
            if not tasks_dir.exists():
                return ToolResult(success=True, output={"tasks": [], "count": 0})

            tasks = []
            for task_file in sorted(tasks_dir.glob("*.json")):
                try:
                    data = json.loads(task_file.read_text(encoding="utf-8"))
                    tasks.append(
                        {
                            "id": task_file.stem,
                            "status": data.get("status", "unknown"),
                            "title": data.get("title", task_file.stem),
                        }
                    )
                except (json.JSONDecodeError, OSError):
                    tasks.append(
                        {
                            "id": task_file.stem,
                            "status": "error",
                            "title": task_file.stem,
                        }
                    )

            return ToolResult(
                success=True, output={"tasks": tasks, "count": len(tasks)}
            )

        except Exception as e:
            return ToolResult(
                success=False, error={"message": str(e), "type": type(e).__name__}
            )


class ReadTaskTool:
    """Read a specific task file by ID."""

    name = "read_task"
    description = """Reads a specific task file by ID from the tasks/ subdirectory.

Usage:
- Provide the task_id (filename without .json extension)
- Returns full task JSON content
"""

    def __init__(self, state_dir: str):
        self._state_dir = Path(state_dir)

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": "Task identifier (filename without .json extension)",
                },
            },
            "required": ["task_id"],
        }

    async def execute(self, input: dict[str, Any]) -> ToolResult:
        try:
            task_id = input.get("task_id")
            if not task_id:
                return ToolResult(
                    success=False, error={"message": "task_id is required"}
                )

            task_path = (self._state_dir / "tasks" / f"{task_id}.json").resolve()
            if not task_path.is_relative_to(self._state_dir.resolve()):
                return ToolResult(
                    success=False, error={"message": "Path traversal not allowed"}
                )

            if not task_path.exists():
                return ToolResult(
                    success=False, error={"message": f"Task not found: {task_id}"}
                )

            content = json.loads(task_path.read_text(encoding="utf-8"))
            return ToolResult(success=True, output=content)

        except Exception as e:
            return ToolResult(
                success=False, error={"message": str(e), "type": type(e).__name__}
            )


# ---------------------------------------------------------------------------
# mount() — the entry point the kernel calls
# ---------------------------------------------------------------------------


async def mount(
    coordinator: ModuleCoordinator, config: dict[str, Any] | None = None
) -> None:
    """Mount all session-state tools.

    Config:
        state_dir: Path to the session state directory (required).
    """
    config = config or {}
    state_dir = config.get("state_dir")

    if not state_dir:
        logger.warning("tool-session-state: no state_dir in config, skipping mount")
        return None  # Graceful degradation

    # Ensure state_dir exists
    Path(state_dir).mkdir(parents=True, exist_ok=True)

    tools = [
        ReadStateTool(state_dir),
        WriteStateTool(state_dir),
        AppendLogTool(state_dir),
        ListTasksTool(state_dir),
        ReadTaskTool(state_dir),
    ]

    for tool in tools:
        await coordinator.mount("tools", tool, name=tool.name)

    logger.info(f"Mounted {len(tools)} session-state tools (state_dir={state_dir})")
