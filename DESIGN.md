# Self-Driving Orchestrator: Design Document

## A Self-Managing, Self-Directed Amplifier System

**Status:** Design phase
**Date:** 2026-02-10
**Authors:** Sam Schillace + Amplifier design session

---

## 1. Vision

Large language models are smart but lack metacognition. They can solve hard
problems in a single session but cannot manage themselves across sessions,
recover from failures, monitor their own health, or set their own goals.

The self-driving orchestrator is a system built on Amplifier that adds these missing layers. It is:

- **Self-managing**: sessions monitor their own health and recover from failures
- **Self-directing**: the system can decompose goals, validate work, and make
  progress autonomously
- **Self-motivated** (aspirational): the system can identify its own weaknesses,
  add to its goals, and improve over time

The organizing metaphor is **Maslow's hierarchy of needs**. Just as humans cannot
pursue creativity when their survival is threatened, an AI system cannot pursue
ambitious goals when its sessions are incoherent or its state is corrupted. The
hierarchy enforces a priority ordering: lower layers must be satisfied before
higher layers are attempted.

### 1.1 What This Is NOT

- Not a new LLM or fine-tune. The self-driving orchestrator uses existing models as-is.
- Not an Amplifier kernel modification. Everything is bundles, hooks, and tools.
- Not a theoretical framework. This is a buildable system with concrete
  mechanisms for each layer.

### 1.2 The Long-Term Vision: Self-Motivation

The initial build focuses on layers 1-5 (survival through goal completion).
But the deeper aspiration is a system that can:

- Notice patterns in its own failures and add "learn about X" to its goals
- Identify capabilities it lacks and propose acquiring them
- Reflect on completed work and extract reusable strategies
- Maintain a growing "operational wisdom" library

This is metacognition built from the outside in: not by making the model
introspective, but by building external structures (state files, review loops,
goal registries) that create the functional equivalent of self-awareness.

---

## 2. Research Foundations

This design draws on extensive research across the Amplifier ecosystem and
related multi-agent systems. Key sources and patterns are documented here so
future sessions can understand the reasoning.

### 2.1 The Overnight Build (amplifier-distro)

The most battle-tested autonomous session system in the ecosystem. Ran 8 hours
unattended, completed 10 implementation tasks, grew test coverage from 469 to
755 tests, produced 9 commits.

**Architecture:**
```
Orchestrator Session (claude-opus, ~93 transcript lines)
  +-- Implementation Sub-Agent (per task)
  +-- Verification Sub-Agent (per task, separate from implementer)
  +-- Git Commit (after each verified task)
  +-- Status File Update (after each task)
```

**Key doctrine ("The Seven Rules"):**
1. "Don't do implementation work yourself" -- delegate ALL implementation
2. Separate verification sessions -- a SECOND sub-agent verifies work
3. "Don't get stuck" -- if 2+ attempts fail, mark as problematic, MOVE ON
4. Persist state to files -- "This file is your insurance policy"
5. Commit after each task -- run ALL tests, commit, update status
6. "Don't get confused" -- keep messages short, don't hold implementation details
7. Time budget -- each task has a budget; exceed 2x = stuck

**Critical insight:** "Your context is precious -- it's the thread that ties the
whole night together. If you burn it on file reads and code edits, you'll get
confused and lose track."

### 2.2 The Overnight Supervisor (overnight-supervisor.sh)

A 432-line bash script that monitored the overnight build. Ran hourly health
checks collecting 10 metrics as JSON: transcript size, transcript mtime, git
HEAD, commit count, sub-session count, newest sub-session events size, amplifier
process count/PIDs, tmux session alive status, timestamp.

**Stuck detection:** Compare metrics to previous check. No progress on ANY metric
for 2 consecutive checks = stuck. Triggers recovery.

**Recovery flow:**
1. Deep analysis -- spawn fresh session with session-analyst to diagnose
2. Kill stuck session -- SIGTERM, wait 5s, force-kill survivors
3. Generate resume instructions -- write RESUME.md with current state + diagnosis
4. Checkpoint commit -- commit status + resume files to git
5. Start new session in tmux -- with carefully crafted resume prompt

**Safety:** MAX_RESTARTS=3. Only kills processes matching repo CWD. Dry-run mode.

### 2.3 Ecosystem Patterns (ramparte + bkrabach repos)

| Pattern | Source | Mechanism |
|---------|--------|-----------|
| Supervised work loop | ramparte/amplifier-toolkit (looper) | Separate supervisor agent evaluates completion with confidence scoring; user input injection via file |
| Triple review | bkrabach/superpowers | Implementer -> spec reviewer -> code quality reviewer |
| Phase-based project management | ramparte/project-orchestrator | Quality gates between phases; .longbuilder/state/ persistence |
| DOT graph pipeline | bkrabach/attractor | Checkpointing + retry at step level |
| Multi-instance via Slack | bkrabach/amplifier-hive-slack | Sessions on different machines; mid-execution steering |
| Agent-to-agent via SharePoint | ramparte/amplifier-toolkit (m365-collab) | post_task -> claim_task -> complete_task |
| Self-improving loop | amplifier-distro planning docs | Observe -> Diagnose -> Act -> Verify |

### 2.4 Amplifier Primitives Available

The kernel provides mechanisms; the self-driving orchestrator adds policy on top.

| Primitive | What It Gives Us |
|-----------|-----------------|
| Hooks (lifecycle observers) | Self-monitoring, heartbeat, token tracking |
| Spawn (parent->child sessions) | Worker delegation with clean context |
| Session resumption (session_id) | Multi-turn agent engagement |
| Recipes (multi-step workflows) | Orchestrated workflows with approval gates |
| Filesystem | Universal state bus (no databases needed) |
| Events (content_block:end, llm:response) | Per-turn token usage data |
| Bundles (composable config) | Modular capabilities via behavior composition |
| Context sink pattern | Heavy docs in agents, thin pointers in orchestrator |

### 2.5 Token Usage: Current State

Token data flows: Provider -> ChatResponse.usage -> content_block:end event ->
streaming UI display. The CLI shows per-turn tokens.

**Critical gap:** There is NO built-in cumulative token tracking. SessionStatus
has total_input_tokens/total_output_tokens fields but they are never populated.

**Solution path:** A custom hook on content_block:end or llm:response can
accumulate tokens per turn. The hook can:
- Register a capability via coordinator.register_capability() for tool access
- Inject cumulative counts into context (like hooks-status-context does for git)
- Write to a state file for external monitoring

Foundation example 18_custom_hooks.py demonstrates the CostTracker pattern.

---

## 3. The Hierarchy of Needs

### 3.1 Design Intent

The Maslow hierarchy is not just a system health framework. It is the organizing
principle for a self-directed agent. The lower layers (survival, safety) keep the
system alive. The middle layers (coordination, quality) keep the system effective.
The upper layers (self-actualization, growth) make the system genuinely autonomous
-- capable of setting its own goals, learning from its own experience, and
improving over time.

Self-motivation is not a future add-on. It is woven into every layer from the
start. Even at L1, the system is self-aware (tracking its own token usage). At
L2, it self-heals. At L4, it learns from validation outcomes. At L5, it reflects
and proposes new goals. The full hierarchy is a gradient from reactive
self-preservation to proactive self-improvement.

### 3.2 The Model

```
+---------------------------------------------------+
|  L5: SELF-ACTUALIZATION & GROWTH                  |
|  Creative problem-solving, meta-goal formation,   |
|  self-improvement, operational wisdom             |
|                                                   |
|  Not just "complete the task list" but "become    |
|  better at completing task lists." The system     |
|  reflects on outcomes, notices patterns in its    |
|  own failures, proposes new goals, and            |
|  accumulates strategies that persist across runs. |
|                                                   |
|  Mechanism: Reflection after each task, wisdom    |
|  store (append-only), self-proposed goals with    |
|  human review, pattern recognition across runs    |
+---------------------------------------------------+
|  L4: QUALITY & EFFECTIVENESS                      |
|  Work meets standards, validation produces        |
|  honest signal, outcomes are tracked              |
|                                                   |
|  The system doesn't just validate -- it learns    |
|  WHAT validation approaches work for what task    |
|  types. If antagonistic review keeps catching     |
|  the same class of issue, that's a pattern to     |
|  feed back to workers proactively.                |
|                                                   |
|  Mechanism: Typed validation framework,           |
|  antagonistic review, outcome tracking,           |
|  validation strategy adaptation                   |
+---------------------------------------------------+
|  L3: COORDINATION & CONTEXT                       |
|  State is consistent, goals are shared,           |
|  sibling sessions (if any) are aligned            |
|                                                   |
|  The system maintains a coherent understanding    |
|  of where it is and what it's doing. When         |
|  resuming after a crash, it can reconstruct its   |
|  situation from state files alone.                |
|                                                   |
|  Mechanism: Shared state files, coordination      |
|  log, goal registry, crash recovery protocol      |
+---------------------------------------------------+
|  L2: SAFETY & RECOVERY                            |
|  Errors are caught, stuck states are detected,    |
|  the system can unstick itself                    |
|                                                   |
|  The system never flails. If a task fails twice,  |
|  it moves on. If it detects a loop, it breaks     |
|  out. If something unexpected happens, it drops   |
|  down to L1 and re-establishes basics.            |
|                                                   |
|  Mechanism: Watchdog process, stuck detection,    |
|  max-retry limits, escalation paths               |
+---------------------------------------------------+
|  L1: SURVIVAL & SELF-AWARENESS                    |
|  Session is coherent, context is conserved,       |
|  state is persisted, heartbeat is alive           |
|                                                   |
|  The most fundamental form of self-awareness:     |
|  "Am I still functioning?" The system tracks      |
|  its own resource consumption and takes action    |
|  before exhaustion -- not because it was told     |
|  to, but because survival is a precondition for   |
|  everything else.                                 |
|                                                   |
|  Mechanism: Token tracking hook, heartbeat,       |
|  state files, delegation doctrine, self-spawn     |
+---------------------------------------------------+
```

### 3.3 The Maslow Property

**Lower layers are preconditions for higher layers.** The orchestrator enforces
this by checking layers bottom-up before attempting any work:

```
Before ANY task delegation:

L1 SURVIVAL: Am I still functioning?
  - Token accumulation: approaching context pressure?
    -> Yes: spawn self to continue, hand off state
  - Heartbeat: updated recently?
    -> No: write one now
  - State files: readable and consistent?
    -> No: critical failure, attempt recovery
  FAIL: Do not proceed. Self-heal first.

L2 SAFETY: Can I recover from problems?
  - Watchdog: still running? (check PID file)
  - Last task: did it succeed or fail?
  - Loop detection: same task failing 2+ times?
  FAIL: Assess situation. Skip task, try next, or escalate.

L3 COORDINATION: Do I know where I am?
  - Goals: does goals.json match my understanding?
  - State: have external changes occurred?
  - Resume: if I just restarted, have I fully re-oriented?
  FAIL: Re-read all state files. Reconcile before proceeding.

L4 QUALITY: Is my work honest?
  - Validation: are completed tasks genuinely passing?
  - Signal quality: is the reviewer finding real issues
    or rubber-stamping?
  - Patterns: am I seeing the same class of failure repeatedly?
    -> Yes: feed the pattern to workers proactively
  FAIL: Tighten criteria or request human guidance.

L5 GROWTH: Am I learning?
  - Progress: tasks done vs remaining, within time budget?
  - Reflection: what did I learn from the last task?
  - Meta-goals: should I add a self-improvement goal based
    on what I've observed?
  - Wisdom: have I recorded reusable strategies?
  FAIL: Reprioritize. Cut scope. Record what I've learned.
```

### 3.4 Why Maslow (and not just a checklist)

A checklist treats all items equally. Maslow encodes a priority ordering that
matches how real systems fail:

- A session with corrupted state (L1) cannot coordinate with siblings (L3)
- A system that can't detect stuck states (L2) will waste resources on L5
- Quality (L4) is meaningless if the system is working on the wrong goals (L5)
- Growth (L5) is impossible if the system can't honestly assess quality (L4)

The hierarchy also provides a natural escalation path: when higher layers fail,
drop down and ensure lower layers are intact before retrying.

**The self-motivation gradient:** Each layer embodies a progressively more
sophisticated form of self-awareness:

| Layer | Self-Awareness Form | Question |
|-------|--------------------|--------------------|
| L1 | Resource awareness | "Am I still alive?" |
| L2 | Failure awareness | "Am I stuck?" |
| L3 | Situational awareness | "Where am I?" |
| L4 | Quality awareness | "Am I doing well?" |
| L5 | Strategic awareness | "Am I becoming better?" |

This gradient is the path from a reactive process to a genuinely self-directed
agent. Each layer builds on the one below. A system that can answer all five
questions is, functionally, self-aware -- not through introspection, but through
external structures that create the equivalent.

### 3.5 The Wisdom Store

The wisdom store is the persistence layer for L5. It accumulates across runs,
making each run smarter than the last.

```
wisdom/
+-- patterns.jsonl       # Append-only: strategies, failure patterns, insights
+-- meta-goals.jsonl     # Self-proposed goals awaiting human review
+-- run-reflections/     # Per-run retrospective summaries
    +-- run-001.json     # "What I learned from this run"
    +-- run-002.json
```

**Pattern entry structure:**
```json
{
  "id": "pat-007",
  "discovered_at": "2026-02-10T...",
  "type": "failure_pattern | strategy | insight | capability_gap",
  "content": "Async code tasks fail on first attempt when worker doesn't
              read existing async patterns in the codebase first",
  "action": "Instruct workers to survey existing async patterns before
             implementing new async code",
  "applied_count": 0,
  "effectiveness": null
}
```

**The feedback loop:**
1. Task completes (pass or fail) -> reflection step extracts patterns
2. Pattern is written to wisdom store
3. On next run, boot sequence reads wisdom store
4. Relevant patterns are injected into task specs for workers
5. After applying a pattern, record whether it helped (effectiveness)
6. Patterns with high effectiveness get promoted to standard practice
7. Patterns that never help get pruned

**Meta-goal proposal:**
When the system notices a recurring problem it can't solve (e.g., "I keep
failing at database migration tasks"), it can propose a meta-goal: "Research
database migration best practices." The proposal goes into meta-goals.jsonl
with status "proposed". The human reviews and either approves (becomes a real
goal), modifies, or rejects.

Initially, all meta-goals require human approval. As trust builds, some
categories (e.g., "research X") could be auto-approved within a time budget.

---

## 4. Architecture

### 4.1 Process Topology

```
+-----------------------------------------------------------+
|  BASH WATCHDOG (ultra-thin, ~30 lines)                    |
|  - Watches orchestrator PID                               |
|  - If PID dies: restart with resume context               |
|  - Self-terminates when status file says "complete"       |
|  - Max restarts: 3                                        |
+---------------------------+-------------------------------+
                            | watches PID
                            v
+-----------------------------------------------------------+
|  ORCHESTRATOR SESSION (precious context, long-lived)      |
|  - Boots: sets up watchdog, negotiates with user          |
|  - Runs: decomposes goals, delegates, validates           |
|  - Writes: heartbeat + state to files                     |
|  - NEVER: reads code, writes code, debugs directly        |
|  - When context heavy: spawns self to continue            |
|  +---------------------------------------------------------+
|    +-- Worker (implement task A)  <- fresh, disposable    |
|    +-- Reviewer (validate task A) <- fresh, cold context  |
|    +-- Worker (implement task B)                          |
|    +-- Reviewer (validate task B)                         |
|    +-- ... (orchestrator-implementer-reviewer triangle)   |
+-----------------------------------------------------------+
```

**Why this topology:**
- The bash watchdog is deliberately dumb. It checks one thing: is the PID alive?
  This means it almost cannot fail itself.
- The orchestrator is the intelligent layer but is protected by the watchdog.
- Workers are disposable. They get clean context (context_depth: none) and
  return summaries. Their token cost is absorbed in their own sessions.
- Reviewers NEVER see worker reasoning. They evaluate output cold, like a test
  suite evaluates a binary.

### 4.2 The Boot Sequence

When the user runs `amplifier run --bundle self-driving "Build me X"`:

```
Phase 1: NEGOTIATE (human + system, interactive)
  The system reads the goal and proposes a full plan:
  - Task decomposition with dependencies
  - For each task: validation type (hard/medium/soft)
  - For soft tasks: proposed done_when criteria
  - Autonomy level (full auto / checkpoint at phases / supervised)
  - Time budget estimate
  - Model preferences (default or specific assignments)

  The system presents this as: "Here's what I plan to do. Here's how
  I'll know each piece is done. Here's when I'll check in with you.
  Anything you'd change?"

  The human adjusts as needed. Once agreed, everything is written
  to goals.json.

Phase 2: BOOTSTRAP (system, automatic)
  - Write watchdog.sh to disk (from bundle's scripts/ directory)
  - Start watchdog as background process (nohup/setsid)
  - Initialize state directory and files
  - Write first heartbeat
  - Confirm to user: "System is live. Watchdog PID: X. I'm starting."

Phase 3: EXECUTE (system, autonomous or checkpointed)
  For each task in priority order:
    1. Check Maslow layers (L1-L5) before starting
    2. Delegate to worker (context_depth: none, full task spec)
    3. Worker produces output
    4. Delegate to reviewer (fresh context, output-only, no worker reasoning)
    5. Reviewer produces verdict: pass | fail | needs_work
    6. If pass: commit (if code), update state, advance
    7. If fail: feed specific evidence back, retry (up to max iterations)
    8. If max iterations: escalate to user with full evidence
    9. Update state files after each task
    10. If checkpoint mode: pause at agreed points

Phase 4: COMPLETE
  - Write "complete" to status file (watchdog self-terminates)
  - Generate summary of all work done
  - Run reflection step (what went well, what was hard)
  - Present to user
```

### 4.3 State Management

All state is file-based. No databases. Fully inspectable, greppable, git-trackable.

```
{project}/self-driving-state/
+-- config.json          # Autonomy level, time budget, model prefs
+-- goals.json           # Goal tree: tasks, validation types, done_when
+-- orchestrator.json    # Heartbeat, current focus, token usage, context health
+-- watchdog.pid         # PID of bash watchdog
+-- log.jsonl            # Append-only coordination/decision log
+-- tasks/
|   +-- task-001.json    # Status, worker output, verdicts, iteration count
|   +-- task-002.json
|   +-- ...
+-- wisdom/              # (Future: operational wisdom library)
    +-- patterns.jsonl   # Accumulated strategies and lessons
```

**Design principles:**
- Single writer per file (no contention)
- Orchestrator writes orchestrator.json; workers write task-NNN.json
- The coordination log (log.jsonl) is append-only
- State files ARE the recovery mechanism: read them to resume after crash

### 4.4 Context Conservation

The orchestrator's survival depends on staying lean. These mechanisms enforce it:

**1. Delegation doctrine:** The orchestrator NEVER reads code, writes code,
runs tests, or debugs. All of this is delegated to workers with clean context.

**2. Token tracking hook:** A custom hook accumulates token usage per turn and
either injects it into context (like status-context does for git) or writes it
to orchestrator.json for the Maslow L1 check.

**3. Self-spawn on context pressure:** When token accumulation exceeds a
threshold, the orchestrator spawns itself as a sub-agent:
```
delegate(
    agent="self",
    instruction="Continue orchestration. Current state: {state_summary}",
    context_depth="all",
    context_scope="full"
)
```
The child returns a summary. The parent can then either continue (if the child's
work was bounded) or write a handoff file and terminate (letting the watchdog
restart a fresh session with the handoff).

**4. External monitoring:** The bash watchdog can check transcript file size and
write a "context_warning" flag to a file the orchestrator reads.

**5. Thin context files:** The orchestrator's bundle uses thin awareness pointers
(~25 lines each) that say "this capability exists, delegate to agent X." Heavy
documentation lives in agent context sinks, never in the orchestrator.

---

## 5. The Validation Framework

### 5.1 Core Principles

**Principle 1: Define "done" before starting.**
Every task gets concrete done_when criteria before work begins. For code tasks,
this is the test suite. For soft tasks, the orchestrator proposes criteria and
the user confirms during negotiation.

**Principle 2: Validate evidence, not vibes.**
Never ask "is this good enough?" Always ask "does this specific thing check out?"
Concrete questions get honest answers. Vague questions get sycophantic ones.

**Principle 3: One loop, typed evidence.**
The control flow is universal. The evidence collection is type-specific. The
verdict is always pass | fail | needs_work with concrete evidence.

### 5.2 Task Classification

Classification is based on what the output IS, not what the task description
says. The question: "what kind of evidence can this task produce?"

```
Does the task produce runnable artifacts?      -> Hard validation
Does it modify artifacts with a spec/contract? -> Medium validation
Everything else                                -> Soft validation
```

The user can override, but defaults are driven by output shape.

### 5.3 The Universal Validation Loop

```
while verdict != pass AND iteration < max_iterations:
    output = worker(task_spec, previous_feedback)
    verdict = reviewer(output, evidence_collector[task_type])
    iteration++

if iteration >= max_iterations:
    escalate_to_user(output, all_verdicts)
```

### 5.4 Evidence by Type

**Hard validation (code, runnable artifacts):**
```json
{
  "status": "pass",
  "evidence": [
    {"type": "test_run", "passed": 47, "failed": 0, "coverage": "89%"}
  ],
  "remaining_work": []
}
```

**Medium validation (code with spec, structured output):**
```json
{
  "status": "needs_work",
  "evidence": [
    {"type": "review", "issues_found": 2, "severity": ["minor", "minor"],
     "details": ["Missing error handling in edge case X",
                  "Variable naming unclear in function Y"]}
  ],
  "remaining_work": ["Add error handling for X", "Rename variables in Y"]
}
```

**Soft validation (research, writing, creative work):**
Two-gate system:

Gate 1 -- Structural check (fast, cheap):
- All required sections present?
- Minimum depth per section (not one-liners)?
- Claims have supporting evidence/sources?
- Addresses all requirements from done_when?

Gate 2 -- Antagonistic spot-check (slower, targeted):
- Pick 2-3 specific claims or sections
- Probe them with concrete questions
- "You claim X. What's the evidence?"
- "Section 3 is vague. Provide specifics."

```json
{
  "status": "needs_work",
  "evidence": [
    {"type": "structural_check", "criteria_met": "5/6",
     "missing": ["Recommendation section lacks tradeoff analysis"]},
    {"type": "spot_check", "probes": 3, "issues": 1,
     "details": ["Claim about competitor X pricing is unsubstantiated"]}
  ],
  "remaining_work": ["Add tradeoff analysis", "Verify competitor X pricing"]
}
```

### 5.5 Preventing Mediocrity

Mediocrity happens when "done" is undefined. A programmer without tests ships
when it "feels done." A programmer with tests ships when tests pass. The test
suite IS the ambition level.

For soft tasks, the done_when specification IS the test suite. If the user
defines weak criteria, they get weak output. That's correct behavior -- the
system's job is to meet the spec, not to have taste.

**Where does ambition come from?** The orchestrator's planning phase proposes
done_when criteria to the user. The orchestrator can suggest ambitious criteria;
the user can accept, modify, or simplify. Once agreed, they're the spec.

### 5.6 Multi-Model Strategy

For v1: Same model, different role. The real value of antagonistic review is
ROLE SEPARATION, not model diversity. The critical element is FRESH CONTEXT --
the reviewer must not see the worker's chain-of-thought.

**Upgrade path (design now, implement later):**
- Worker and reviewer are pluggable slots with configurable providers
- Cross-model review becomes valuable when a specific model is systematically
  weak in a domain
- Cheaper models for bulk/routine work, expensive models for review
- Second opinion from a different provider when a task is stuck

```yaml
worker:
  provider: ${default}
  context: full_task_spec

reviewer:
  provider: ${default}  # Same today. Different model tomorrow.
  context: output_only   # NEVER sees worker reasoning
  role: adversarial
```

### 5.7 Max Iterations and Escalation

| Task Type | Max Iterations | Rationale |
|-----------|---------------|-----------|
| Hard | 5 | Tests are cheap to run; real bugs need multiple passes |
| Medium | 3 | Review cycles have diminishing returns |
| Soft | 3 | If it's not right in 3 tries, human needs to clarify |

When max iterations are reached:
1. Present output + all evidence from all iterations to user
2. User can: accept as-is, provide guidance and retry, increase iteration cap,
   or abandon the task and move on

---

## 6. The Orchestrator's Character

The orchestrator is the "personality" of the self-driving system. Its behavior is defined by
context files in the bundle. Key traits:

### 6.1 Pure Delegation

The orchestrator NEVER does implementation work. It:
- Reads state files (via tool-session-state)
- Delegates work to specialist agents
- Synthesizes results and makes coordination decisions
- Writes heartbeats and state updates
- Runs Maslow layer checks

It does NOT:
- Read source code files
- Write or edit code
- Run tests directly
- Debug errors
- Hold implementation details in its context

### 6.2 Conservative with Context

The orchestrator treats its context window as a non-renewable resource.
Every file read, every long response from a sub-agent, every unnecessary detail
consumes tokens that never come back.

Short messages. Summaries only. State in files, not in memory.

### 6.3 Honest About Uncertainty

When the orchestrator doesn't know something, it says so. When a task is
struggling, it escalates rather than flailing. When it detects its own confusion,
it re-reads state files to ground itself.

"When in doubt, read the state files" is the equivalent of the overnight build's
"when in doubt, run the test suite."

### 6.4 The Negotiation Style

The boot conversation with the user is collaborative, not interrogative. The
system proposes a plan and the human tweaks it:

```
"Here's what I understand you want: [goal summary]

I'd break this into [N] tasks:
1. [task] -- I can validate this by [method]
2. [task] -- For this, I'd check [criteria]. Sound right?
3. [task] -- This is more open-ended. I'd consider it done when [proposed criteria].
   Want to adjust?

I'd estimate [time] for the full run. I can work fully autonomously,
or check in with you after each phase. What fits your situation?

Anything you'd change about this plan?"
```

---

## 7. Bundle Structure

```
amplifier-bundle-self-driving/
+-- bundle.md                        # Thin root bundle
+-- behaviors/
|   +-- metacognition.yaml           # L1: heartbeat, token tracking, state tools
|   +-- coordination.yaml            # L3: shared state, sibling awareness
|   +-- validation.yaml              # L4: validation framework, review agents
+-- agents/
|   +-- task-decomposer.md           # Breaks goals into tasks with validation types
|   +-- worker.md                    # Implementation specialist
|   +-- reviewer.md                  # Antagonistic reviewer (output-only context)
|   +-- state-analyst.md             # Reads state files, diagnoses health
+-- context/
|   +-- boot-sequence.md             # The negotiation and bootstrap instructions
|   +-- orchestration-doctrine.md    # The Maslow checks, delegation rules
|   +-- validation-framework.md      # How to validate each task type
+-- modules/
|   +-- tool-session-state/          # Read/write session state files
|   +-- hooks-heartbeat/             # Auto-write heartbeat on turn events
|   +-- hooks-token-tracker/         # Accumulate token usage per turn
+-- scripts/
|   +-- watchdog.sh                  # Ultra-thin PID watcher
+-- docs/
    +-- DESIGN.md                    # This file (referenced, not @-mentioned)
```

The root bundle.md is thin (~15 lines of YAML). It composes:
- amplifier-foundation (base tools, delegation, sessions)
- self-driving:behaviors/metacognition (L1 survival layer)
- self-driving:behaviors/validation (L4 quality layer)

The orchestrator's context gets thin awareness pointers (~25 lines each) that
say "this capability exists, delegate to agent X." Heavy documentation lives
in agent context sinks only.

---

## 8. Open Questions

### 8.1 Naming
"Self-driving" was chosen as the name for this system, capturing
self-direction and autonomy in a clear, unpretentious way.

### 8.2 Multi-Session Coordination (L3)
The current design has one orchestrator. True multi-session coordination
(multiple orchestrators working on related goals) is deferred to v2. The
state file architecture supports it (each session writes its own file, reads
siblings'), but the coordination protocol needs design work.

### 8.3 Self-Motivation Protocol (L6)
How does the system propose new goals? What's the approval workflow? How much
autonomy should it have in modifying its own goal registry? This needs careful
design -- too much autonomy risks drift; too little defeats the purpose.

### 8.4 Token Threshold for Self-Spawn
What's the right threshold for "context is getting heavy, spawn self to
continue"? This likely needs empirical tuning. Starting point: track cumulative
tokens per turn; if approaching 60% of model context window, start considering
handoff.

### 8.5 Watchdog Restart Context
When the watchdog restarts the orchestrator, how much context does the new
session get? The overnight build pattern writes a RESUME.md with current state
and diagnosis. The self-driving orchestrator should do the same, but the format and content of the
resume context needs specification.

### 8.6 Cost Management
Each task involves at minimum 2 LLM calls (worker + reviewer), potentially
more with retries. For large goal trees, costs can add up. Should there be a
cost budget in addition to the time budget? The token tracking hook makes this
feasible.

---

## 9. Prior Art and Influences

| Source | What We Took |
|--------|-------------|
| amplifier-distro overnight build | Orchestrator-implementer-verifier triangle; "precious context" doctrine; file-based state as insurance; time budgets; "don't get stuck" rule |
| amplifier-distro overnight-supervisor.sh | External watchdog pattern; 10-metric health check; kill-diagnose-resume recovery; MAX_RESTARTS safety |
| amplifier-distro self-improving loop | Observe-Diagnose-Act-Verify; friction detection; "let the loop tell you what to build next" |
| ramparte/amplifier-toolkit looper | Supervised work loop; confidence-scored evaluation; user input injection via file; configurable checkpoints |
| ramparte/project-orchestrator | Phase-based management; quality gates; .longbuilder/state/ persistence; 6 session patterns; validation-architect antagonistic review |
| bkrabach/superpowers | Triple review (implement -> spec review -> code quality); subagent-driven development |
| bkrabach/attractor | DOT graph pipeline; step-level checkpointing and retry; structured outcome reporting |
| bkrabach/amplifier-hive-slack | Multi-instance agent coordination; mid-execution steering; systemd service for persistence |
| Amplifier foundation | Context sink pattern; thin bundle philosophy; delegation-as-primary-mode; behavior composition |
| Amplifier kernel | Mechanism-not-policy; hooks for observability; spawn for delegation; events for monitoring |

---

## 10. Implementation Roadmap

### Phase 1: Foundation (L1 Survival)
Build the bare minimum for a self-aware, state-persisting orchestrator:
- tool-session-state module (read/write state files)
- hooks-heartbeat module (auto-write heartbeat on turn events)
- hooks-token-tracker module (accumulate token usage)
- watchdog.sh script
- Boot sequence context file
- Orchestration doctrine context file

**Validation:** Can the orchestrator run for 2+ hours, maintain heartbeat, and
recover from a simulated crash via watchdog restart?

### Phase 2: Validation Framework (L4 Quality)
Build the typed validation system:
- Reviewer agent (adversarial, output-only context)
- Task decomposer agent (breaks goals into tasks with validation types)
- The universal validation loop
- done_when criteria negotiation

**Validation:** Can the system complete a multi-task goal with mixed validation
types (some code, some research) and produce evidence-backed verdicts?

### Phase 3: The Full Loop
Integrate everything:
- Complete boot sequence (negotiate -> bootstrap -> execute -> complete)
- Maslow layer checks before each task
- Escalation paths (stuck -> move on, max iterations -> user)
- State file recovery (crash mid-task, resume correctly)

**Validation:** Can the system run an overnight build equivalent with mixed
task types, recover from a crash, and produce a coherent summary?

### Phase 4: Self-Motivation (L6, aspirational)
- Reflection step after task completion
- Operational wisdom store
- Self-proposed goals with human review
- Pattern recognition across sessions

**Validation:** Does the system's operational wisdom actually improve its
performance on subsequent runs? (This is the hard one.)
