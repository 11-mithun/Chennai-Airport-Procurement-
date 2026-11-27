# Token-saving rules (for whoever builds the next phase)
1. Read `STATE.json` and `docs/PHASES.md` first. Do not re-read or reprint files that did not change.
2. Never paste whole files into chat. Create files in the sandbox, report only paths + a 1-line purpose.
3. Write many files per tool call (one bash heredoc batch). Edit with targeted replacements, never rewrite a whole file for a small change.
4. **Shell gotcha:** the sandbox shell is `sh` (dash): brace expansion `{a,b}` does NOT work. Use explicit `mkdir -p` lines. Verify the directory exists after creating it.
5. **Timeouts:** any single command over ~300 s is killed and loses the batch. Install in the background (`nohup ... &`, poll a log) or use `timeout`. Write files first, install/test in separate calls.
6. Run only the current phase's tests while building; run the full suite once at the phase end.
7. Do not generate lockfile contents by hand. Run `npm install` to create it.
8. Keep explanations to <= 10 lines per phase summary. Put detail in docs, not chat.
9. **Budget checkpoint:** if the conversation is long or you estimate >70% of context used, STOP building, update `STATE.json`, zip what exists (`zip -r maa-procure-phaseN.zip maa-procure -x '*/node_modules/*' '*/.venv/*' '*/.next/*'`), present it, and output the filled continuation prompt.
10. Ask at most ONE question, and only if truly blocked; otherwise state the assumption and proceed.
