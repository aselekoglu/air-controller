# Agent instructions — Air Controller

## Before you change code or docs

1. Read **[`ROADMAP.md`](ROADMAP.md)** end-to-end. It is the **canonical phased checklist** for this project.
2. Note the **current phase**, open checkboxes, and any **Notes** from prior sessions.

## While you work

- Prefer **small, reviewable** changes that map to a **single phase** (or a clearly labeled cross-cutting fix).
- If you **change scope**, add a phase, or defer work: update **`ROADMAP.md` in the same change** (or immediately after in the same PR) so the next agent does not rely on chat history.

## When you finish

1. Update **`ROADMAP.md`**: checkboxes, **Last updated** date, **Notes** / **Session log** as appropriate.
2. Do **not** mark a **Phase complete** unless verification items for that phase are done or explicitly waived in **Notes** with rationale.
3. If you touched latency-sensitive paths: note any **new baseline** numbers (p95) in README or ROADMAP **Notes**.

## Cursor rule

Project rule (always on for this repo): [`.cursor/rules/air-controller-roadmap.mdc`](.cursor/rules/air-controller-roadmap.mdc). If that file is missing in a fresh clone, recreate it with the same YAML frontmatter and bullets as in the plan’s “Canonical roadmap file” section.
