"""Optional local offline neural TTS (Piper ONNX) and Windows W3C SSML audio synthesis for GLOSS spoken artifacts."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any
import wave

DEFAULT_VOICE_DIR = Path(".gloss_cache") / "voices"


def find_local_piper_voice(voice_model: Path | None = None, *, search_dir: Path | None = None) -> Path | None:
    """Locate an existing local Piper `.onnx` voice model (never performs network downloads)."""
    if voice_model is not None:
        return voice_model if voice_model.exists() else None
    vdir = search_dir or DEFAULT_VOICE_DIR
    if not vdir.exists():
        return None
    for cand in sorted(vdir.glob("*.onnx")):
        if Path(f"{cand}.json").exists():
            return cand
    return None


def _pause_sec_for_clause(text: str, verbosity: str) -> float:
    scale = 0.75 if verbosity == "compact" else (1.25 if verbosity in {"expanded", "debug"} else 1.0)
    if text.startswith("Let "):
        base = 0.22
    elif text.startswith("Assume "):
        base = 0.30
    elif text.startswith("Then "):
        base = 0.38
    else:
        base = 0.30
    return base * scale


def synthesize_with_piper(
    rendering_artifact: dict[str, Any],
    output_wav: Path,
    *,
    voice_model: Path,
    length_scale: float = 1.06,
) -> dict[str, Any]:
    """Synthesize natural offline neural WAV audio clause-by-clause with tiered mathematical pauses via Piper ONNX."""
    from piper import PiperVoice
    from piper.config import SynthesisConfig

    voice = PiperVoice.load(str(voice_model))
    syn_cfg = SynthesisConfig(length_scale=length_scale)
    speech = rendering_artifact.get("speech") or {}
    verbosity = str(speech.get("verbosity") or "standard")
    clauses = [c["text"].strip() for c in (rendering_artifact.get("clauses") or []) if c.get("text", "").strip()]
    if not clauses:
        clauses = [str(speech.get("plain_text") or rendering_artifact.get("text") or "")]

    sample_rate = int(voice.config.sample_rate)
    sample_width = 2
    channels = 1
    pcm_chunks: list[bytes] = []

    for cl_text in clauses:
        for chunk in voice.synthesize(cl_text, syn_config=syn_cfg):
            pcm_chunks.append(chunk.audio_int16_bytes)
        pause_frames = int(sample_rate * _pause_sec_for_clause(cl_text, verbosity))
        pcm_chunks.append(b"\x00" * (pause_frames * sample_width * channels))

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_pcm = b"".join(pcm_chunks)
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(raw_pcm)

    duration_sec = round(len(raw_pcm) / float(sample_rate * sample_width * channels), 3)
    return {
        "engine": "piper",
        "voice_model": voice_model.name,
        "offline": True,
        "wav_path": str(output_wav.resolve()),
        "sample_rate": sample_rate,
        "duration_sec": duration_sec,
        "bytes": output_wav.stat().st_size,
    }


def synthesize_with_windows_sapi(
    rendering_artifact: dict[str, Any],
    output_wav: Path,
) -> dict[str, Any]:
    """Synthesize offline WAV audio from GLOSS W3C SSML 1.0 using Windows built-in System.Speech."""
    if sys.platform != "win32":
        raise RuntimeError("Windows SAPI synthesizer is only available on Windows.")
    speech = rendering_artifact.get("speech") or {}
    ssml = str(speech.get("ssml") or "")
    if not ssml:
        raise ValueError("RenderingArtifact does not contain a speech.ssml block (use mode='spoken').")

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if not pwsh:
        raise RuntimeError("PowerShell not found for Windows SAPI synthesis.")

    env = dict(os.environ)
    env["GLOSS_SSML_INPUT"] = ssml
    env["GLOSS_WAV_OUT"] = str(output_wav.resolve())
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.SetOutputToWaveFile($env:GLOSS_WAV_OUT); "
        "$s.SpeakSsml($env:GLOSS_SSML_INPUT); "
        "$s.Dispose()"
    )
    proc = subprocess.run([pwsh, "-NoProfile", "-Command", ps_script], env=env, capture_output=True, text=True, timeout=60.0)
    if proc.returncode != 0:
        raise RuntimeError(f"Windows SAPI synthesis failed: {proc.stderr.strip()}")

    with wave.open(str(output_wav), "rb") as wf:
        sr = wf.getframerate()
        dur = round(wf.getnframes() / float(sr), 3)
    return {
        "engine": "sapi",
        "voice_model": "windows-system-speech",
        "offline": True,
        "wav_path": str(output_wav.resolve()),
        "sample_rate": sr,
        "duration_sec": dur,
        "bytes": output_wav.stat().st_size,
    }


def synthesize_audio(
    rendering_artifact: dict[str, Any],
    output_wav: Path,
    *,
    engine: str = "auto",
    voice_model: Path | None = None,
    length_scale: float = 1.06,
) -> dict[str, Any]:
    """Synthesize offline WAV audio from a GLOSS spoken `RenderingArtifact`.
    Uses local neural `piper` when installed with a cached `.onnx` voice, falling back to `sapi` on Windows.
    """
    if engine not in {"auto", "piper", "sapi"}:
        raise ValueError(f"Unsupported TTS engine {engine!r}; expected 'auto', 'piper', or 'sapi'.")

    if engine in {"auto", "piper"}:
        model_path = find_local_piper_voice(voice_model)
        if model_path is not None:
            try:
                return synthesize_with_piper(
                    rendering_artifact,
                    output_wav,
                    voice_model=model_path,
                    length_scale=length_scale,
                )
            except ImportError:
                if engine == "piper":
                    raise
        elif engine == "piper":
            raise FileNotFoundError(
                "No local Piper .onnx voice model found (pass --voice-model or place a voice in .gloss_cache/voices/)."
            )

    return synthesize_with_windows_sapi(rendering_artifact, output_wav)
