#!/usr/bin/env python3
"""Turn the Kaggle output into build/result (audio.mp3, meta.json, text.txt).

With --failed it writes a failure note instead, so the website can show what happened.
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone

from common import BUILD, FAIL_FILE, die, job_id_from, load_inputs

OUT = BUILD / "out"
RESULT = BUILD / "result"


def main():
    failed = "--failed" in sys.argv
    inputs = load_inputs()
    job_id = job_id_from(inputs)
    text = str(inputs.get("text") or "").replace("\r\n", "\n").strip()

    shutil.rmtree(RESULT, ignore_errors=True)
    RESULT.mkdir(parents=True)

    result = {}
    result_file = OUT / "result.json"
    if result_file.is_file():
        try:
            result = json.loads(result_file.read_text(encoding="utf-8"))
        except ValueError:
            result = {}

    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    user = os.environ.get("KAGGLE_USERNAME", "").strip().lower()

    meta = {
        "job_id": job_id,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "language": str(inputs.get("language") or "he"),
        "preset": str(inputs.get("preset") or "story"),
        "voice": str(inputs.get("voice") or ""),
        "chars": len(text),
        "preview": text[:140],
        "run_url": f"{server}/{repo}/actions/runs/{run_id}" if repo and run_id else "",
        "kaggle_url": f"https://www.kaggle.com/code/{user}/tts-{job_id}" if user else "",
    }

    wav = OUT / "audio.wav"
    if not failed and result.get("status") == "ok" and wav.is_file():
        mp3 = RESULT / "audio.mp3"
        cmd = [
            "ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(wav),
            "-codec:a", "libmp3lame", "-b:a", "96k", "-ac", "1", str(mp3),
        ]
        if subprocess.run(cmd).returncode != 0 or not mp3.is_file():
            die("ffmpeg failed to create the mp3")
        meta.update(
            status="done",
            duration=result.get("duration"),
            elapsed=result.get("elapsed"),
            gpu=result.get("gpu"),
            model=result.get("model"),
            diacritics=result.get("diacritics"),
            warnings=result.get("warnings") or [],
            size=mp3.stat().st_size,
        )
    else:
        reason = result.get("error")
        if not reason and FAIL_FILE.is_file():
            reason = FAIL_FILE.read_text(encoding="utf-8")
        reason = reason or "The run failed. See the Actions log for details."
        meta.update(status="failed", error=str(reason)[-1500:])

    (RESULT / "text.txt").write_text(text, encoding="utf-8")
    (RESULT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Result folder ready: status={meta['status']}")


if __name__ == "__main__":
    main()
