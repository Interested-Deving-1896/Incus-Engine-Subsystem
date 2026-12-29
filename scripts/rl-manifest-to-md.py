#!/usr/bin/env python3
"""
Renders a rate-limit manifest JSON file as a Markdown table row per entry.
Used by rate-limit-rerun.yml to avoid inline f-strings with backticks
that confuse YAML parsers.

Usage: python3 rl-manifest-to-md.py <manifest.json>
"""
import json
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/rl-manifest.json"
with open(path, encoding="utf-8") as f:
    entries = json.load(f)

if not isinstance(entries, list):
    raise SystemExit("manifest must be a JSON array")

for entry in entries:
    if not isinstance(entry, dict):
        raise SystemExit("each manifest entry must be an object")
    try:
        reset_in_sec = int(entry["reset_in_sec"])
        workflow = str(entry["workflow"])
        run_id = int(entry["run_id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"invalid manifest entry: {exc}")
    mins, secs = divmod(reset_in_sec, 60)
    print(f"| {run_id} | `{workflow}` | {mins}m {secs}s |")
