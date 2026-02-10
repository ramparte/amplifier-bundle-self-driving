# Validation Framework

This file defines how the self-driving orchestrator validates work. Every task, regardless of type,
goes through the same control flow. The evidence collection is type-specific.
The verdict is always concrete.

---

## Core Principle

**Never ask "is this good enough?" Always ask "does this specific thing check out?"**

Vague questions get sycophantic answers. Concrete questions get honest ones.
The validation framework exists to turn every assessment into a series of
concrete, answerable questions.

---

## Task Classification

Classification is based on what the output IS, not what the task description
says. The question: "what kind of evidence can this task produce?"

### Hard Validation

**Applies when:** The task produces runnable artifacts -- code with tests,
scripts with expected output, configurations with verifiable behavior.

**Evidence:** Run the thing. Did it pass?

```
- Run the test suite: X passed, Y failed
- Run the script: output matches expected
- Build the project: compiled without errors
- Deploy the service: health check responds 200
```

**done_when** is typically: "all tests pass" or "build succeeds" or similar.
The evidence is binary and machine-checkable.

### Medium Validation

**Applies when:** The task modifies artifacts with a spec or contract -- code
changes that should follow patterns, refactors that should preserve behavior,
integrations that should match an API contract.

**Evidence:** Structured review by a fresh agent that checks specific properties.

```
- API contract: all endpoints match spec
- Refactor: no behavioral changes (existing tests still pass)
- Pattern compliance: follows established conventions
- Error handling: all error paths covered
```

**done_when** includes both hard criteria (tests pass) AND review criteria
(reviewer confirms pattern compliance).

### Soft Validation

**Applies when:** The task produces non-runnable output -- research, writing,
design documents, plans, recommendations.

**Evidence:** Two-gate structural + antagonistic spot-check.

```
Gate 1 (structural):
- All required sections present?
- Minimum depth per section (not one-liners)?
- Claims have supporting evidence/sources?
- Addresses all requirements from done_when?

Gate 2 (antagonistic):
- Pick 2-3 specific claims or sections
- Probe with concrete questions
- "You claim X. What's the evidence?"
- "Section 3 says Y. Is that consistent with Z?"
```

**done_when** is the criteria negotiated during boot (the orchestrator proposes,
the user confirms). These criteria ARE the test suite for soft tasks.

---

## The Universal Validation Loop

Every task, every type, same control flow:

```
task.iteration = 0

while task.iteration < task.max_iterations:
    # Step 1: Work
    worker_output = delegate_to_worker(task, previous_feedback)

    # Step 2: Collect evidence (type-specific)
    evidence = collect_evidence(task, worker_output)

    # Step 3: Render verdict
    verdict = delegate_to_reviewer(task, worker_output, evidence)

    # Step 4: Act
    if verdict.status == "pass":
        return verdict  # Done
    
    task.iteration += 1
    previous_feedback = verdict.evidence  # Feed back to worker

# Max iterations reached
return escalate(task, all_verdicts)
```

### Max Iterations by Type

| Type | Max Iterations | Rationale |
|------|---------------|-----------|
| Hard | 5 | Tests are cheap to run; real bugs need multiple passes |
| Medium | 3 | Review cycles have diminishing returns fast |
| Soft | 3 | If unclear after 3 tries, the criteria need human input |

These are defaults. The user can override during negotiation.

---

## Evidence Collection

### For Hard Tasks

The orchestrator (or a worker) runs the verification command and captures
the output:

```json
{
  "type": "test_run",
  "command": "pytest tests/ -x",
  "passed": 47,
  "failed": 0,
  "errors": 0,
  "coverage": "89%",
  "output_summary": "All 47 tests passed in 3.2s"
}
```

If the task's done_when specifies additional checks (e.g., "no type errors"),
run those too:

```json
{
  "type": "type_check",
  "command": "pyright src/",
  "errors": 0,
  "warnings": 2,
  "output_summary": "0 errors, 2 warnings (both are known)"
}
```

Hard evidence is collected BEFORE the reviewer sees anything. The reviewer
gets the evidence as input and confirms the interpretation.

### For Medium Tasks

Evidence combines hard checks (if available) with structured review:

```json
{
  "hard_evidence": [
    {"type": "test_run", "passed": 47, "failed": 0}
  ],
  "review_evidence": [
    {
      "type": "pattern_check",
      "criterion": "Follows existing async patterns",
      "finding": "Uses callback style instead of async/await",
      "severity": "major"
    },
    {
      "type": "contract_check",
      "criterion": "API matches specification",
      "finding": "All endpoints match. Response types correct.",
      "severity": "none"
    }
  ]
}
```

### For Soft Tasks

Evidence comes from the two-gate system:

```json
{
  "gate_1_structural": {
    "criteria_total": 6,
    "criteria_met": 5,
    "missing": ["Recommendation section lacks tradeoff analysis"],
    "pass": false
  },
  "gate_2_antagonistic": {
    "probes_count": 3,
    "probes": [
      {
        "target": "Claim that approach A is 3x faster",
        "question": "What benchmark supports the 3x claim?",
        "finding": "No benchmark cited. Claim appears unsubstantiated.",
        "severity": "major"
      },
      {
        "target": "Section on security implications",
        "question": "Are the listed risks comprehensive?",
        "finding": "Covers main risks. Missing SQL injection consideration.",
        "severity": "minor"
      }
    ],
    "pass": false
  }
}
```

---

## The Verdict

Every verdict has the same shape, regardless of task type:

```json
{
  "status": "pass | fail | needs_work",
  "evidence": [...],
  "remaining_work": [
    "Specific thing that needs to change",
    "Another specific thing"
  ],
  "confidence_notes": "Optional: any concerns about the verdict itself"
}
```

**Status meanings:**
- `pass` -- The done_when criteria are met. Evidence supports it.
- `needs_work` -- Partially done. Specific remaining work identified.
- `fail` -- Fundamentally wrong approach. Needs rethinking, not patching.

**The remaining_work field is critical.** When feeding back to a worker for
retry, the remaining_work items become the worker's new task spec. They must
be specific enough that a fresh worker (no prior context) can act on them.

Bad: "Improve the error handling"
Good: "Add try/except around the database call in save_user() that catches
ConnectionError and returns a 503 response"

---

## The Reviewer Agent

The reviewer is a separate agent with these properties:

### Fresh Context (Mandatory)

The reviewer NEVER sees:
- The worker's chain-of-thought
- The orchestrator's reasoning
- Previous review history (unless explicitly provided for iteration tracking)

The reviewer ONLY sees:
- The task description and done_when criteria
- The worker's output (code, document, artifact)
- Evidence collected (test results, structural checks)

**Why:** A reviewer who sees the worker's reasoning will be biased toward
agreement. The reviewer's job is to evaluate the OUTPUT, not the PROCESS.

### Adversarial Stance

The reviewer's prompt instructs it to look for problems, not to confirm quality.
It should:

- Assume the work has bugs until proven otherwise
- Check edge cases and error paths
- Question claims that lack evidence
- Flag anything that "seems right" but isn't verified
- Be specific about what's wrong (not "could be better" but "line 42 doesn't
  handle the null case")

### Reviewer Prompt Template

```
You are reviewing work for quality and correctness. Your job is to find
problems, not to confirm quality.

TASK: [description]
DONE WHEN: [criteria]

WORKER OUTPUT:
[the artifact being reviewed]

EVIDENCE COLLECTED:
[test results, structural checks, etc.]

Your job:
1. Check each done_when criterion against the output
2. For each criterion, state whether it's met with specific evidence
3. Check for problems the criteria don't cover (edge cases, security, etc.)
4. Produce a verdict: pass, needs_work, or fail

If you find issues, be SPECIFIC about what needs to change. "Improve X" is
not helpful. "In function Y, add handling for case Z" is.

Verdict format:
{
  "status": "pass | needs_work | fail",
  "evidence": [...],
  "remaining_work": [...]
}
```

---

## Escalation

When max iterations are reached without a pass verdict, escalate:

### To User (if available)

Present:
1. The task description and done_when criteria
2. The best worker output so far
3. All verdict evidence across iterations
4. A summary: "This task has been attempted [N] times. The reviewer
   consistently finds [issue pattern]. I believe the problem is [assessment].
   Options: (a) provide guidance and I'll retry, (b) increase iteration cap,
   (c) accept current output, (d) skip this task."

### Skip and Continue (if full_auto)

If autonomy is full_auto:
1. Mark the task as "stuck" with all evidence
2. Log the escalation
3. Continue to the next task
4. Include the stuck task in the completion summary

The user reviews stuck tasks at the end of the run.

---

## Preventing Mediocrity

The validation framework prevents mediocrity through three mechanisms:

### 1. Criteria Are Defined Before Work Starts

A worker without criteria drifts to "good enough." A worker with criteria
either meets them or doesn't. The criteria ARE the quality bar.

### 2. The Reviewer Is Adversarial

A friendly reviewer rubber-stamps. An adversarial reviewer finds problems.
The reviewer's prompt explicitly instructs it to look for issues.

### 3. Evidence Is Concrete

"Looks good" is not a verdict. "47 tests passed, 0 failed, coverage 89%,
reviewer found no issues in error handling paths" is a verdict. Concrete
evidence can't be faked.

**Where does ambition come from?** The orchestrator's planning phase proposes
done_when criteria during negotiation. The orchestrator SHOULD propose
ambitious criteria -- the user can always simplify. But once agreed, the
criteria are the spec. The system's job is to meet them honestly, not to
have taste about what "good enough" means.

---

## Multi-Model Review (Optional, Configurable)

By default, workers and reviewers use the same model. But the architecture
supports configuring different models:

```json
{
  "model_config": {
    "worker": "anthropic/claude-sonnet",
    "reviewer": "openai/gpt-4o"
  }
}
```

**When cross-model review helps:**
- When a worker model has known blind spots in a domain
- When you want genuinely independent assessment
- When a task has been stuck and same-model review isn't finding the issue

**When it doesn't help:**
- For routine tasks where role separation is sufficient
- When the cost of a second model isn't justified by the task's importance
- When the models have similar blind spots

The orchestrator can switch to cross-model review mid-run if it detects
the reviewer is consistently rubber-stamping (L4 quality check).

---

## Integration with the Wisdom Store

After each task (pass or fail), the orchestrator runs a brief reflection:

1. **What happened?** Pass on first try? Needed retries? Got stuck?
2. **Was there a pattern?** Same kind of failure as a previous task?
3. **Did wisdom help?** Were patterns from the wisdom store applied? Effective?
4. **New pattern?** Is there something worth recording for future runs?

If a new pattern is identified, write it to `wisdom/patterns.jsonl`:

```json
{
  "id": "pat-NNN",
  "discovered_at": "ISO timestamp",
  "type": "failure_pattern",
  "content": "Workers consistently miss error handling in async database calls",
  "action": "Add explicit instruction: 'Include error handling for all async DB operations'",
  "source_task": "task-003",
  "source_run": "run-001",
  "applied_count": 0,
  "effectiveness": null
}
```

On subsequent runs, the boot sequence reads the wisdom store and injects
relevant patterns into task specs. After applying a pattern, the orchestrator
records whether it helped. Patterns that consistently help get promoted.
Patterns that never help get marked as ineffective (not deleted -- the record
is useful).
