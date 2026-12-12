# v1.23.0 — source implementation

- TASK-0065: Implement native run import and evidence revalidation. Complete; synthetic raw/C3/C4/no-event cases and real Tamriko UoM_2 imports pass.
- TASK-0066: Add canonical desktop loading/saving and reduced presentation controls. Complete; round-trip and dispatch tests preserve scientific fields. macOS startup and visual layout inspected.
- TASK-0067: Add preview-only and format selection. Complete; real encoding and PNG parity tests pass. Real Tamriko maps 1,199/1,199 frames with zero UTC residual.
- TASK-0068: Add report inspection/generation/independent format verification. Complete for existing evidence JSON; original report tool and template remain unchanged. Content review and submission stay false.

No upstream PyMovie/PyOTE, lightcurve-pipeline scientific files or observations
were edited. All work is in a separate Visualiser worktree. No release upload,
website publication or report submission was performed. Native UI automation
could read the Tk window but rejected coordinate clicks; callback dispatch and
worker behavior are tested independently.
