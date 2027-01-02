"""Auto-worker loop engine — spec §12.

Spawns Claude Code SDK sessions as autonomous agents. The agent
uses its full tool suite (Grep, Bash, Read, Edit, WebSearch, etc.)
to investigate issues, decide fixes, and self-improve.

This is NOT a deterministic script. It spawns an LLM agent that
reasons about what to do and takes action.
"""

from __future__ import annotations

import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import places, project_files
from ..memory.llm import claude_env

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Claude SDK agent spawn
# ---------------------------------------------------------------------------


def _spawn_agent(prompt: str, work_dir: str = ".", timeout_sec: int = 300,
                 add_dir: str | Path | None = None) -> dict:
    """Spawn a Claude Code agent session to perform a task.

    `add_dir` is a folder outside `work_dir` that the agent may read too.
    Returns {"success": bool, "output": str, "tool_calls": int}

    Headless Claude Code is `claude -p`. The argv here used to be
    `claude agent --prompt … --work-dir … --timeout … --output-format json`,
    none of which exists: there is no `agent` subcommand, `--work-dir` and
    `--timeout` are not flags, and `--output-format` works only with `--print`.
    So the spawn always failed, and the failure was swallowed.

    There is now no toolless fallback. It answered a plain LLM chat and
    returned success=True, so the loop counted a round as progress on the
    strength of a chatbot reply — a live run of the old code returned
    "Hi! Did you mean to type something else?" as a successful agent session.
    An auto-worker that cannot spawn an agent has failed; saying so is the
    only honest answer, and the caller needs to be able to tell.
    """
    try:
        result = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "json",
             *(["--add-dir", str(add_dir)] if add_dir else [])],
            capture_output=True, text=True, cwd=work_dir, timeout=timeout_sec + 30,
            # Nobody is there to say which feature the work is for (SDD PIPE-H-I). The
            # variables that route `claude` to another provider are left out (DSGN-D).
            env=claude_env({"WW_FEATURE_GATE": "off"}),
        )
    except FileNotFoundError:
        return {
            "success": False,
            "output": "claude CLI not found on PATH — the auto-worker spawns "
                      "agents with it and cannot take action without one",
            "tool_calls": 0,
        }
    except Exception as exc:
        return {"success": False, "output": f"spawning claude failed: {exc}",
                "tool_calls": 0}

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        data = {}

    # It writes why it failed ("Not logged in") into the result and leaves stderr empty.
    if result.returncode != 0 or data.get("is_error"):
        return {"success": False,
                "output": str(data.get("result") or result.stderr or f"claude exited {result.returncode}").strip(),
                "tool_calls": 0}

    return {"success": True, "output": data.get("result", result.stdout),
            "tool_calls": data.get("tool_calls", 0)}


# ---------------------------------------------------------------------------
# Auto-worker agent implementation
# ---------------------------------------------------------------------------


class AutoWorkerAgent:
    """Spawns Claude SDK agents to run the auto-worker loop.

    Each iteration is a fresh Claude agent session with the auto-worker
    skill loaded as context. The agent reads state files, investigates
    gaps, and takes action — just like a human engineer would.
    """

    def __init__(
        self,
        mem0_client=None,
        db=None,
        project: str = "walter-worker",
        state_dir: str | None = None,
        work_dir: str = ".",
    ):
        self.mem0 = mem0_client
        self.db = db
        self.project = project
        self.state_dir = Path(state_dir) if state_dir else places.autoworker()
        self.work_dir = work_dir
        places.mkdir(self.state_dir)
        # One file for the whole run, also when it goes past midnight.
        self.state_path = self.state_dir / f"auto-worker-{datetime.now():%Y-%m-%d}-state.md"
        self.header = ""  # what this run wrote at its beginning

    def _inject_wrong_history(self) -> None:
        """Inject wrong-history prevention rules into the private file of the home folder."""
        try:
            from ww.memory.wrong_history import extract_rules, inject_into_local_md, build_snapshot
            rules = extract_rules()
            critical = [r for r in rules if r["severity"] == "critical"]
            if critical:
                local_md = project_files.private_file_for_writing(Path.home())
                snapshot = build_snapshot()
                inject_into_local_md(local_md, snapshot)
                from ww.adapters.claude import take_out_of_others
                take_out_of_others(local_md)
                logger.info("Injected %d critical wrong-history rules into %s", len(critical), local_md)
            else:
                logger.debug("No critical wrong-history rules to inject")
        except Exception as exc:
            logger.warning("Wrong-history injection failed: %s", exc)

    # ------------------------------------------------------------------
    # Agent execution
    # ------------------------------------------------------------------

    def run(self, max_hours: int = 12, task: str | None = None) -> dict:
        """Run the auto-worker as a series of Claude agent sessions.

        Each round spawns one agent. Between rounds, state files are
        updated so the next agent picks up where the last left off.
        """
        start = time.time()
        deadline = start + (max_hours * 3600)
        round_num = 0
        total_fixed = total_asked = total_failed = 0
        last_failure = ""
        session_log: list[dict] = []

        # Inject wrong-history rules into Claude context BEFORE anything else
        self._inject_wrong_history()

        # Build the initial agent prompt from context
        base_prompt = self._build_base_prompt(task)

        while time.time() < deadline:
            round_num += 1
            logger.info("=== Agent round %d ===", round_num)

            # Check what was done in prior rounds
            prior_context = self._read_prior_state()

            # Build round-specific prompt
            wrong_history_note = (
                "\n\n**After every fix you make**, record the lesson by running:\n"
                "  `ww memory wrong-history record --summary '<one-line>' --rule '<prevention rule>' --severity high --category code-quality`\n"
                "This ensures mistakes are documented and prevented in future sessions."
            )
            if round_num == 1:
                prompt = base_prompt + "\n\n" + prior_context + "\n\nBegin your investigation. Use grep, Read, and Bash to explore the codebase. Identify gaps and fix them." + wrong_history_note
            else:
                prompt = (
                    f"Round {round_num} of the auto-worker loop.\n\n"
                    f"Here is what was done in previous rounds:\n{prior_context}\n\n"
                    f"Continue investigating remaining gaps. "
                    f"Use tools to explore, analyze, and fix. "
                    f"Focus on items not yet checked."
                ) + wrong_history_note

            # Spawn the agent
            result = _spawn_agent(prompt, work_dir=self.work_dir, timeout_sec=600, add_dir=self.state_dir)
            session_log.append({"round": round_num, "success": result["success"],
                                "output_len": len(result["output"])})

            if result["success"]:
                # Extract what the agent did
                self._process_agent_output(result["output"], round_num)
                # Count fixes from output
                if "fixed" in result["output"].lower() or "DONE_RIGHT" in result["output"]:
                    total_fixed += 1
            else:
                total_failed += 1
                last_failure = result["output"]
                self._append(f"\n## Round {round_num} failed\n\n```\n{result['output'][:5000]}\n```\n")

            # Check for stall
            if round_num >= 50:
                logger.info("Max rounds (50) reached")
                break

            # Sleep between rounds (agent needs time to think)
            remaining = deadline - time.time()
            if remaining > 60:
                time.sleep(60)

        # Generate summary
        self._write_summary(round_num, total_fixed, total_asked, total_failed, start)
        elapsed = (time.time() - start) / 60
        return {
            "rounds": round_num,
            "fixed": total_fixed,
            "asked": total_asked,
            "failed": total_failed,
            "last_failure": last_failure,
            "session_log": session_log,
            "elapsed_minutes": round(elapsed, 1),
        }

    def _build_base_prompt(self, task: str | None = None) -> str:
        """Build the initial agent prompt with full context."""
        today = datetime.now().strftime("%Y-%m-%d")

        lines = [
            "You are the walter-worker Auto-Worker — an autonomous QA agent.",
            f"Project: {self.project}",
            f"Date: {today}",
            "",
            "## Your Mission",
            "",
            "Audit the project against its declared intent (specs, PRD, design docs).",
            "Find gaps between what was promised and what was built.",
            "Fix what you can. Ask about what you cannot. Skip what is intentional.",
            "",
            "## Rules (guidelines, not hardcoded checks)",
            "",
            "1. Verify claims against raw data — check analytics.db, run grep, execute tests.",
            "2. Find dead code — unused skills, stale config, dead branches.",
            "3. Three-layer audit — grep for code → run tests → semantic comparison.",
            "4. Use state files — don't redo work. Check what was already done.",
            "5. Vision check — does each change move toward a smarter agent?",
            "6. Research before acting — search for similar solutions, consider alternatives.",
            "7. Load all context — read PRD, spec, design docs, prior state files.",
            "8. Ask, don't block — if unsure, ask the user (log to state file + notify).",
            "",
            "## Available Tools",
            "",
            "- `ww memory search <query>` — search cross-session memory",
            "- `ww memory refresh` — refresh CLAUDE.local.md snapshot",
            "- `python3 -m pytest tests/ -v` — run tests",
            "- grep, find, git log — code exploration",
            "- Read file, Edit file — code changes",
            "",
            "## Current State",
            f"State directory: {self.state_dir}",
            f"State file of this run: {self.state_path.name}",
            "",
            "## How to Report",
            "",
            "After investigating, write findings to the state file:",
            "- DONE_RIGHT: item is implemented correctly",
            "- DONE_WRONG: implemented but incorrect → try to fix",
            "- NOT_DONE: not implemented → implement or ask for help",
            "- MISMATCH: data mismatch → fix the data",
            "",
            "IMPORTANT: Use your tools. grep the code. Run tests. Read files.",
            "Do not just think — act. Fix real problems. Generate real code.",
        ]

        if task:
            lines.insert(3, f"**Specific task:** {task}")
            lines.insert(4, "")

        return "\n".join(lines)

    def _read_prior_state(self) -> str:
        """Read prior state files to give the agent context."""
        state_path = self.state_path

        if state_path.exists():
            content = state_path.read_text()
            # Summarize for prompt
            checked = []
            open_qs = []
            for line in content.split("\n"):
                if "| C-" in line:
                    checked.append(line.strip())
                elif "| Q-" in line:
                    open_qs.append(line.strip())

            return (
                f"Prior state file exists ({len(checked)} checked, {len(open_qs)} open questions).\n"
                f"State file: {state_path}\n"
                f"Read it for full details before starting new work.\n"
                f"Open questions needing answers: {len([q for q in open_qs if 'pending' in q])}"
            )

        return "No prior state file for today. This is the first round."

    def _append(self, text: str) -> None:
        """Add to the state file. The first call of a run writes the run's header; earlier runs of the day stay above it."""
        old = self.state_path.read_text() if self.state_path.exists() else "# Auto-Worker Run State\n"
        if not self.header:
            self.header = (
                f"\n**Started:** {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
                f"**Status:** in_progress\n"
            )
            old += self.header
        self.state_path.write_text(old + text)

    def _process_agent_output(self, output: str, round_num: int) -> None:
        """Put the agent's report into the state file."""
        self._append(f"\n## Round {round_num} Agent Output\n\n```\n{output[:5000]}\n```\n")

    def _write_summary(self, rounds: int, fixed: int, asked: int, failed: int, start: float) -> None:
        """Write final summary to state file."""
        elapsed = (time.time() - start) / 60
        self._append(
            f"\n## Summary\n\n"
            f"- **Rounds:** {rounds}\n"
            f"- **Fixed:** {fixed}\n"
            f"- **Failed:** {failed}\n"
            f"- **Asked:** {asked}\n"
            f"- **Elapsed:** {elapsed:.1f} min\n"
            f"- **Completed:** {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
        )
        # Only this run's own header: the word can also stand in a report.
        before, _, after = self.state_path.read_text().rpartition(self.header)
        self.state_path.write_text(before + self.header.replace("in_progress", "completed") + after)


# ---------------------------------------------------------------------------
# Validation harness — spec §12.5
# ---------------------------------------------------------------------------


def run_validation_harness(task_definition: str, task_file: str | None = None) -> dict:
    """Run A/B comparison of baseline vs memory-augmented agent.

    Spec §12.5: Spawns Agent A (no mem0) and Agent B (with mem0),
    compares results to measure whether memory improves performance.
    """
    if task_file:
        try:
            task_definition = Path(task_file).read_text()
        except Exception:
            pass

    logger.info("Running validation harness for task: %s", task_definition[:100])

    # Agent A: no memory
    prompt_a = (
        f"Complete this task: {task_definition}\n\n"
        "You have NO access to cross-session memory. Use only your current context."
    )
    result_a = _spawn_agent(prompt_a)

    # Agent B: with memory
    prompt_b = (
        f"Complete this task: {task_definition}\n\n"
        "You HAVE access to cross-session memory via `ww memory search`.\n"
        "Before starting, run `ww memory search <relevant query>` to recall past lessons.\n"
        "Use past experiences to avoid repeating mistakes."
    )
    result_b = _spawn_agent(prompt_b)

    return {
        "task": task_definition[:200],
        "baseline": {"success": result_a["success"], "tool_calls": result_a["tool_calls"],
                     "output_len": len(result_a["output"])},
        "with_memory": {"success": result_b["success"], "tool_calls": result_b["tool_calls"],
                        "output_len": len(result_b["output"])},
        "verdict": "improved" if result_b["tool_calls"] < result_a["tool_calls"] else "no_change",
    }


# ---------------------------------------------------------------------------
# CLI entry point (backward-compatible)
# ---------------------------------------------------------------------------


def run_autoworker_loop(
    mem0_client=None,
    llm_client=None,
    db=None,
    max_hours: int = 12,
    project: str = "walter-worker",
    state_dir: str | None = None,
    task: str | None = None,
) -> dict:
    """Run the auto-worker loop as Claude SDK agents — spec §12.1.

    Spawns one agent per round. Each agent has full tool access
    (grep, bash, read, edit) and autonomously investigates and fixes.
    """
    agent = AutoWorkerAgent(
        mem0_client=mem0_client,
        db=db,
        project=project,
        state_dir=state_dir,
    )
    return agent.run(max_hours=max_hours, task=task)
