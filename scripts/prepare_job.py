#!/usr/bin/env python3
"""Validate the workflow inputs and build the Kaggle kernel folder (build/kernel)."""
import base64
import json
import os
import shutil
import subprocess
from pathlib import Path

from common import BUILD, ROOT, die, job_id_from, load_inputs

MAX_CHARS = 60000
VOICES = ROOT / "voices"
AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
PRESETS = {"neutral", "calm", "story", "joke", "dramatic"}
LANGS = {
    "ar", "da", "de", "el", "en", "es", "fi", "fr", "he", "hi", "it", "ja",
    "ko", "ms", "nl", "no", "pl", "pt", "ru", "sv", "sw", "tr", "zh",
}


def number(inputs, name, low, high):
    raw = str(inputs.get(name) or "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        die(f"{name} must be a number")
    if not low <= value <= high:
        die(f"{name} must be between {low} and {high}")
    return value


def prepare_voice(name):
    """Convert an optional reference voice to a small mono FLAC and return it as base64."""
    if not name:
        return None
    path = (VOICES / name).resolve()
    if path.parent != VOICES.resolve() or not path.is_file() or path.suffix.lower() not in AUDIO_EXT:
        die(f"Voice file not found in voices/: {name}")
    target = BUILD / "voice.flac"
    cmd = [
        "ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(path),
        "-t", "12", "-ac", "1", "-ar", "24000", "-c:a", "flac", str(target),
    ]
    if subprocess.run(cmd).returncode != 0:
        die("ffmpeg could not read the voice file")
    data = target.read_bytes()
    if len(data) > 900_000:
        die("Voice sample is too large after conversion")
    return base64.b64encode(data).decode("ascii")


def main():
    inputs = load_inputs()
    job_id = job_id_from(inputs)

    text = str(inputs.get("text") or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        die("The text is empty")
    if len(text) > MAX_CHARS:
        die(f"The text is too long ({len(text)} > {MAX_CHARS} characters)")

    language = str(inputs.get("language") or "he").strip().lower()
    if language not in LANGS:
        die(f"Unsupported language: {language}")

    preset = str(inputs.get("preset") or "story").strip().lower()
    if preset not in PRESETS:
        die(f"Unknown preset: {preset}")

    overrides = {
        "exaggeration": number(inputs, "exaggeration", 0.25, 2.0),
        "cfg_weight": number(inputs, "cfg_weight", 0.0, 1.0),
        "temperature": number(inputs, "temperature", 0.3, 1.5),
    }
    overrides = {key: value for key, value in overrides.items() if value is not None}

    user = os.environ.get("KAGGLE_USERNAME", "").strip().lower()
    if not user:
        die("KAGGLE_USERNAME is empty")

    BUILD.mkdir(exist_ok=True)
    kernel_dir = BUILD / "kernel"
    shutil.rmtree(kernel_dir, ignore_errors=True)
    kernel_dir.mkdir(parents=True)

    job = {
        "job_id": job_id,
        "text": text,
        "language": language,
        "preset": preset,
        "overrides": overrides,
        "model": "v3",
        "voice_b64": prepare_voice(str(inputs.get("voice") or "").strip()),
    }
    job_b64 = base64.b64encode(json.dumps(job, ensure_ascii=False).encode("utf-8")).decode("ascii")
    worker_b64 = base64.b64encode((ROOT / "kaggle" / "worker.py").read_bytes()).decode("ascii")

    template = (ROOT / "kaggle" / "bootstrap.py").read_text(encoding="utf-8")
    script = template.replace("__JOB_B64__", job_b64).replace("__WORKER_B64__", worker_b64)
    (kernel_dir / "script.py").write_text(script, encoding="utf-8")

    metadata = {
        "id": f"{user}/tts-{job_id}",
        "title": f"tts-{job_id}",
        "code_file": "script.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": "true",
        "enable_gpu": "true",
        "enable_internet": "true",
        "machine_shape": "NvidiaTeslaT4",
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
    }
    (kernel_dir / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Kernel prepared: {metadata['id']} ({len(text)} chars, preset={preset}, lang={language})")


if __name__ == "__main__":
    main()
