# System Architecture: Autonomous Self-Healing PR-Patching Agent
### Progressive Evolution from Minor MVP to Production Major Capstone

---

## 1. High-Level System Overview

The **Autonomous Self-Healing PR-Patching Agent** is a deterministic, multi-provider engineering system that detects failing tests or pull-request bugs, isolates the codebase in an ephemeral sandbox, slices exact broken functions via AST/tracebacks, routes repair attempts across **Liquid AI (`LFM`)**, **Gemini**, **OpenRouter**, and **OpenAI**, halts immediately on test regressions, and opens verified GitHub Pull Requests.

```text
==================================================================================================
                                    PRODUCTION MAJOR ARCHITECTURE
==================================================================================================

  [GitHub PR / Failing Repo]
              │
              ▼
┌──────────────────────────┐      ┌────────────────────────────────────────────────────────────┐
│  PHASE 1: HARNESS CORE   │      │               PHASE 2: CONTEXT & INFERENCE                 │
│  • Scratch / Docker Box  │─────►│  • Traceback Parser -> AST Function Slicer (<2,500 tokens) │
│  • Baseline pytest Run   │      │  • Tiered Router: Liquid LFM (Local) -> Gemini -> OpenAI   │
│  • CLOSER / WORSE Scorer │      │  • Pydantic JSON Patch Contract + ruff Syntax Gate         │
└──────────────────────────┘      └─────────────────────────────┬──────────────────────────────┘
              ▲                                                 │
              │ (Retry if CLOSER / Halt if WORSE)               ▼
┌──────────────────────────┐      ┌────────────────────────────────────────────────────────────┐
│  PHASE 4: EVALS & OPS    │      │               PHASE 3: PROTOCOL & DELIVERY                 │
│  • traces.jsonl Logger   │◄─────│  • FastMCP Server Wrapper (IDE / CLI / Webhook Ready)      │
│  • 25-Task CI Benchmark  │      │  • Atomic Git Branch Commit + GitHub Auto-PR Creation      │
│  • Pass@1 & Cost Metrics │      │  • Notion Audit & Telemetry Sync                           │
└──────────────────────────┘      └────────────────────────────────────────────────────────────┘
```

---

## 2. Progressive Architecture Breakdown (Minor → Major)

### Phase 1: Minor Project Foundation (Single-File Self-Healing Loop)
**Scope:** Local prototype proving safe sandbox execution and deterministic early stopping.

#### Architecture Flow
```text
[Local Repo] ──► [Temp Scratch Copy] ──► [pytest] ──► [Single LLM Call] ──► [Patch & Re-Test]
                                                                                   │
                                                        ┌──────────────────────────┴────────────┐
                                                        ▼                          ▼            ▼
                                                  [PASS: Return]           [CLOSER: Retry]  [WORSE: Halt]
```

#### Core Components
1. **Isolated Scratch Sandbox (`core/sandbox.py`):** Copies target repository into `/tmp` ignoring `.git`, `.venv`, and `__pycache__` so host files remain untouched.
2. **Baseline & Progress Scorer (`core/test_scorer.py`):** Parses `pytest` exit codes and `passed`/`failed`/`error` counts to classify every attempt into one of three deterministic states:
   * **`PASS`:** `returncode == 0` and `0` failures.
   * **`CLOSER`:** Total failure count decreased or passing test count increased.
   * **`WORSE`:** Failure count increased or a new `SyntaxError`/`ImportError` appeared (triggers immediate circuit breaker).
3. **Bounded State Machine (`agent/self_healing_loop.py`):** Enforces a hard `max_attempts = 3` cap to prevent infinite token burn.

---

### Phase 2: Intermediate Engineering Upgrade (Context & Multi-Provider Inference)
**Scope:** Eliminates context bloat, slashes token spend, and removes single-provider lock-in.

#### Architecture Flow
```text
[pytest Traceback] ──► [AST & Line Slicer] ──► [Tier 1: Liquid LFM (Local/Edge)]
                                                        │ (If CLOSER / Unresolved)
                                                        ▼
                                               [Tier 2: Gemini Pro / OpenAI / OpenRouter]
                                                        │
                                                        ▼
                                               [Pydantic JSON Schema] ──► [ruff Syntax Gate]
```

#### Core Components
1. **Traceback-to-AST Context Slicer (`core/context_slicer.py`):**
   * Extracts exact `file.py:line` references from `pytest` stack traces.
   * Slices only the broken function, its surrounding 30-line window, and the failing test case—capping input context under `~2,500 tokens`.
2. **Tiered Multi-Provider Router (`core/provider_router.py`):**
   * **Tier 1 (Attempt 1 — Fast & Low-Cost):** Routes initial repair to **Liquid AI (`LFM` via Ollama local or OpenRouter)** or **Gemini Flash** for sub-second resolution of syntax/logic bugs.
   * **Tier 2 (Attempt 2+ — Deep Reasoning Escalation):** Escalates only partially solved (`CLOSER`) bugs to **OpenAI (`gpt-4o`)**, **Gemini Pro**, or **OpenRouter (`deepseek-r1`)** with automatic `429` rate-limit failover.
3. **Constrained Output & Pre-Test Linter Gate:**
   * Enforces strict Pydantic JSON output (`reasoning`, `file_path`, `old_code`, `new_code`) with `max_tokens=450`.
   * Runs `ruff check` (`<50ms`) immediately after patching to reject invalid syntax before incurring a full `pytest` run.

---

### Phase 3: Production Integration Layer (MCP Server & Automated GitHub Delivery)
**Scope:** Transforms the local CLI script into an interoperable production developer tool.

> **Status, 2026-12-21: the MCP line is dropped by her decision.** The repair agent is not
> MCP-based. It is an LLM with four tools called directly (`list_files`, `read_file`,
> `run_tests`, `propose_patch`), and `mcp_server.py` stays the PR-review server only. Read
> this phase as the PR-review server plus the direct-tool agent; the rest of it, the branch
> and PR publisher and the Notion sync, is still planned.

#### Architecture Flow
```text
[Trigger: CLI / Cursor IDE / GitHub Webhook]
                    │
                    ▼
          [FastMCP Server Layer]
                    │
        ┌───────────┴───────────┐
        ▼                       ▼
[PR Reviewer Tools]     [Self-Healing Patch Engine]
 • get_github_pr_diff    • solve_repo_bug()
 • inspect_code_slice    • verify_workspace_tests()
        │                       │
        └───────────┬───────────┘
                    ▼
       [GitHub PR API + Notion Audit Log]
```

#### Core Components
1. **Model Context Protocol (`server/mcp_server.py`):** Exposes both PR review tools (`get_github_pr_diff`, `get_pr_file_content`) and autonomous repair tools (`solve_repo_bug`) over `stdio` so any MCP-compatible host (Cursor, VS Code, Claude Desktop, or custom CLI) can invoke the agent.
2. **Atomic Git Branch & PR Publisher (`server/tools/patch_tools.py`):**
   * Upon `PASS` verification, automatically creates a fix branch (`fix/issue-<id>`), commits the verified patch, pushes via `GITHUB_TOKEN`, and opens a Pull Request with the `pytest` verification log attached.
3. **Notion Telemetry & Audit Sync (`server/tools/notion_tools.py`):** Appends structured run summaries (root cause, files modified, provider path, and verification status) to a central engineering log.

---

### Phase 4: Flagship Major Capstone Layer (Docker Isolation, Observability & CI Evals)
**Scope:** Enterprise-grade security, full telemetry, and quantitative proof of reliability.

#### Architecture Flow
```text
[evals/dataset/ (25 Cases)] ──► [evals/run_evals.py] ──► [Docker Isolated Runner]
                                                                 │
                                                                 ▼
[README Benchmark Table] ◄── [evals/metrics.py] ◄── [logs/traces.jsonl Telemetry]
```

#### Core Components
1. **Containerized Execution Sandbox:** Upgrades `shutil.copytree` to ephemeral **Docker containers** (`--network=none`, `--memory=512m`, `--cpus=1.0`, `60s` timeout) to safely execute untrusted repository code.
2. **Structured Observability (`core/telemetry.py`):** Emits JSONL execution traces per attempt (`trace_id`, `attempt`, `provider`, `model`, `ttft_ms`, `input_tokens`, `output_tokens`, `cost_usd`, `verdict`).
3. **Automated Evaluation Benchmark (`evals/run_evals.py`):**
   * Evaluates the agent across **25 curated test cases** (18 real buggy commits across varying complexity + 7 unsolvable/trap repositories).
   * Computes and publishes four core engineering KPIs:
     * **Pass@1 & Pass@3 Resolution Rate:** Percentage of solvable bugs fixed cleanly.
     * **Early-Stop Regression Precision:** Percentage of worsening patches caught at Step 10 (`WORSE`) with zero wasted retries.
     * **Edge/Local Offload Rate:** Percentage of bugs resolved on Attempt 1 by **Liquid AI (`LFM`)** without calling paid frontier APIs.
     * **Mean Latency & Cost per Resolved Issue.**

---

## 3. Summary Comparison: Minor vs. Major Milestones

| Milestone | Key Capabilities Delivered | Engineering Signals Demonstrated |
| :--- | :--- | :--- |
| **Phase 1 (Minor)** | Scratch copy, `pytest` runner, single LLM patch loop, `CLOSER/WORSE` early exit. | Basic agent loop design & deterministic state control. |
| **Phase 2 (Intermediate)** | AST traceback slicing, **Liquid LFM + Gemini + OpenRouter + OpenAI** routing, Pydantic JSON contracts, `ruff` gate. | Context engineering, token optimization & multi-provider inference resilience. |
| **Phase 3 (Advanced)** | FastMCP server integration, automated GitHub PR creation, Notion audit sync. | Protocol interoperability & end-to-end developer workflow automation. |
| **Phase 4 (Major Capstone)** | `--network=none` Docker sandbox, `traces.jsonl` observability, 25-case CI eval benchmark suite. | Production security, empirical evaluation & AI systems engineering rigor. |
