# AI Interactions Log

> **Stretch features only.** Only fill in the sections that apply to stretch features you attempted. If you did not attempt a stretch feature, leave its section blank or delete it. This file is not required for the core project.

---

## Agentic Workflow (SF8)

> Document your experience using an AI agent (e.g., Cursor Agent, Claude, Copilot) to make multi-step changes autonomously.

**What task did you give the agent?**

I asked Codex to audit the current VibeFinder 2.0 repository and finish the
remaining Phase 4 reliability and Phase 5 ethics work without changing the
recommendation logic or scoring behavior.

**Prompts used:**

- "Complete ALL remaining requirements for Phase 4 (Reliability & Evaluation)
  and Phase 5 (Reflection & Ethics)."
- "Do NOT invent functionality that does not exist. Everything you write must
  accurately reflect the current implementation."
- "Run verification: `python -m pytest -q` and `python -m src.main`."

**What did the agent generate or change?**

Codex added focused tests for invalid recommendation counts and malformed
catalog rows. It documented confidence scoring, logging, error handling, manual
evaluation, and the testing summary in the README. It also corrected the
architecture flow and updated the model card with current limitations, misuse
risks, reliability reflection, and AI collaboration notes.

**What did you verify or fix manually?**

I checked the workflow code before accepting any claims, ran six manual cases,
and compared their statuses, confidence values, warnings, and recommendation
counts with the documentation. I also ran the full test suite and CLI. The
review caught an outdated model-card draft and a Mermaid flow that placed the
confidence decision in the wrong order, so those were corrected.

---

## Design Pattern (SF10)

> Document how AI helped you choose or implement a design pattern.

**Which design pattern did you use?**

<!-- e.g., Strategy, Factory, Observer, etc. -->

**How did AI help you brainstorm or implement it?**

<!-- Describe the conversation or suggestions that led to your decision -->

**How does the pattern appear in your final code?**

<!-- Point to the relevant class or method -->

---

## Phase 3 Documentation Review

**What task did you give the agent?**

I asked for help reorganizing the project documentation into a clearer README for a GitHub portfolio while keeping the content aligned with the actual implementation.

**Prompts used:**

- "Rewrite the README into a clearer professional structure for a final project portfolio."
- "Make sure the setup, run, test, sample interaction, and trade-off sections match the real code and current test behavior."

**What did the agent generate or change?**

It drafted a revised README structure, new sections for architecture, setup, sample interactions, design decisions, and reflection, and helped keep the wording consistent with the workflow implementation.

**What did you verify or fix manually?**

I verified the documented commands, sample outputs, test count, and workflow behavior against the current repository before finalizing the README.
