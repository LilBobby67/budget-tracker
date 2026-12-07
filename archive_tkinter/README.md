> **Historical code, not supported.** These scripts refer to an old folder layout and are not used
> to build releases. The only supported Windows build is
> [`tools/build_windows_exe.ps1`](../tools/build_windows_exe.ps1), run by
> [`.github/workflows/release.yml`](../.github/workflows/release.yml) when a version tag is pushed.

Archived legacy CustomTkinter version of Budget Tracker (no longer used by main.py).
Contents: budget_app.py, requirements-desktop.txt, run_budget_app.bat, build_exe.bat.
To run it again, move these files back next to budget_data_manager.py and install customtkinter + matplotlib.
