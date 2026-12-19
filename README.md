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

## Flow diagram

The GitHub push publishes project files. The web app separately processes report files on your computer; uploaded weekly reports are not automatically pushed to GitHub. Generated session state is excluded by `.gitignore`.

```mermaid
flowchart TD
    subgraph reportFlow["Weekly report processing"]
        selectFile["Select weekly report file"] --> upload["Web app receives upload"]
        upload --> parseReports["Split into reports and read fields and stack traces"]
        parseReports --> validReport{"Required fields and stack trace present?"}
        validReport -->|No| invalidReport["Count invalid and skip"]
        validReport -->|Yes| duplicateId{"Report ID already processed?"}
        duplicateId -->|Yes| skipDuplicate["Count duplicate and skip"]
        duplicateId -->|No| findIssue["Compare exception and normalized app frames"]
        findIssue --> matchFound{"Existing issue matches?"}
        matchFound -->|Yes| addToIssue["Add report to existing issue"]
        matchFound -->|No| createIssue["Create a new issue"]
        addToIssue --> updateIssue["Update issue statistics and status"]
        createIssue --> updateIssue
        updateIssue --> saveState["Save state locally"]
        saveState --> showIssues["Show ranked issues and import summary"]
    end

    subgraph githubFlow["Publishing project files"]
        projectFiles["Code, docs, tests, and sample data"] --> localCommit["git add and git commit"]
        localCommit --> gitPush["git push origin main"]
        gitPush --> githubRepo["GitHub repository"]
        ignoredState[".gitignore excludes generated session state"] -.-> gitPush
    end
```

State is saved in `.crash-categoriser-state.json` in the current directory. Keep the state file between imports. To start over, use `--reset` with the first file. To inspect an issue, replace `ISS-ABC12345` with an ID shown in your issue list:

```powershell
python crash_categoriser.py --details ISS-ABC12345
```

Run tests with `python -m unittest -v`.

## Assumptions

- A report is valid when it has a report header, ISO-8601 timezone-aware time, release, device, crashed value, and a stack trace. User ID is optional.
- A valid report ID is accepted once for the whole session. Invalid reports do not reserve IDs.
- Status follows import order; each imported file counts as one period.
- Ranking uses distinct known users in the latest imported file, then report count in that file. Cumulative totals are also shown. Unknown users affect only the report count.
- See `DESIGN.md` for grouping and scaling tradeoffs.

## AI tools

OpenAI Codex assisted with drafting and refining code, tests, and documentation. Review the implementation and results before submission.

## Submission steps

Run the commands above, record a short demo showing two consecutive files and issue details, then commit and push the project and history to a public GitHub repository. Submit that repository link through the hiring team's instructions. The screen recording and GitHub publishing must be completed by the submitter.
