---
name: cb-t3-promote
description: Continue the current T3 Code side chat in an independent sidebar thread. Use when the user invokes /cb-t3-promote or asks to promote this conversation. Questions about the shortcut or requests to edit it do not authorize creating a thread.
---

# Promote a T3 side chat

Treat the shortcut alone as a request to create one regular thread in the same project and checkout. Use a short title based on the discussion. Keep the original chat and its parent intact. Move unfinished work to the new thread without starting a second copy of any running work.

1. Identify the current chat from `T3CODE_THREAD_ID` and inspect its recent runs with `t3_thread_read`. Use the side chat itself as the source, never its parent. If the ID is unavailable, T3's transfer tool defaults to the current chat.
2. Call `t3_thread_transfer` with `action: "fork"`, the title and `sourcePoint: {type: "run", runId: ...}` for the latest completed run before this request. Omit `threadId` to target this chat. Omit `sourcePoint` to use the latest stable run if metadata is unavailable. A fork starts idle. Read the returned `targetThreadId` with `t3_thread_read` to verify the destination and get its `link`.
3. If work remains, the user included a follow-up, or important context came after the fork point, use `t3_thread_send` once on that destination. Include the next instruction, constraints, and any progress since the fork point. Continue only work the user authorized. If the fork already contains the full discussion and no task remains, leave it idle.
4. Return the destination's `link` verbatim and say whether work resumed or the thread is ready. Stop working in the source chat. If sending failed, still give the link and report what remains.

If there is no completed run, native forking is unsupported, or T3 definitively rejects the fork for technical reasons, use `t3_thread_launch` once with the same project, title and a concise handoff as its first message. For an existing worktree, pass `workspaceStrategy: {type: "existing_worktree", worktreePath: ...}` with the source path. Include the goal, decisions, relevant files, verified progress, outstanding work and any pending approvals. Exclude secrets. Ask the destination to continue authorized work or acknowledge readiness if nothing remains. Disclose that it received a summary.

Never forward the promotion command as an instruction. If creation is uncertain, check transfer status and recent threads before doing anything else. Do not create a duplicate or bypass a permission refusal.
