# Quillo (repository budget-tracker)

Python / Flet app: budget, to-do and calorie tracking. PC UI `budget_desktop_ui.py`, Android UI `flet_app.py`.
`README.md` has the project map and the rules that keep it clean.

Read these before starting work:
- `docs/HANDOFF.md`: current state, setup on a new PC, known problems.
- `docs/IDEAS.md`: ideas and features discussed with the owner but not built.
- `docs/REDESIGN.md`: the redesign concept with mockups in `docs/redesign/` (not approved yet).

## How the owner likes to work
- Show changes in the demos before anything goes out: `python tools/demo.py` and `python tools/demo.py mobile`.
- Open the demos on the screen where the chat (VS Code) is: `python tools/demo_here.py [mobile]`, run in the
  background.
- Commit, push and release only when asked. Approval for one release does not cover later changes.
- A "don't do anything yet" or "just answer" means discussion only.
- The PC and Android apps may have different designs, but each should be consistent within itself.
- This repository is public: no personal data, e-mail addresses or keys in files or commits.
- One of the owner's PCs has no administrator rights: use portable or per-user installs there.

## Practical notes
- Source files use CRLF line endings. Git Bash's `sed -i` strips them, so edit with something that keeps them.
- `nutrition_ui.py` is shared by both apps: a change there shows on PC and phone alike.
- New Python modules must be added to both lists in `tools/build_windows_exe.ps1`.
- A release is a `v*` tag on `main`; GitHub builds and signs the EXE and APK.
