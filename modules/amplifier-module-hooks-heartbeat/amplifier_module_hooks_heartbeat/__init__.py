"""Self-driving orchestrator heartbeat hook — updates last_heartbeat in orchestrator.json.

Registers for tool:post and content_block:end events so external processes
(including state-analyst) can monitor liveness via the orchestrator.json
state file.  Pure file I/O, no LLM calls, designed to be as fast as possible.

Events used (from amplifier_core.events):
    TOOL_POST        = "tool:post"          — after each tool execution
    CONTENT_BLOCK_END = "content_block:end"  — after each LLM response block
"""

# Amplifier module metadata
__amplifier_module_type__ = "hook"

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from amplifier_core.models import HookResult

logger = logging.getLogger(__name__)

ORCHESTRATOR_FILE = "orchestrator.json"


class HeartbeatHook:
    """Updates the ``last_heartbeat`` field in orchestrator.json.

    Uses a read-modify-write pattern so that other fields in the file are
    preserved.  If orchestrator.json doesn't exist yet (first turn before
    state is initialised), the write is silently skipped.

    Instance lives for the full session so ``_count`` accumulates across
    turns.
    """

    def __init__(self, state_dir: Path):
        self._orchestrator_path = state_dir / ORCHESTRATOR_FILE
        self._count: int = 0

    # -- handlers ----------------------------------------------------------

    async def on_tool_post(self, event: str, data: dict[str, Any]) -> HookResult:
        """Fire after every tool execution."""
        self._write()
        return HookResult(action="continue")

    async def on_content_block_end(
        self, event: str, data: dict[str, Any]
    ) -> HookResult:
        """Fire after every LLM response content block."""
        self._write()
        return HookResult(action="continue")

    # -- internals ---------------------------------------------------------

    def _write(self) -> None:
        """Read-modify-write ``last_heartbeat`` into orchestrator.json.

        Skips silently when orchestrator.json does not yet exist.
        Swallows all exceptions so the agent loop is never blocked.
        """
        try:
            if not self._orchestrator_path.exists():
                return

            self._count += 1
            raw = self._orchestrator_path.read_text(encoding="utf-8")
            state = json.loads(raw)
            state["last_heartbeat"] = datetime.now(timezone.utc).isoformat()
            self._orchestrator_path.write_text(
                json.dumps(state, indent=2) + "\n", encoding="utf-8"
            )
        except Exception as e:
            # Never block the agent loop for a heartbeat failure
            logger.debug(f"Heartbeat write failed: {e}")


# ---------------------------------------------------------------------------
# mount() — the entry point the kernel calls
# ---------------------------------------------------------------------------


async def mount(coordinator: Any, config: dict[str, Any] | None = None) -> None:
    """Register heartbeat hook handlers.

    Config:
        state_dir:  Base state directory (default: "self-driving-state").
    """
    config = config or {}
    state_dir = Path(config.get("state_dir", "self-driving-state"))

    hook = HeartbeatHook(state_dir)

    # Priority 90 = run late, after important hooks have finished.
    # These are pure observation — they never block or inject.
    coordinator.hooks.register(
        "tool:post",
        hook.on_tool_post,
        priority=90,
        name="heartbeat-tool-post",
    )
    coordinator.hooks.register(
        "content_block:end",
        hook.on_content_block_end,
        priority=90,
        name="heartbeat-content-block-end",
    )

    logger.info(f"hooks-heartbeat mounted → {state_dir / ORCHESTRATOR_FILE}")
