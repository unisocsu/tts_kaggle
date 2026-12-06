#!/usr/bin/env python3
"""Runs on Kaggle (GPU). Reads the job JSON, narrates it with Chatterbox Multilingual, writes audio.wav + result.json.

Usage: worker.py JOB_JSON OUT_DIR
"""
import base64
import json
import os
import re
import sys
import time
import traceback

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

JOB_PATH, OUT_DIR = sys.argv[1], sys.argv[2]
with open(JOB_PATH, encoding="utf-8") as handle:
    JOB = json.load(handle)

START = time.time()
WARNINGS = []

# Starting points for each style. Chatterbox recommends a lower cfg_weight and a higher
# exaggeration for dramatic delivery; tune these after listening to real samples.
PRESETS = {
    "neutral": {"exaggeration": 0.5, "cfg_weight": 0.5, "temperature": 0.8},
    "calm": {"exaggeration": 0.35, "cfg_weight": 0.5, "temperature": 0.7},
    "story": {"exaggeration": 0.65, "cfg_weight": 0.35, "temperature": 0.8},
    "joke": {"exaggeration": 0.8, "cfg_weight": 0.3, "temperature": 0.85},
    "dramatic": {"exaggeration": 0.95, "cfg_weight": 0.25, "temperature": 0.85},
}

DIRECTIVE = re.compile(r"^\s*\[\[\s*([^\]]*?)\s*\]\]\s*$")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?\u2026:;])\s+|\n+")
MAX_CHUNK = 120


def log(*args):
    print(*args, flush=True)


def write_result(**fields):
    data = {"job_id": JOB["job_id"], **fields}
    with open(os.path.join(OUT_DIR, "result.json"), "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)


def parse_plan(text, base_name, overrides):
    """Split the text into paragraphs and [[directives]].

    Directives sit on their own line: [[story]] [[joke]] [[calm]] [[dramatic]] [[neutral]]
    switch the style, [[base]] returns to the style chosen on the site, [[pause 1.5]] adds silence.
    """
    base = dict(PRESETS[base_name])
    base.update(overrides)
    current = base
    plan = []
    buffer = []

    def flush():
        if not buffer:
            return
        block = "\n".join(buffer)
        buffer.clear()
        for paragraph in re.split(r"\n\s*\n", block):
            paragraph = " ".join(paragraph.split())
            if paragraph:
                plan.append(("text", paragraph, current))

    for line in text.split("\n"):
        match = DIRECTIVE.match(line)
        if not match:
            buffer.append(line)
            continue
        flush()
        parts = match.group(1).lower().split()
        if not parts:
            continue
        name = parts[0]
        if name == "pause":
            try:
                seconds = float(parts[1]) if len(parts) > 1 else 1.0
            except ValueError:
                seconds = 1.0
            plan.append(("pause", min(max(seconds, 0.0), 10.0)))
        elif name in PRESETS:
            current = dict(PRESETS[name])
        elif name in ("base", "default"):
            current = base
        else:
            WARNINGS.append(f"unknown directive ignored: {name}")
    flush()
    return plan


def hard_split(sentence, limit):
    parts = []
    while len(sentence) > limit:
        cut = sentence.rfind(",", 0, limit)
        if cut < limit * 0.4:
            cut = sentence.rfind(" ", 0, limit)
        if cut < limit * 0.4:
            cut = limit
        if sentence[cut:cut + 1] == ",":
            piece, sentence = sentence[:cut + 1], sentence[cut + 1:]
        elif sentence[cut:cut + 1] == " ":
            piece, sentence = sentence[:cut], sentence[cut + 1:]
        else:
            piece, sentence = sentence[:cut], sentence[cut:]
        if piece.strip():
            parts.append(piece.strip())
        sentence = sentence.strip()
    if sentence:
        parts.append(sentence)
    return parts


def split_chunks(paragraph):
    """Pack sentences into chunks of at most MAX_CHUNK characters."""
    sentences = []
    for sentence in SENTENCE_SPLIT.split(paragraph):
        sentence = sentence.strip()
        if sentence:
            sentences.extend(hard_split(sentence, MAX_CHUNK))
    chunks, current = [], ""
    for sentence in sentences:
        if current and len(current) + 1 + len(sentence) > MAX_CHUNK:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


def init_diacritics():
    """Download and initialize Dicta's required ONNX model for Hebrew niqqud."""
    import urllib.request

    from dicta_onnx import Dicta
    import chatterbox.models.tokenizers.tokenizer as tokenizer_module

    model_path = "/tmp/dicta-1.0.int8.onnx"
    model_url = (
        "https://github.com/thewh1teagle/dicta-onnx/releases/download/"
        "model-files-v1.0/dicta-1.0.int8.onnx"
    )
    expected_size = 307492637

    if not os.path.isfile(model_path) or os.path.getsize(model_path) != expected_size:
        partial_path = model_path + ".part"
        try:
            os.makedirs(os.path.dirname(model_path), exist_ok=True)
            log("Downloading Hebrew niqqud model (quantized, about 293 MiB)...")
            request = urllib.request.Request(
                model_url,
                headers={"User-Agent": "tts-kaggle/1.0"},
            )
            downloaded = 0
            with urllib.request.urlopen(request, timeout=90) as response:
                with open(partial_path, "wb") as output:
                    while True:
                        block = response.read(1024 * 1024)
                        if not block:
                            break
                        output.write(block)
                        downloaded += len(block)
                        if downloaded % (20 * 1024 * 1024) < 1024 * 1024:
                            log(f"  Dicta model: {downloaded / 1024 / 1024:.0f} MiB")
            if downloaded != expected_size:
                raise RuntimeError(
                    f"Dicta model size mismatch: expected {expected_size} bytes, "
                    f"received {downloaded}"
                )
            os.replace(partial_path, model_path)
        except Exception:
            try:
                if os.path.exists(partial_path):
                    os.remove(partial_path)
            except OSError:
                pass
            raise

    dicta = Dicta(model_path)
    sample = dicta.add_diacritics("שלום עולם")
    log("dicta sample:", sample)
    if sample == "שלום עולם" or not any("\u05b0" <= char <= "\u05c7" for char in sample):
        raise RuntimeError(
            "Dicta loaded, but its test did not produce Hebrew niqqud. "
            "Refusing to generate Hebrew with missing pronunciation marks."
        )

    tokenizer_module._dicta = dicta
    log("DICTA_READY: Hebrew diacritization is enabled")
    return True
def split_failed_chunk(text):
    """Split a failed long chunk at a nearby word boundary."""
    midpoint = len(text) // 2
    candidates = [i for i, char in enumerate(text) if char.isspace()]
    if not candidates:
        return None
    cut = min(candidates, key=lambda i: abs(i - midpoint))
    if cut < 1 or cut >= len(text) - 1:
        return None
    left, right = text[:cut].strip(), text[cut:].strip()
    if not left or not right:
        return None
    return left, right


def clear_alignment_hooks(model):
    """Remove stale Chatterbox alignment hooks from previous generate() calls."""
    transformer = getattr(getattr(model, "t3", None), "tfmr", None)
    layers = getattr(transformer, "layers", None)
    if layers is None:
        return 0

    removed = 0
    for layer in layers:
        attention = getattr(layer, "self_attn", None)
        hooks = getattr(attention, "_forward_hooks", None)
        if hooks:
            removed += len(hooks)
            hooks.clear()
    if removed:
        log(f"ALIGNMENT_HOOKS_CLEARED: removed {removed} stale hook(s)")
    return removed


def install_alignment_none_guard():
    """Avoid a crash when one attention hook did not return an attention tensor."""
    from chatterbox.models.t3.inference.alignment_stream_analyzer import AlignmentStreamAnalyzer

    if getattr(AlignmentStreamAnalyzer, "_tts_none_guard_installed", False):
        return

    original_step = AlignmentStreamAnalyzer.step

    def safe_step(self, logits, next_token=None):
        import torch

        original_attentions = self.last_aligned_attns
        valid_attentions = [
            attention for attention in original_attentions
            if isinstance(attention, torch.Tensor)
        ]
        if not valid_attentions:
            if not getattr(self, "_tts_warned_missing_attn", False):
                log("ALIGNMENT_WARNING: no attention tensors available; skipping alignment checks for this analyzer")
                self._tts_warned_missing_attn = True
            return logits
        if len(valid_attentions) == len(original_attentions):
            return original_step(self, logits, next_token=next_token)

        # Average only the attention maps that were actually returned.
        self.last_aligned_attns = valid_attentions
        try:
            return original_step(self, logits, next_token=next_token)
        finally:
            self.last_aligned_attns = original_attentions

    AlignmentStreamAnalyzer.step = safe_step
    AlignmentStreamAnalyzer._tts_none_guard_installed = True
    log("ALIGNMENT_NONE_GUARD_READY")


def synth(model, text, params, language, depth=0, model_lock=None):
    """Generate a chunk; split and regenerate if Chatterbox ends it unusually early."""
    import numpy as np

    best = None
    expected = max(0.8, len(text) / 12.0)
    min_duration = max(0.45, 0.45 * expected)

    for attempt in range(3):
        temperature = min(1.15, params["temperature"] + 0.05 * attempt)
        # Chatterbox 0.1.7 leaks attention forward-hooks between generate() calls.
        # Also serialize calls per model: the shared thread pool is not GPU-pinned.
        def run_generate():
            clear_alignment_hooks(model)
            try:
                return model.generate(
                    text,
                    language_id=language,
                    exaggeration=params["exaggeration"],
                    cfg_weight=params["cfg_weight"],
                    temperature=temperature,
                )
            finally:
                clear_alignment_hooks(model)

        if model_lock is None:
            wav = run_generate()
        else:
            with model_lock:
                wav = run_generate()
        audio = wav.squeeze().detach().cpu().numpy().astype("float32")
        if audio.ndim != 1:
            audio = audio.reshape(-1)
        duration = len(audio) / model.sr
        best = audio

        if duration >= min_duration:
            if duration > 3.0 * expected + 3.0:
                log(f"  long output {duration:.1f}s for {len(text)} chars; keeping generated audio")
            return audio

        log(
            f"  early stop: {duration:.1f}s for {len(text)} chars "
            f"(attempt {attempt + 1}/3, minimum {min_duration:.1f}s)"
        )

    # A short generation on a long input commonly indicates early EOS/repetition.
    # Regenerate the text in smaller pieces instead of silently accepting missing words.
    parts = split_failed_chunk(text) if depth < 3 and len(text) >= 24 else None
    if parts:
        log(f"  splitting failed chunk ({len(text)} chars) into {len(parts[0])}+{len(parts[1])} chars")
        left = synth(model, parts[0], params, language, depth + 1, model_lock)
        right = synth(model, parts[1], params, language, depth + 1, model_lock)
        gap = np.zeros(int(model.sr * 0.12), dtype="float32")
        return np.concatenate((left, gap, right))

    if len(text) >= 24:
        raise RuntimeError(
            f"Chatterbox repeatedly stopped early on a {len(text)}-character segment; "
            "the segment was not added to the output to avoid silently truncating the narration."
        )

    # Very short phrases can legitimately produce brief audio. Keep the best attempt.
    if best is None or len(best) == 0:
        raise RuntimeError(f"Chatterbox produced no audio for: {text!r}")
    log(f"  warning: keeping short output for a short phrase ({len(text)} chars)")
    return best


def load_model(device, requested_version, supports_version):
    """Load an independent Chatterbox model on the requested GPU."""
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    if supports_version:
        try:
            model = ChatterboxMultilingualTTS.from_pretrained(
                device=device, t3_model=requested_version
            )
            return model, requested_version
        except Exception as error:
            WARNINGS.append(
                f"{device}: model {requested_version} failed to load ({error}); fell back to v2"
            )
            model = ChatterboxMultilingualTTS.from_pretrained(
                device=device, t3_model="v2"
            )
            return model, "v2"

    if requested_version != "v2":
        WARNINGS.append(
            f"{device}: installed Chatterbox build does not support selecting "
            f"{requested_version}; using its default v2 model"
        )
    model = ChatterboxMultilingualTTS.from_pretrained(device=device)
    return model, "v2"


def main():
    import numpy as np
    import soundfile as sf
    import torch
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed

    install_alignment_none_guard()

    if not torch.cuda.is_available():
        raise RuntimeError(
            "No GPU in this Kaggle session. Check that the Kaggle account is phone-verified "
            "and that GPU and Internet are allowed for this kernel."
        )

    gpu_count = torch.cuda.device_count()
    if gpu_count < 2:
        raise RuntimeError(
            f"Two-GPU parallel generation was requested, but PyTorch sees only {gpu_count} GPU(s). "
            "Enable a Kaggle accelerator with two GPUs before running this job."
        )

    # Use exactly two independent model instances, one on each GPU.
    devices = ["cuda:0", "cuda:1"]
    for index, device in enumerate(devices):
        log(f"GPU_{index}:", torch.cuda.get_device_name(index))
    log("GPU_PARALLEL_MODE: enabled; two independent workers")

    language = JOB.get("language", "he")
    diacritics = init_diacritics() if language == "he" else None

    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    import inspect

    version = JOB.get("model", "v3")
    pretrained_params = inspect.signature(
        ChatterboxMultilingualTTS.from_pretrained
    ).parameters
    supports_version = "t3_model" in pretrained_params

    models = []
    actual_version = version
    for index, device in enumerate(devices):
        log(f"Loading Chatterbox model on {device}...")
        model, loaded_version = load_model(device, actual_version, supports_version)
        if index == 0:
            actual_version = loaded_version
        elif loaded_version != actual_version:
            raise RuntimeError(
                f"GPU models loaded different model versions: {actual_version} and {loaded_version}"
            )
        models.append(model)
        log(f"MODEL_READY: {device}; model={loaded_version}")

    # One lock per GPU model prevents two pool threads from entering the same model.
    # Different GPUs still synthesize concurrently.
    model_locks = [threading.Lock() for _ in models]
    log("GPU_MODEL_LOCKS_READY: one independent generation lane per GPU")

    plan = parse_plan(JOB["text"], JOB.get("preset", "story"), JOB.get("overrides") or {})
    if JOB.get("voice_b64"):
        voice_path = "/tmp/voice.flac"
        with open(voice_path, "wb") as handle:
            handle.write(base64.b64decode(JOB["voice_b64"]))
        first = next((item[2] for item in plan if item[0] == "text"), PRESETS["neutral"])
        for index, model in enumerate(models):
            log(f"Preparing reference voice on cuda:{index}...")
            model.prepare_conditionals(voice_path, exaggeration=first["exaggeration"])

    sr = models[0].sr
    if any(model.sr != sr for model in models):
        raise RuntimeError("The two GPU models use different sample rates")
    small_gap = np.zeros(int(sr * 0.18), dtype="float32")
    paragraph_gap = np.zeros(int(sr * 0.55), dtype="float32")

    total = sum(len(split_chunks(item[1])) for item in plan if item[0] == "text")
    log(f"{total} chunks to generate across 2 GPUs")

    # Submit chunks in alternating order to GPU 0 and GPU 1. Futures are then
    # collected in the original text order, so the final narration is never shuffled.
    ordered_parts = []
    futures = []
    done = 0
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="tts-gpu") as pool:
        for item in plan:
            if item[0] == "pause":
                ordered_parts.append(np.zeros(int(sr * item[1]), dtype="float32"))
                continue

            _, paragraph, params = item
            chunks = split_chunks(paragraph)
            for index, chunk in enumerate(chunks):
                gpu_index = len(futures) % 2
                model = models[gpu_index]
                started = time.time()
                future = pool.submit(synth, model, chunk, params, language, model_lock=model_locks[gpu_index])
                futures.append((future, gpu_index, chunk, started))
                ordered_parts.append(future)
                if index < len(chunks) - 1:
                    ordered_parts.append(small_gap)
            ordered_parts.append(paragraph_gap)

        for future in as_completed([entry[0] for entry in futures]):
            entry = next(item for item in futures if item[0] is future)
            _, gpu_index, chunk, started = entry
            audio = future.result()
            done += 1
            log(
                f"GPU_{gpu_index} [{done}/{total}] {len(chunk)} chars -> "
                f"{len(audio) / sr:.1f}s in {time.time() - started:.1f}s"
            )

    pieces = [part.result() if hasattr(part, "result") else part for part in ordered_parts]
    if not pieces:
        raise RuntimeError("Nothing to narrate after parsing the text")

    audio = np.concatenate(pieces)
    peak = float(np.abs(audio).max()) if len(audio) else 0.0
    if peak > 0.98:
        audio = audio * (0.98 / peak)

    sf.write(os.path.join(OUT_DIR, "audio.wav"), audio, sr, subtype="PCM_16")
    write_result(
        status="ok",
        duration=round(len(audio) / sr, 2),
        chunks=total,
        sr=sr,
        model=actual_version,
        diacritics=diacritics,
        gpu=[torch.cuda.get_device_name(0), torch.cuda.get_device_name(1)],
        gpu_count=2,
        gpu_parallel=True,
        elapsed=round(time.time() - START),
        warnings=WARNINGS,
    )
    log("GPU_PARALLEL_COMPLETE: both GPUs generated chunks; audio assembled in original order")
    log("Done.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        trace = traceback.format_exc()
        log(trace)
        write_result(status="error", error=trace[-3000:], warnings=WARNINGS)
        sys.exit(1)
