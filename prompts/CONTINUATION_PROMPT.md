# CONTINUATION PROMPT (paste into a NEW chat together with the latest zip)

Continue building **MAA-Procure Intelligence**. I attached `maa-procure-phaseN.zip`.

1. Unzip it. Read, in order: `STATE.json`, `prompts/MASTER_BUILD_PROMPT.md`, `docs/TOKEN_SAVING.md`, `docs/PHASES.md`. Treat MASTER_BUILD_PROMPT as the full spec; all decisions in it are locked.
2. Resume at `STATE.json -> current_phase`. Do not redo completed phases; first run that phase's existing tests (pytest in `api/` with a fresh venv; `npm ci` in the background in `web/`) to confirm the zip is healthy, and fix regressions.
3. Resolve anything under `open_issues` in STATE.json before new work.
4. Follow the per-phase protocol (build, test, docs, STATE.json, zip, present, <=10-line summary). Apply the checkpoint rule: if context passes ~70%, stop, zip, and give me the next continuation prompt filled with the current state.

Current state: phases 1-3 complete (foundation; learned generators + scheduler; models + pipeline, pytest 25/25, honest metrics in docs/MODEL_REPORT.md). Next = Phase 4 (domain API + live rescoring + app shell + UI components). Open issues are in STATE.json; the unbuilt-models list there must be scheduled into Phases 4-7, nothing may be silently dropped.