#!/usr/bin/env python3
"""Group crash reports into persistent issues using normalized stack fingerprints."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

HEADER = re.compile(r"^===\s*report\s+(\S+)\s*===$", re.I | re.M)
FIELD = re.compile(r"^([a-z_]+):\s*(.*?)\s*$", re.I | re.M)
FRAME = re.compile(r"^\s*at\s+([\w.$<>]+)\(([^)]*)\)", re.M)
EXCEPTION = re.compile(r"(?m)^([\w.$]*(?:Exception|Error|Throwable))(?::\s*(.*))?$")
EXCEPTION_CHAIN = re.compile(r"(?m)^(?:Caused by:\s*)?([\w.$]*(?:Exception|Error|Throwable))(?::\s*(.*))?$")
VALUE = re.compile(r"\b(?:0x[\da-f]+|\d+(?:\.\d+)?|[\da-f]{8,})\b", re.I)


def parse_reports(text: str):
    """Return blocks with headers; malformed text between headers is ignored."""
    matches = list(HEADER.finditer(text))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[match.end():end]
        fields = {k.lower(): v.strip() for k, v in FIELD.findall(block)}
        trace_start = re.search(r"(?m)^(?:[\w.$]*(?:Exception|Error|Throwable)|\s*at\s)", block)
        trace = block[trace_start.start():].strip() if trace_start else ""
        required = ("time", "release", "device", "crashed")
        valid = all(fields.get(k) for k in required) and bool(trace)
        try:
            dt = datetime.fromisoformat(fields.get("time", "").replace("Z", "+00:00"))
            valid = valid and dt.tzinfo is not None
        except ValueError:
            valid = False
        yield {"id": match.group(1), "fields": fields, "trace": trace, "valid": valid}


def normalize_trace(trace: str):
    exceptions = EXCEPTION_CHAIN.findall(trace)
    # Prefer the deepest cause when a wrapper exception is present.
    exception_name, message = exceptions[-1] if exceptions else ("UnknownError", "")
    exception = exception_name.split(".")[-1]
    frames = []
    for cls, location in FRAME.findall(trace):
        if cls.startswith(("android.", "java.", "javax.", "kotlin.", "dalvik.", "libcore.", "jdk.", "kotlinx.")):
            continue
        # Strip line numbers and anonymous/lambda compiler suffixes; retain method and package.
        cls = re.sub(r"\$\d+", "", cls).replace("$$Lambda", "")
        frame = cls
        if location and not location.startswith("Native"):
            frame += ":" + re.sub(r":\d+", "", location)
        frames.append(frame)
    msg = (message or "").lower()
    msg = VALUE.sub("#", msg)
    msg = re.sub(r"[^a-z# ]", " ", msg)
    msg = " ".join(msg.split())
    return exception, msg, frames[:12]


def fingerprint(trace: str):
    exception, msg, frames = normalize_trace(trace)
    # Stable primary fingerprint avoids coupling issue identity to release/line number.
    key = "|".join([exception, *frames[:3]]) if frames else exception + "|" + msg[:80]
    return key


def similarity(trace: str, issue: dict) -> float:
    exc, msg, frames = normalize_trace(trace)
    best = 0.0
    for example in issue.get("examples", [issue["example_trace"]])[:5]:
        other_exc, other_msg, other_frames = normalize_trace(example)
        if exc != other_exc:
            continue
        if frames and other_frames:
            a, b = set(frames[:8]), set(other_frames[:8])
            overlap = len(a & b) / max(1, len(a | b))
            # Require stronger overlap to favor precision; retain several examples for renames.
            score = 0.50 + 0.50 * overlap if overlap >= 0.22 else 0.0
            best = max(best, score)
        elif msg and msg == other_msg:
            best = max(best, 0.75)
    return best


def title_for(trace: str):
    exc, msg, frames = normalize_trace(trace)
    location = frames[0].split(":")[0].split(".")[-1] if frames else "unknown location"
    return f"{exc} in {location}"


def issue_id(key: str):
    return "ISS-" + hashlib.sha1(key.encode()).hexdigest()[:8].upper()


class Categoriser:
    def __init__(self, state_path: Path):
        self.path = state_path
        try:
            self.state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.state = {"seen": {}, "issues": {}, "file_count": 0}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def reset(self):
        self.state = {"seen": {}, "issues": {}, "file_count": 0}
        self.save()

    def process(self, path: Path):
        reports = list(parse_reports(path.read_text(encoding="utf-8", errors="replace")))
        previous_index = self.state["file_count"]
        current_index = previous_index + 1
        by_frame = defaultdict(set)
        by_exception = defaultdict(set)
        user_sets = {}
        for iid, issue in self.state["issues"].items():
            issue["current_reports"] = 0
            issue["current_users"] = []
            examples = issue.get("examples", [issue["example_trace"]])[:5]
            issue["examples"] = examples
            normalized_examples = [normalize_trace(example) for example in examples]
            for normalized in normalized_examples:
                by_exception[normalized[0]].add(iid)
                for frame in set(normalized[2][:8]):
                    by_frame[frame].add(iid)
            user_sets[iid] = set(issue["users"])
        for issue in self.state["issues"].values():
            issue["_previous"] = issue.get("_last_file") == previous_index
            issue["_current"] = False
        added = duplicates = invalid = 0
        for report in reports:
            rid = report["id"]
            if not report["valid"]:
                invalid += 1
                continue
            if rid in self.state["seen"]:
                duplicates += 1
                continue
            trace, fields = report["trace"], report["fields"]
            exception, _, frames = normalize_trace(trace)
            possible = set().union(*(by_frame[f] for f in set(frames[:8]))) if frames else set()
            if not frames:
                possible = by_exception[exception]
            candidates = [(similarity(trace, self.state["issues"][iid]), iid) for iid in possible]
            score, iid = max(candidates, default=(0, ""))
            if score < 0.70:
                key = fingerprint(trace)
                # Collision suffix keeps distinct same-signature issues separate if needed.
                iid = issue_id(key)
                suffix = 1
                while iid in self.state["issues"] and similarity(trace, self.state["issues"][iid]) < 0.66:
                    suffix += 1
                    iid = issue_id(key + f"#{suffix}")
                if iid not in self.state["issues"]:
                    self.state["issues"][iid] = {"id": iid, "title": title_for(trace), "example_trace": trace,
                        "examples": [trace], "reports": [], "users": [], "releases": [], "first": fields["time"], "last": fields["time"], "_last_file": 0,
                        "current_reports": 0, "current_users": []}
                    normalized = normalize_trace(trace)
                    by_exception[normalized[0]].add(iid)
                    user_sets[iid] = set()
                    for frame in set(normalized[2][:8]):
                        by_frame[frame].add(iid)
            issue = self.state["issues"][iid]
            issue["reports"].append({"id": rid, **fields, "trace": trace, "_file": current_index})
            if fields.get("user") and fields["user"] not in user_sets[iid]:
                issue["users"].append(fields["user"])
                user_sets[iid].add(fields["user"])
            issue["current_reports"] += 1
            if fields.get("user") and fields["user"] not in issue["current_users"]:
                issue["current_users"].append(fields["user"])
            if len(issue["examples"]) < 5 and fingerprint(trace) not in {fingerprint(x) for x in issue["examples"]}:
                issue["examples"].append(trace)
                normalized = normalize_trace(trace)
                by_exception[normalized[0]].add(iid)
                for frame in set(normalized[2][:8]):
                    by_frame[frame].add(iid)
            if fields["release"] not in issue["releases"]:
                issue["releases"].append(fields["release"])
            if fields["time"] < issue["first"]:
                issue["first"] = fields["time"]
            if fields["time"] > issue["last"]:
                issue["last"] = fields["time"]
            issue["_last_file"], issue["_current"] = current_index, True
            self.state["seen"][rid] = iid
            added += 1
        self.state["file_count"] = current_index
        for issue in self.state["issues"].values():
            cur, prev = issue.pop("_current", False), issue.pop("_previous", False)
            if cur:
                had_earlier = any(r.get("_file", current_index) < current_index for r in issue["reports"])
                issue["status"] = "ongoing" if prev else ("back" if had_earlier else "new")
            else:
                issue["status"] = "quiet"
        self.save()
        return {"added": added, "duplicates": duplicates, "invalid": invalid}

    def rows(self):
        return sorted(self.state["issues"].values(), key=lambda x: (len(x.get("current_users", [])), x.get("current_reports", 0), len(x["users"]), len(x["reports"])), reverse=True)


def display(app: Categoriser, summary=None):
    if summary:
        print(f"\nFile summary: {summary['added']} added · {summary['duplicates']} duplicates · {summary['invalid']} invalid")
    print("\nISSUES (ranked by distinct users, then report volume)")
    for n, issue in enumerate(app.rows(), 1):
        print(f"{n:>2}. {issue['id']} [{issue.get('status','quiet')}] {issue['title']} — {len(issue['reports'])} reports, {len(issue['users'])} users total; {issue.get('current_reports', 0)} reports, {len(issue.get('current_users', []))} users this file")
        print(f"    First {issue['first']} | Last {issue['last']} | Releases: {', '.join(issue['releases'])}")
        lines = issue["example_trace"].splitlines()
        exception_line = next((line.strip() for line in lines if EXCEPTION.match(line)), lines[0].strip())
        app_frames = [line.strip() for line in lines if FRAME.match(line) and not FRAME.match(line).group(1).startswith(("android.", "java.", "javax.", "kotlin.", "dalvik.", "libcore.", "jdk.", "kotlinx."))]
        print(f"    Example: {exception_line}")
        for frame in app_frames[:2]:
            print(f"             {frame}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="*", type=Path, help="weekly report files, processed in order")
    p.add_argument("--state", type=Path, default=Path(".crash-categoriser-state.json"))
    p.add_argument("--reset", action="store_true", help="clear saved state before processing")
    p.add_argument("--details", metavar="ISSUE_ID", help="show all reports for an issue")
    args = p.parse_args()
    app = Categoriser(args.state)
    if args.reset:
        app.reset()
        print("State reset.")
    if args.details:
        issue = app.state["issues"].get(args.details)
        if not issue:
            print(f"Issue not found: {args.details}", file=sys.stderr); return 2
        print(f"{issue['id']} — {issue['title']} [{issue.get('status','quiet')}]\n")
        for r in issue["reports"]:
            print(f"=== report {r['id']} ===\ntime: {r['time']} | release: {r['release']} | user: {r.get('user','(unknown)')} | device: {r['device']} | crashed: {r['crashed']}\n{r['trace']}\n")
        return 0
    for file in args.files:
        try:
            summary = app.process(file)
        except OSError as e:
            print(f"Could not read {file}: {e}", file=sys.stderr); continue
        print(f"\nProcessed {file}")
        display(app, summary)
    if not args.files and not args.details and not args.reset:
        p.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
