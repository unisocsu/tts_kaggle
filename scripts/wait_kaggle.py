#!/usr/bin/env python3
"""Wait for this job's Kaggle kernel to finish, then download its output into build/out."""
import json
import os
import re
import shutil
import subprocess
import time

from common import BUILD, FAIL_FILE, die, job_id_from, load_inputs

POLL_SECONDS = 30
MAX_WAIT = int(os.environ.get("MAX_WAIT_MIN", "110")) * 60


def kaggle(*args):
    proc = subprocess.run(["kaggle", *args], capture_output=True, text=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def kernel_status(ref):
    _, out = kaggle("kernels", "status", ref)
    match = re.search(r'has status "?([^"\n]+)"?', out)
    if not match:
        return "unknown", out.strip()
    raw = match.group(1).strip().lower()
    for word in ("complete", "error", "cancel", "running", "queued"):
        if word in raw:
            return word, raw
    return "unknown", raw


def download(ref, dest):
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for _ in range(3):
        code, out = kaggle("kernels", "output", ref, "-p", str(dest))
        if code == 0:
            return True
        print(out.strip())
        time.sleep(10)
    return False


def read_result(dest):
    path = dest / "result.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def fail(reason):
    BUILD.mkdir(exist_ok=True)
    FAIL_FILE.write_text(reason, encoding="utf-8")
    die(reason)


def main():
    job_id = job_id_from(load_inputs())
    ref = f"{os.environ['KAGGLE_USERNAME'].strip().lower()}/tts-{job_id}"
    dest = BUILD / "out"
    print(f"Watching https://www.kaggle.com/code/{ref}", flush=True)

    start = time.time()
    time.sleep(20)
    last = None
    while time.time() - start < MAX_WAIT:
        state, raw = kernel_status(ref)
        if state != last:
            print(f"[{int(time.time() - start)}s] Kaggle status: {raw}", flush=True)
            last = state
        if state in ("complete", "error", "cancel"):
            got = download(ref, dest)
            result = read_result(dest) if got else None
            if state == "complete" and result and result.get("status") == "ok" and (dest / "audio.wav").is_file():
                print("Kaggle run finished successfully.", flush=True)
                return
            reason = (result or {}).get("error") or f"Kaggle run ended with status '{raw}' and no usable result"
            fail(reason)
        time.sleep(POLL_SECONDS)

    fail(f"Timed out after {MAX_WAIT // 60} minutes waiting for Kaggle")


if __name__ == "__main__":
    main()
