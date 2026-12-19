# Crash Report Categoriser

Python 3.10+ command line tool; no third-party packages required. Developed for Windows 11. The implementation also uses standard Python APIs on macOS and Linux.

## Run

From this directory in PowerShell, run the weekly files in order:

```powershell
python crash_categoriser.py --reset data\reports-week1.txt
python crash_categoriser.py data\reports-week2.txt
python crash_categoriser.py data\reports-week3.txt
python crash_categoriser.py data\reports-week4.txt
```

### Web interface

Start the local web app from this folder:

```powershell
python web_app.py
```

Open `http://127.0.0.1:8000` in your browser. Choose each weekly file and import them in order. Use **Reset state** before starting a new run. Select **View reports** on an issue to inspect its reports. The web app uses the same saved `.crash-categoriser-state.json` file as the CLI.

State is saved in `.crash-categoriser-state.json` in the current directory. Keep the state file between imports. To start over, use `--reset` with the first file. To inspect an issue, pass its ID:

```powershell
python crash_categoriser.py --details ISS-XXXXXXXX
```

Run tests with `python -m unittest -v`.

## Assumptions

- A report is valid when it has a report header, ISO-8601 timezone-aware time, release, device, crashed value, and a stack trace. User ID is optional.
- A valid report ID is accepted once for the whole session. Invalid reports do not reserve IDs.
- Status follows import order; each imported file counts as one period.
- Ranking uses cumulative distinct known users, then cumulative report count. Unknown users affect only the report count.
- See `DESIGN.md` for grouping and scaling tradeoffs.

## AI tools

OpenAI Codex assisted with drafting and refining code, tests, and documentation. Review the implementation and results before submission.

## Submission steps

Run the commands above, record a short demo showing two consecutive files and issue details, then commit and push the project and history to a public GitHub repository. Submit that repository link through the hiring team's instructions. The screen recording and GitHub publishing must be completed by the submitter.
