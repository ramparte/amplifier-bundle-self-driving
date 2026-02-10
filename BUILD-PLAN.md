# Self-Driving Orchestrator Build Plan

Exact specifications for implementing the self-driving orchestrator system. This file is designed
to be read by a fresh Amplifier session that will do the implementation work.

**Pre-reading:** Read `DESIGN.md` for full context and rationale. Read the
three context files in `context/` for the orchestrator's brain (these are
already written and should not be modified during implementation).

---

## What Already Exists

```
self-driving/
+-- DESIGN.md                              # Full design document (done)
+-- BUILD-PLAN.md                          # This file (done)
+-- context/
|   +-- boot-sequence.md                   # Phase 1-4 boot instructions (done)
|   +-- orchestration-doctrine.md          # Maslow checks, execution loop (done)
|   +-- validation-framework.md            # Typed validation system (done)
+-- agents/                                # Empty (to build)
+-- behaviors/                             # Empty (to build)
+-- modules/                               # Empty (to build)
+-- scripts/                               # Empty (to build)
```

---

## Build Order

Build in this order. Each phase should be committed separately. Run validation
at each phase before proceeding.

### Phase 1: Bundle Skeleton + Agents

Create the minimal bundle that can be loaded by Amplifier, plus the agent
definitions that the orchestrator delegates to.

#### 1a. bundle.md (root bundle)

**File:** `bundle.md`

This is the thin root bundle. Follow the Amplifier bundle format: YAML
frontmatter + markdown body. Consult `foundation:foundation-expert` for
exact format if uncertain.

**Composes:**
- Foundation base (tools, delegation, sessions)
- The three context files (boot-sequence, orchestration-doctrine, validation-framework)
- The agents defined below
- The custom modules (Phase 2)

**Key design:** The orchestrator's context should be THIN. The context files
are the only heavy content. Everything else is delegated to agents (context
sinks).

#### 1b. Worker Agent

**File:** `agents/worker.md`

The worker is a general-purpose implementation agent. It receives a complete
task spec from the orchestrator and returns output. It has NO awareness of
the orchestrator's architecture, the Maslow hierarchy, or other tasks. It is just a
capable agent that follows instructions.

**Character:**
- Thorough and methodical
- Follows the task spec exactly
- Reports what it did, what files it changed, and evidence of completion
- Has access to: filesystem tools, bash, grep, glob, LSP, python_check
- Does NOT have access to: orchestrator state files, other task details

**Agent description pattern:** Follow the WHY/WHEN/WHAT/HOW pattern from
Amplifier agent authoring. The description should make clear this is an
implementation specialist that works from specs.

#### 1c. Reviewer Agent

**File:** `agents/reviewer.md`

The reviewer evaluates worker output adversarially. It NEVER sees worker
reasoning -- only the output artifact and evidence.

**Character:**
- Skeptical by default
- Checks each done_when criterion with specific evidence
- Looks for problems the criteria don't cover
- Produces structured verdicts (pass/needs_work/fail)
- Specific about what's wrong ("in function X, case Y is unhandled")
- Has access to: filesystem tools (read-only), bash (read-only for running tests), python_check
- Does NOT have access to: write tools, orchestrator state files

**Critical:** The reviewer's context_depth MUST be "none" when delegated to.
It must evaluate cold. The orchestrator formats a review spec containing only:
task description, done_when, worker output, collected evidence.

#### 1d. Task Decomposer Agent

**File:** `agents/task-decomposer.md`

Breaks a high-level goal into concrete tasks with validation types and
done_when criteria. Used during the boot negotiation phase.

**Character:**
- Analytical, thinks about dependencies
- Classifies tasks by output type (hard/medium/soft)
- Proposes ambitious but realistic done_when criteria
- Considers ordering (dependencies, risk-first, etc.)
- Has access to: filesystem tools (to survey existing project), grep, glob

**Output format:** A structured task list matching the goals.json schema
from boot-sequence.md.

#### 1e. State Analyst Agent

**File:** `agents/state-analyst.md`

Reads orchestrator state files and diagnoses system health. Used by the Maslow
checks and by the watchdog's recovery analysis.

**Character:**
- Reads state files carefully and completely
- Identifies inconsistencies between files
- Diagnoses stuck states from log patterns
- Produces clear recommendations ("resume from task-003" or "task-005 is stuck, skip it")
- Has access to: filesystem tools (read-only), bash (read-only)

---

### Phase 2: Custom Modules

These are Python modules that plug into the Amplifier kernel. Each follows
the kernel's module protocol. Consult `core:core-expert` for exact contract
details if uncertain.

#### 2a. tool-session-state

**Directory:** `modules/tool-session-state/`

A Tool module that lets the orchestrator read and write session state files
through the LLM tool-calling interface.

**Operations:**
- `read_state(file)` -- Read a state file (goals.json, orchestrator.json, etc.)
- `write_state(file, content)` -- Write a state file (with validation)
- `append_log(entry)` -- Append a JSON line to log.jsonl
- `list_tasks()` -- List all task files with their status
- `read_task(task_id)` -- Read a specific task file

**Implementation notes:**
- All paths are relative to `self-driving-state/` directory (which is relative to CWD)
- Validate JSON before writing
- The `write_state` operation should refuse to write to log.jsonl (append-only)
- The `append_log` operation auto-adds timestamp if not present

**Why a tool and not just filesystem?** The tool provides:
1. Path containment (can't escape self-driving-state/)
2. JSON validation on write
3. Structured output (parsed JSON, not raw text)
4. Append-only enforcement for the log

#### 2b. hooks-heartbeat

**Directory:** `modules/hooks-heartbeat/`

A Hook module that automatically writes heartbeat data to orchestrator.json
after each orchestrator turn.

**Events to hook:**
- `orchestrator:turn_complete` (or equivalent -- check what events are available)
- The hook fires after each LLM response in the orchestrator session

**What it writes:**
- Updates `last_heartbeat` in orchestrator.json with current ISO timestamp
- Does NOT overwrite other fields (read-modify-write pattern)

**Implementation notes:**
- Must handle missing file gracefully (first turn before state is initialized)
- Should be very fast (file I/O only, no LLM calls)
- Check what orchestrator events are available in Amplifier. If
  `orchestrator:turn_complete` doesn't exist, use `assistant:response` or
  similar. Consult `core:core-expert` for available events.

#### 2c. hooks-token-tracker

**Directory:** `modules/hooks-token-tracker/`

A Hook module that accumulates token usage across turns and surfaces it.

**Events to hook:**
- `content_block:end` or `llm:response` -- whichever carries usage data
  (research showed `content_block:end` carries it via ChatResponse.usage)

**What it does:**
1. On each event: extract input_tokens and output_tokens from the event data
2. Accumulate into running totals
3. Either:
   a. Inject into context (like hooks-status-context does for git info) -- so
      the orchestrator sees "Cumulative tokens: X input, Y output" in its
      system context, OR
   b. Write to orchestrator.json under a `token_usage` field, OR
   c. Both

**Implementation notes:**
- Consult `core:core-expert` for how to inject context (the status-context
  hook is the reference pattern)
- The accumulation state must survive across turns within a session
  (instance variable on the hook object is fine)
- Must handle the case where usage data is missing (some events may not have it)

---

### Phase 3: Watchdog Script

#### 3a. watchdog.sh

**File:** `scripts/watchdog.sh`

An ultra-thin bash script that monitors the orchestrator's PID and restarts
it if it dies.

**Arguments:** `watchdog.sh <orchestrator_pid> <state_dir> <project_dir>`

**Behavior:**
```bash
# Configuration
MAX_RESTARTS=3
CHECK_INTERVAL=30        # seconds between PID checks
HEARTBEAT_STALE=600      # 10 minutes = heartbeat considered stale

# Main loop
while true:
    # Check if orchestrator wants us to stop
    status = read orchestrator.json -> status field
    if status == "complete" or status == "failed":
        log "Run finished with status: $status. Watchdog exiting."
        exit 0

    # Check if PID is alive
    if ! kill -0 $PID 2>/dev/null:
        # PID is dead
        restart_count++
        if restart_count > MAX_RESTARTS:
            log "Max restarts exceeded. Giving up."
            write status="failed" to orchestrator.json
            exit 1
        
        log "Orchestrator died. Restart $restart_count of $MAX_RESTARTS"
        
        # Start new Amplifier session with resume context
        new_pid = start_new_session()
        PID = new_pid
        write new PID to state
    else:
        # PID is alive, check heartbeat freshness
        heartbeat_age = now - last_heartbeat from orchestrator.json
        if heartbeat_age > HEARTBEAT_STALE:
            log "WARNING: Orchestrator alive but heartbeat stale ($heartbeat_age seconds)"
            # Don't kill -- it might be in a long sub-agent call
            # Just log for diagnostics
    
    sleep $CHECK_INTERVAL
```

**start_new_session():**
```bash
# Build resume prompt from state files
resume_context="You are the self-driving orchestrator resuming after a crash. Read self-driving-state/ for full context."

# Start Amplifier in background
amplifier run --bundle ./bundle.md "$resume_context" &
echo $!  # Return new PID
```

**Implementation notes:**
- Use `jq` for JSON parsing (check if available, fall back to grep if not)
- Log to `self-driving-state/watchdog.log` with timestamps
- Write own PID to `self-driving-state/watchdog.pid` on startup
- Handle SIGTERM gracefully (clean exit)
- The exact `amplifier run` command may need adjustment based on how the CLI
  works -- test this during implementation
- Consider: should the watchdog run in tmux? Or just background? The overnight
  build used tmux. If available, tmux provides a recoverable terminal.

---

### Phase 4: Integration and Testing

#### 4a. End-to-End Test: Simple Code Task

Test the full loop with a trivial task:

1. Start the orchestrator with: "Create a Python function that reverses a string,
   with tests"
2. Verify: negotiation happens, plan is presented, user confirms
3. Verify: watchdog starts, state files are created
4. Verify: worker produces code, reviewer validates it, tests pass
5. Verify: state files reflect completion, summary is generated

**Pass criteria:** The function exists, tests pass, state files are consistent,
log shows the full lifecycle.

#### 4b. End-to-End Test: Multi-Task with Failure

Test stuck detection and skip:

1. Start the orchestrator with 3 tasks, one of which is intentionally impossible
   (e.g., "implement perpetual motion")
2. Verify: the impossible task fails max iterations
3. Verify: the system marks it as stuck and moves on
4. Verify: other tasks complete normally
5. Verify: completion summary mentions the stuck task

#### 4c. End-to-End Test: Crash Recovery

Test the watchdog restart:

1. Start the orchestrator with a multi-task goal
2. After 1-2 tasks complete, kill the orchestrator process
3. Verify: watchdog detects the death and restarts
4. Verify: new instance reads state files and resumes
5. Verify: the run completes with the restart noted in the log

#### 4d. End-to-End Test: Context Pressure

Test self-spawn:

1. Start the orchestrator with many tasks (10+)
2. Monitor token accumulation
3. Verify: at some point, the orchestrator spawns itself
4. Verify: the new instance continues from where the old one left off
5. Verify: state files remain consistent

---

## Implementation Notes for the Builder

### Amplifier Bundle Format

Consult `foundation:foundation-expert` for the exact bundle.md format. The
canonical example is `amplifier-bundle-recipes`. Key points:
- YAML frontmatter with `bundle:` section
- Markdown body for context
- Agent definitions reference via `agents:` section in YAML
- Module references via `tools:`, `hooks:` sections
- Context files via `context:` section

### Module Protocol

Consult `core:core-expert` for exact module contracts:
- **Tool protocol:** `execute(input) -> result` with JSON schema for inputs
- **Hook protocol:** `__call__(event, data) -> HookResult`
- Each module needs `__init__.py` with the class and a way to register it

### Testing Strategy

- Unit test each module independently before integration
- Test the watchdog script manually (start a sleep process, kill it, verify restart)
- Test the full loop with a simple task before attempting complex scenarios
- Use `amplifier run --bundle ./bundle.md` for integration testing

### What NOT to Change

The three context files (`boot-sequence.md`, `orchestration-doctrine.md`,
`validation-framework.md`) are the orchestrator's brain. They should NOT be
modified during implementation. If something in them seems wrong, flag it
for discussion rather than changing it -- they represent careful design decisions.

The DESIGN.md is reference material. Don't modify it during implementation.

### When to Ask for Help

- **Bundle format questions:** Delegate to `foundation:foundation-expert`
- **Module protocol questions:** Delegate to `core:core-expert`
- **Hook event questions:** Delegate to `core:core-expert`
- **Session/spawn questions:** Delegate to `foundation:session-analyst`
- **If something in the context files seems wrong:** Flag it, don't change it

---

## Success Criteria for the Full Build

The system is "done" when:

1. `amplifier run --bundle ./bundle.md "Build X"` starts the boot sequence
2. The orchestrator negotiates a plan with the user
3. The watchdog starts and monitors the orchestrator
4. Tasks are delegated to workers and validated by reviewers
5. State files are maintained throughout (heartbeat, log, task files)
6. The Maslow checks run before each task
7. A crash triggers watchdog restart and successful resume
8. Context pressure triggers self-spawn
9. Completion produces a summary and reflection
10. The wisdom store is written to (even if only one entry)
