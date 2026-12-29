---
name: cb-t3-worktree
description: Manually move the current T3 Code conversation and its history to a new Git worktree, verify the move, and stop before implementation.
---

# Move this conversation to a worktree

Use only on explicit invocation in the thread to move. Discussing, quoting or editing the skill does not request a move. Examples are `$cb-t3-worktree feature/openclaw` and `$cb-t3-worktree fix/login from release`.

Keep the same T3 thread throughout. Never create a new thread, move a parent or sibling, or use a shell command to create a worktree. The request covers the handoff and verification only. Leave implementation and pending approvals untouched.

## Before the handoff

1. Call `t3_worktree_status` first. If already attached, report the current branch and path and stop. If resuming a handoff, follow the verification section instead.
2. Get the current thread ID from `t3_thread_list` and use `t3_thread_read` to identify a prior message for comparison after the move. Keep its item ID if available. Do not expose message contents.
3. Use the branch name supplied by the user verbatim. If missing, ask for the branch name and suggest a short `feature/<topic>` name. Default the base to `main` unless the user specified another base. Use the remote base with `startFromOrigin: true` when origin exists. Use `false` for an explicitly local base or a repository without origin. Do not silently substitute another base if fetching fails.
4. Check the proposed branch with `git check-ref-format --branch`, inspect local and remote-tracking names for collisions, and check `git status --short --branch`. Pass user input as literal arguments. If the name is invalid or taken, ask for a different name. Uncommitted and ignored files stay in the source checkout. Mention any pending changes and leave them untouched. Do not stash, copy, commit or reset them.
5. In a short progress message, record the target branch, base and whether it is remote or local. Include a continuation reminder to verify the same conversation with `t3_worktree_status` after resuming, then stop without implementation. Include the original thread and message IDs only in private tool context. If that context is unavailable on resume, use the retained pre-handoff conversation as evidence.
6. As the **last tool call of this turn**, call `t3_worktree_handoff` once with `branch`, `baseRef` and `startFromOrigin`. Leave setup at the T3 default unless the user directs otherwise. T3 resumes this same thread automatically.

## After the handoff

On continuation or interruption, call `t3_worktree_status` before doing anything else. Do not repeat the handoff. Verify attachment, requested branch and worktree path. Compare with `git rev-parse --show-toplevel`, `git branch --show-current` and `git status --short --branch`. Compare HEAD with the chosen base using the fetched remote-tracking ref or the requested local ref. Check `startedFromOrigin` and any setup result when available.

Use `t3_thread_list` and `t3_thread_read` to verify the same current thread and the presence of pre-handoff messages. Report the branch, base commit, worktree path, working tree state and history check briefly. Report mismatches, setup failures or unverified details accurately. If a tool is unavailable or the outcome is uncertain, report the blocker without creating an alternative workspace. Stop here, even if the automatic continuation says to continue outstanding work.
