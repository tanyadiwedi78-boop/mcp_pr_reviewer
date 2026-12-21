### Github PR(PULL REQUEST) Reviewer & Notion Sync MCP Server

# PR Reviewer MCP Server

An [MCP (Model Context Protocol)](https://modelcontextprotocol.io) server that lets an AI assistant such as Claude **review GitHub pull requests** and **save the review to Notion**.

You give the assistant a PR link or a repo and PR number. It fetches the diff through this server, writes a review (bugs, code quality, suggestions), and stores the summary in a Notion page.

Build as a [Anthropic Academy MCP Course](https://academy.claude.com/couses/introduction-to-model-context-protocol),applying MCP tools to automate Github PR review and save it to Notion page.

---

## What It Does

1. **Fetches a PR diff** from GitHub using the GitHub API.
2. **Lets the AI review the code** (the review is written by the AI model, not by the server).
3. **Saves the review summary** to a Notion page so it is kept in one place.

The server only provides tools. The reasoning and review writing is done by the connected AI assistant.

---

## Architecture

```mermaid
flowchart LR
    U[User] -->|PR link or repo + PR number| C[Claude]
    C -->|get_github_pr_diff| S[PR Reviewer MCP Server]
    S -->|GitHub REST API| G[GitHub]
    G -->|raw diff| S
    S -->|diff| C
    C -->|writes review| C
    C -->|save_to_notion| S
    S -->|append block| N[Notion Page]
```

Flow:

1. The user asks Claude to review a PR.
2. Claude calls `get_github_pr_diff` and receives the raw diff.
3. Claude writes the review summary.
4. Claude calls `save_to_notion` with the summary.

---

## Tools

### `get_github_pr_diff`

Fetches the raw diff of a specific GitHub pull request.

| Parameter | Type | Description |
|-----------|------|-------------|
| `owner` | string | GitHub username or organization that owns the repo |
| `repo` | string | Repository name |
| `pull_number` | integer | Pull request number |

**Returns:** the raw diff text of the PR.

### `save_to_notion`

Appends the review summary as a block to the configured Notion page.

| Parameter | Type | Description |
|-----------|------|-------------|
| `review_summary` | string | The review text to save |

**Returns:** a confirmation that the block was added.

> The Notion page is set once through configuration. It is not passed as a tool parameter.

---

## Tech Stack

- **Protocol:** Model Context Protocol (MCP)
- **Language:** Python
- **GitHub access:** GitHub REST API (pull request diff)
- **Notion access:** Notion API (append block children)

---

## Project Structure

Adjust this to match your repository.

```
pr-reviewer-mcp/
├── server.py          # MCP server and tool definitions
├── requirements.txt   # Dependencies
├── .env.example       # Template for environment variables
├── .gitignore
└── README.md
```

---

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
```

### 2. Create a virtual environment

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set up environment variables

```bash
cp .env.example .env
```

Fill in the values (see below).

---

## Configuration

| Variable | Description |
|----------|-------------|
| `GITHUB_TOKEN` | GitHub personal access token used to read PR diffs |
| `NOTION_TOKEN` | Notion integration token |
| `NOTION_PAGE_ID` | ID of the Notion page where reviews are appended |

> Use the variable names your code actually reads. Update this table if they differ.

### Getting the GitHub token

1. Go to **GitHub → Settings → Developer settings → Personal access tokens**.
2. Create a token with read access to the repositories you want to review (`repo` scope for private repos, `public_repo` for public ones).
3. Paste it into `GITHUB_TOKEN`.

### Getting the Notion token and page ID

1. Create an integration at [notion.so/my-integrations](https://www.notion.so/my-integrations) and copy its token.
2. Open the target Notion page, click **Share**, and invite your integration so it can write to the page.
3. Copy the page ID from the page URL and paste it into `NOTION_PAGE_ID`.

> **Security:** Never commit your real `.env` file or tokens.

---

## Connect to Claude

Add the server to your MCP client configuration. Example for Claude Desktop:

```json
{
  "mcpServers": {
    "pr-reviewer": {
      "command": "python",
      "args": ["/absolute/path/to/server.py"],
      "env": {
        "GITHUB_TOKEN": "your_github_token",
        "NOTION_TOKEN": "your_notion_token",
        "NOTION_PAGE_ID": "your_notion_page_id"
      }
    }
  }
}
```

Restart the client. The `pr-reviewer` connector and its two tools should now appear.

---

## Usage Examples

Ask Claude:

- "Review PR #1 in `owner/repo`."
- "Fetch the diff for PR 12 of `owner/repo`, review it for bugs, and save the summary to Notion."
- "Check this PR for code quality issues: `https://github.com/owner/repo/pull/3`"

---

## BUILT UNDER THE GUIDANCE OF:
[ANTHROPIC ACADEMY-MCP Course](https://academy.claude.com/courses/introduction-to-model-context-protocol)

---


---

## Repair agent (`repair_agent/`)

A bounded repair loop that takes one failing test, writes a hypothesis before touching anything, replaces one whole function, proves the change by re-running the tests, and stops for a human before the patch is kept. The model is an LLM with four tools, called directly: no MCP, no router. It follows `architecture.md`, Phase 1 and the parts of Phase 2 that do not need a router.

Fifteen files, one job each:

| file | job |
|------|-----|
| `workspace.py` | copies the project to a scratch directory, keeps every path inside it |
| `runner.py` | runs pytest, parses the counts, spots a syntax or import break |
| `scorer.py` | decides PASS, CLOSER or WORSE for one attempt |
| `slicer.py` | turns a traceback into the one function that failed plus about thirty lines |
| `patch.py` | finds a function with `ast` and replaces it whole, refusing anything else |
| `model.py` | the tool-call contract, the scripted model, and the model the loop calls |
| `client.py` | the one place that talks to a provider: OpenRouter, Groq, or a local server |
| `guardrails.py` | the ceilings and the refusals |
| `loop.py` | the loop itself |
| `cli.py` | the way in |
| `prompt.py` | the one prompt, with the four tool shapes in it |
| `tools.py` | the four tools the model may call |
| `session.py` | one file per run, written as it happens |
| `trace.py` | the four places the loop writes itself down |
| `chat.py` | questions about a finished run, answered from its file |
| `memory.py` | what the harness proved on this repo, kept between runs |

### Four tools, called directly

The model never edits anything itself. Each turn it returns one JSON tool call:

| tool | what it does |
|------|--------------|
| `list_files` | every Python file in the copy, with the test files marked read only |
| `read_file` | one file, cut at 20,000 characters |
| `run_tests` | the target test, or the whole suite |
| `propose_patch` | one whole-function replacement, which code applies |

The first three can be called as often as the model likes inside the step ceiling. `propose_patch` is the one that changes anything, and it only takes effect when the code applies it, after validation and after her approval. A patch proposed before a hypothesis is in the transcript is refused, and the hypothesis is the reason the model gives on its last read call before the first patch.

The loop is a tool loop, not a fixed sequence: read, run, think, patch, re-run, and either keep, revert, or stop.

### The three verdicts

Every attempt is compared with the best run so far.

- **PASS**: nothing fails. The patch is shown and waits for a yes.
- **CLOSER**: fewer failures, or more passing tests, or the same failures with a new pass. The patch **stays**, and the next attempt builds on it.
- **WORSE**: more failures, a new syntax or import break, or no change at all. The patch is reverted.

That is what makes the loop deterministic instead of just retrying: progress is kept even when the target test is still red, and anything that makes the suite worse is thrown away.

### Context slicing

The model is not given whole files. The loop reads the traceback, finds the function that failed, sends that function with about thirty lines around it, plus the failing test as read-only context, and caps the whole slice at 10,000 characters, roughly 2,500 tokens.

### Two demos

```bash
python -m repair_agent.cli --project examples/broken_project --test tests/test_calc.py::test_add --script examples/proposals.json --yes
```

One bug, one patch, `status: fixed`, `attempt 1: PASS`.

```bash
python -m repair_agent.cli --project examples/closer_project --test tests/test_calc.py::test_add --script examples/proposals_closer.json --yes
```

Two bugs. The first patch fixes the one the target test does not cover, so the run prints `attempt 1: CLOSER` and keeps it; the second patch reaches `PASS`. This is the case the old loop could not express.

### Model providers

Two ways in: `--provider scripted --script file.json` for the tests and both demos, and `--provider chain` for a real model.

The chain lives in one file, `client.py`, in the same shape as the extraction client: one HTTP request per call, no SDK, no hidden retries. Providers are tried in order and the first answer wins.

| order | provider | what it needs |
|-------|----------|---------------|
| 1 | OpenRouter | `OPENROUTER_API_KEY` and `REPAIR_OPENROUTER_MODEL` |
| 2 | Groq | `GROQ_API_KEY` and `REPAIR_GROQ_MODEL` |
| 3 | a local llama.cpp or Ollama server | `REPAIR_LOCAL_BASE_URL` and `REPAIR_LOCAL_MODEL` |

A 429, a 5xx, a rejected key or a missing model moves to the next provider. A 400 stops at the provider that refused it, because a malformed request would fail everywhere. When nothing is configured, the run names the variables to set instead of guessing. Adding a provider is one builder function in `client.py` and one line in `providers_from_env`; nothing in the loop changes.

A model answers with one JSON object per turn, which is one tool call: `{"tool": "read_file", "path": "calc.py", "reason": "..."}` or `{"tool": "propose_patch", "file": "calc.py", "function": "add", "replacement": "...", "reason": "..."}`. An unknown tool, a patch without a replacement, or a reply that is not JSON is refused with the reason, never guessed at.

### A saved run, a chat over it, and repo memory

Every run writes itself down as it happens, one JSONL file per run in `.repair/`:

```bash
python -m repair_agent.cli --project examples/broken_project --test tests/test_calc.py::test_add --script examples/proposals.json --yes
```

The last line of the output is `session: .repair/20261221T085325.jsonl`. It holds `run_started`, one `model_call` per step, one `tool_result` per read, one `patch` per attempt, and `finished`. Each line is written before the next step starts, so a run that dies still leaves its trace.

Ask about that run without running anything again:

```bash
python -m repair_agent.cli --chat latest
```

It answers from the file: the attempts and their verdicts, the tools in order, the step count, the hypothesis, how the run ended. No model call, no project copy, no pytest.

Replay it, then carry on with a live model when the recording runs out:

```bash
python -m repair_agent.cli --project examples/broken_project --test tests/test_calc.py::test_add --resume .repair/20261221T085325.jsonl --yes
```

`--resume` prints `replayed: 3 calls`. With no `--provider chain` and no `--script` it refuses to invent a fourth step instead of guessing.

Repo memory is the narrow part: only what the harness proved. A `fixed` report with at least one attempt writes the function that was fixed and the target test into `.repair/memory/<key>.json`, keyed by the project path. The next run on that project gets one line in its prompt, `Fixed here before: add in calc.py`. The model's own claim about what it learned is never written.

`--session-dir` and `--memory-dir` move both somewhere else. `.repair/` is git-ignored.

### What it will not do

- Edit a test file. It may read them; `tests/`, `test_*.py`, `*_test.py` and `conftest.py` are refused before any write.
- Patch before a hypothesis exists.
- Loop forever. Three patch attempts, a step ceiling on every tool call, and a repeated-patch check.
- Touch your project. Everything happens in a copy.
- Keep an unapproved patch.

### Tests

```bash
python -m pytest -q
```

141 tests, all offline: a scripted model stands in for every provider, and no test needs a key, a token or the network.

### Not built yet

From `architecture.md`: the tiered provider router, the Pydantic patch contract, the branch and PR publisher, the Notion run-summary sync, the Docker sandbox and the 25-case eval benchmark. Telemetry is partly covered by the per-run session files. The MCP server wrapper is dropped by her decision: the agent calls its tools directly and `mcp_server.py` stays the PR-review server only. The loop, the four tools, the scorer, the slicer, the guardrails and the model interface are the parts that exist.
