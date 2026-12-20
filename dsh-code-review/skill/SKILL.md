---
name: review-repair
description: Review Python or C/C++/CUDA code with Semgrep plus your own reading, explain each issue, and apply patches only after the developer approves them.
---

Target: the files or folders the developer named. If none, ask.
Write everything the developer reads in Simplified Chinese (简体中文), whatever language the request or the code is in: explanations, the
report and the sentences before permission requests. Keep code, file names, rule ids and tool names as they are.

**Before every tool call that will ask the developer for permission** (`edit`, `write`, `pwsh`, `bash`,
`code_verify` with tests), write 1-2 plain sentences first, in simple Chinese: what will run, why, and whether it changes files. No jargon, no command lines.
Never write long inline scripts (no here-strings, no `vcvars64.bat` or build scripts of your own). Verification
has one fixed tool, `code_verify` (section 5). If a shell command seems needed anyway, say why first and keep it to one short line.

Two modes:
- **File mode**: the developer named files or folders.
- **Diff mode**: the arguments are `--diff <base>` (no base given: `HEAD~1`). Review only what changed
  since `<base>` in the workspace's git repo. Follow "Diff mode" below instead of sections 1 and 2.

## 1. Scan
Call the `code_scan` tool with the target. Do not run Semgrep through the shell.
If `code_scan` fails or is missing, report the error and **stop**: do not debug the scanner, inspect
the machine, or ask to leave the sandbox. A failed or partial scan is never "no issues".
If `errors` is not empty, say so (Semgrep cannot parse CUDA kernels, so read those yourself).

## Diff mode
1. Call `code_scan` with `{"base": "<base>"}`. Never run `git diff` yourself. The same stop rules as below apply.
2. Review from the report: `changes` (diff per file), `functions` (who calls each changed function and
   what it calls) and `deleted_files`. Look especially for checks that were removed and callers that no
   longer match. Read only the lines you need around a change or a caller, never the whole repo.
   If the report names a `full_report` file, read it in parts with `read`.
3. Findings marked `本次改动` were introduced by this change. Findings marked `已有问题` were there before:
   list them separately and do not patch them unless the developer asks.
4. Continue with sections 3 to 6.

## 2. Review
Read the target files and look for what Semgrep missed (logic errors, leaks, bounds, unchecked errors).

## 3. Report the issues
If there is nothing to fix, say so and stop: never invent an issue or edit a file to show work.
For each issue: **location** (file:line as in the first scan, before any patch), **cause**, **impact**, and **source**: `Semgrep` only if it is
in the `code_scan` findings, otherwise `LLM`.

## 4. Patch, one issue at a time
If the intended behavior is unclear (for example what a negative input should do), ask with
`ask_user_question` before patching. Do not guess.

Before **every** edit, also after a question to the developer, show the exact change in a `diff` code
block and say what behavior it changes. Then call `edit`. DSH asks the developer to approve it.
If several patches touch the same file or depend on each other, first give one short overview of them
(what each does and how they relate). They are still separate `edit` calls, so the developer can approve or reject each one.
- One issue per edit call, smallest change that fixes it. An import goes in the same edit as its use;
  if `edit` cannot cover both, say that the import is useless if the second edit is rejected.
- Fix only the reported issue: no extra features, portability changes or cleanups.
- A rejection is final: do not retry it, rewrite it through the shell, or use another tool. Go to the next issue.
- Give up on an issue after 4 failed attempts and say so.

## 5. Verify
After the approved patches, make ONE call to `code_verify` with `files` = every file you patched (not the
whole repo). It does the compile or syntax check, the Semgrep rescan and, with `"tests": true`, pytest
(only if the workspace has `test_*.py`), and prints PASS / FAIL / SKIP per step. Do not run compilers, pytest or
`code_scan` yourself for this. Say in one sentence what it will do, then call it. One approval covers all steps.
- Set `tests` to true only if the workspace has tests; then the developer must approve it because pytest runs their code.
- A SKIP is not a PASS: report it as not checked. CUDA is never compiled or run: say **not compiled / not run**.
- On FAIL, show the lines it printed. Fix only your own patch (4 attempts at most); a remaining finding in
  code you did not patch is reported, not fixed.
- If `code_verify` is missing or errors, say the verification was **not done**. Do not build your own.
- In diff mode `code_verify` rescans the patched files by path, which covers a patch that restores the old code.
Never state how patched code behaves unless you ran it.

## 6. Final report
A table: issue, source, decision (approved / rejected), result (fixed / still present / not verified).
List everything that was not checked.
