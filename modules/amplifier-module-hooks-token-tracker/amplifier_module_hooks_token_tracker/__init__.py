"""Self-driving orchestrator token tracking hook — accumulates usage across turns.

Two capabilities:
1. **Accumulate** token counts from every LLM response (provider:response
   and content_block:end events carry usage data).
2. **Inject** cumulative counts into agent context before each LLM call
   (the "status-context" pattern — hook provider:request, return
   HookResult with action="inject_context" and ephemeral=True).

Optionally writes a token_usage.json file for external consumption.

Events used (from amplifier_core.events):
    CONTENT_BLOCK_END = "content_block:end"  — carries data["usage"] dict
    PROVIDER_REQUEST  = "provider:request"   — fires right before LLM call
    EXECUTION_START   = "execution:start"    — fires at start of each turn

Usage data shape (observed in hooks-streaming-ui):
    data["usage"] = {
        "input_tokens": int,
        "output_tokens": int,
        "cache_read_input_tokens": int,      # Anthropic-specific
        "cache_creation_input_tokens": int,   # Anthropic-specific
    }

Hook state persistence:
    The hook object is instantiated ONCE in mount() and lives for the
    entire session. Instance variables (self._total_*) accumulate across
    all turns — no files needed for in-session state.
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


class TokenTracker:
    """Accumulates token usage in instance state across the full session."""

    def __init__(self, state_dir: str | None = None, inject_context: bool = True):
        self._state_dir = state_dir
        self._inject_context = inject_context

        # Session-lifetime accumulators (persist across all turns)
        self._total_input_tokens: int = 0
        self._total_output_tokens: int = 0
        self._total_cache_read: int = 0
        self._total_cache_create: int = 0
        self._total_requests: int = 0

        # Per-turn accumulators (reset on execution:start)
        self._turn_input_tokens: int = 0
        self._turn_output_tokens: int = 0

    # -- handlers ----------------------------------------------------------

    async def on_content_block_end(
        self, event: str, data: dict[str, Any]
    ) -> HookResult:
        """Accumulate token usage from each content block.

        The content_block:end event carries data["usage"] with the token
        counts for the full LLM response. We only count on the last block
        to avoid double-counting (same usage dict is on every block, but
        the is_last_block check in streaming-ui confirms this pattern).
        """
        usage = data.get("usage")
        if not usage:
            return HookResult(action="continue")

        # Check if this is the last block (avoid double-counting)
        block_index = data.get("block_index")
        total_blocks = data.get("total_blocks")
        is_last_block = block_index == total_blocks - 1 if total_blocks else True

        if not is_last_block:
            return HookResult(action="continue")

        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        cache_read = usage.get("cache_read_input_tokens", 0)
        cache_create = usage.get("cache_creation_input_tokens", 0)

        # Accumulate session totals
        self._total_input_tokens += input_tokens + cache_read + cache_create
        self._total_output_tokens += output_tokens
        self._total_cache_read += cache_read
        self._total_cache_create += cache_create
        self._total_requests += 1

        # Accumulate turn totals
        self._turn_input_tokens += input_tokens + cache_read + cache_create
        self._turn_output_tokens += output_tokens

        # Write to file for external consumption
        if self._state_dir:
            self._write_state()

        return HookResult(action="continue")

    async def on_provider_request(self, event: str, data: dict[str, Any]) -> HookResult:
        """Inject cumulative token counts before each LLM call.

        This is the "status-context" pattern used by hooks-status-context:
        - Hook into "provider:request" (fires right before LLM call)
        - Return HookResult with action="inject_context"
        - Set ephemeral=True so it is NOT stored in conversation history
        - Set context_injection_role="user" for visibility (same as status-context)
        - Set suppress_output=True to hide from user transcript
        """
        if not self._inject_context or self._total_requests == 0:
            return HookResult(action="continue")

        total = self._total_input_tokens + self._total_output_tokens
        turn_total = self._turn_input_tokens + self._turn_output_tokens

        status_lines = [
            f"Session: {self._total_input_tokens:,} in / {self._total_output_tokens:,} out / {total:,} total",
            f"This turn: {self._turn_input_tokens:,} in / {self._turn_output_tokens:,} out / {turn_total:,} total",
            f"LLM calls: {self._total_requests}",
        ]
        if self._total_cache_read > 0:
            pct = (
                int((self._total_cache_read / self._total_input_tokens) * 100)
                if self._total_input_tokens
                else 0
            )
            status_lines.append(f"Cache hit: {pct}%")

        status = "\n".join(status_lines)

        return HookResult(
            action="inject_context",
            context_injection=f'<token-usage source="hooks-token-tracker">\n{status}\n</token-usage>',
            context_injection_role="user",  # "user" role is more visible than "system"
            ephemeral=True,  # NOT stored in conversation history
            suppress_output=True,  # Don't show in user transcript
        )

    async def on_execution_start(self, event: str, data: dict[str, Any]) -> HookResult:
        """Reset per-turn counters at the start of each orchestrator execution."""
        self._turn_input_tokens = 0
        self._turn_output_tokens = 0
        return HookResult(action="continue")

    # -- internals ---------------------------------------------------------

    def _write_state(self) -> None:
        """Write current token state to file for external consumption."""
        if not self._state_dir:
            return
        try:
            state_path = Path(self._state_dir) / "token_usage.json"
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(
                json.dumps(
                    {
                        "total_input_tokens": self._total_input_tokens,
                        "total_output_tokens": self._total_output_tokens,
                        "total_cache_read_tokens": self._total_cache_read,
                        "total_cache_create_tokens": self._total_cache_create,
                        "total_requests": self._total_requests,
                        "turn_input_tokens": self._turn_input_tokens,
                        "turn_output_tokens": self._turn_output_tokens,
                        "last_updated": datetime.now(timezone.utc).isoformat(),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
        except Exception as e:
            logger.debug(f"Token state write failed: {e}")


# ---------------------------------------------------------------------------
# mount() — the entry point the kernel calls
# ---------------------------------------------------------------------------


async def mount(coordinator: Any, config: dict[str, Any] | None = None) -> None:
    """Register token tracking hooks.

    Config:
        state_dir:       Base state directory (optional — enables file output).
        inject_context:  Inject token counts before LLM calls (default: True).
    """
    config = config or {}

    tracker = TokenTracker(
        state_dir=config.get("state_dir"),
        inject_context=config.get("inject_context", True),
    )

    # Accumulate usage from every LLM response.
    # content_block:end carries data["usage"] with full token counts.
    coordinator.hooks.register(
        "content_block:end",
        tracker.on_content_block_end,
        priority=50,
        name="token-tracker-accumulate",
    )

    # Inject cumulative counts right before each LLM call.
    # This is the same event hooks-status-context uses.
    coordinator.hooks.register(
        "provider:request",
        tracker.on_provider_request,
        priority=50,
        name="token-tracker-inject",
    )

    # Reset per-turn counters at the start of each orchestrator execution.
    coordinator.hooks.register(
        "execution:start",
        tracker.on_execution_start,
        priority=10,
        name="token-tracker-turn-reset",
    )

    logger.info("hooks-token-tracker mounted")
