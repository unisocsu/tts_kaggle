"""Shared helpers for the workflow scripts."""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
FAIL_FILE = BUILD / "fail_reason.txt"
JOB_ID_RE = re.compile(r"[a-z0-9]{6,24}")


def die(message, code=1):
    print(f"::error::{message}", flush=True)
    sys.exit(code)


def load_inputs():
    """Workflow inputs come from the event payload (safe: never touches the shell).

    For local testing set TTS_INPUTS_FILE to a JSON file with the same keys.
    """
    event = os.environ.get("GITHUB_EVENT_PATH")
    if event and Path(event).is_file():
        data = json.loads(Path(event).read_text(encoding="utf-8"))
        return data.get("inputs") or {}
    local = os.environ.get("TTS_INPUTS_FILE")
    if local and Path(local).is_file():
        return json.loads(Path(local).read_text(encoding="utf-8"))
    die("No workflow inputs found")


def job_id_from(inputs):
    job_id = str(inputs.get("job_id") or "").strip().lower()
    if not JOB_ID_RE.fullmatch(job_id):
        die("Invalid job_id (expected 6-24 lowercase letters/digits)")
    return job_id
