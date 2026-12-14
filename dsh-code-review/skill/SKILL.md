---
name: review-repair
description: Review Python or C/C++/CUDA code with Semgrep plus your own reading, explain each issue, and apply patches only after the developer approves them.
---

Target: the files or folders the developer named. If none, ask.
Answer in the developer's language.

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
4. Continue with sections 3 to 6. In section 5 rescan with the same `base`.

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
- One issue per edit call, smallest change that fixes it. An import goes in the same edit as its use;
  if `edit` cannot cover both, say that the import is useless if the second edit is rejected.
- Fix only the reported issue: no extra features, portability changes or cleanups.
- A rejection is final: do not retry it, rewrite it through the shell, or use another tool. Go to the next issue.
- Give up on an issue after 4 failed attempts and say so.

## 5. Verify
After the approved patches:
1. Compile check. Python: `{{PYTHON}} -c "import sys; compile(open(sys.argv[1], encoding='utf-8').read(), sys.argv[1], 'exec')" FILE`.
   C: `gcc -Wall -fsyntax-only FILE`. CUDA: `nvcc -c FILE` only if `nvcc` exists. Without `nvcc`, or without
   running the program on a GPU, the report must say that CUDA code was **not compiled / not run**.
2. If the workspace has tests (`test_*.py`), run `{{PYTHON}} -m pytest -q -p no:cacheprovider`.
3. Call `code_scan` again and compare with the first scan. In diff mode also call it with `path` for each
   patched file, because a patch that restores the old code leaves nothing for the diff rescan.
Never state how patched code behaves unless you ran it.

## 6. Final report
A table: issue, source, decision (approved / rejected), result (fixed / still present / not verified).
List everything that was not checked.
