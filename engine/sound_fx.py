"""Zero-asset procedural SFX synthesizer (pure NumPy + stdlib wave + Windows winsound).

Synthesizes crisp 16-bit PCM WAV buffers in memory on startup (<15 ms, zero external audio files)
with non-blocking Windows playback from temporary WAV files. Headless runs stay silent.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path
import time
import wave

import numpy as np

try:
    import winsound as _winsound
except ImportError:  # pragma: no cover - Linux / macOS / headless CI
    _winsound = None


SAMPLE_RATE = 22050


def _encode_wav_bytes(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> bytes:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _synth_wheel_klang() -> bytes:
    """Metallic Dharma Wheel KLANG (inharmonic bronze bell overtones)."""
    t = np.linspace(0.0, 0.55, int(SAMPLE_RATE * 0.55), dtype=np.float32)
    sig = (
        0.55 * np.sin(2.0 * np.pi * 520.0 * t) * np.exp(-6.5 * t)
        + 0.35 * np.sin(2.0 * np.pi * 1085.0 * t) * np.exp(-9.0 * t)
        + 0.25 * np.sin(2.0 * np.pi * 1840.0 * t) * np.exp(-14.0 * t)
        + 0.18 * np.sin(2.0 * np.pi * 265.0 * t) * np.exp(-4.5 * t)
    )
    return _encode_wav_bytes(sig * 0.75)


def _synth_slash() -> bytes:
    """Sharp high-velocity air-tearing slash."""
    rng = np.random.default_rng(7)
    n = int(SAMPLE_RATE * 0.18)
    t = np.linspace(0.0, 0.18, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    # High-pass emphasis via first difference + downward frequency sweep
    hp = np.diff(noise, prepend=0.0)
    sweep = np.sin(2.0 * np.pi * (1400.0 * np.exp(-11.0 * t)) * t)
    env = np.exp(-18.0 * t) * np.minimum(1.0, t / 0.008)
    return _encode_wav_bytes((0.55 * hp + 0.45 * sweep) * env * 0.8)


def _synth_black_flash() -> bytes:
    """Sub-bass impact punch + high-voltage electric crackle."""
    rng = np.random.default_rng(19)
    n = int(SAMPLE_RATE * 0.42)
    t = np.linspace(0.0, 0.42, n, dtype=np.float32)
    bass = np.sin(2.0 * np.pi * (130.0 * np.exp(-7.5 * t) + 38.0) * t) * np.exp(-7.0 * t)
    crackle = (rng.standard_normal(n).astype(np.float32) * (rng.random(n) > 0.72)) * np.exp(-10.0 * t)
    ring = np.sin(2.0 * np.pi * 920.0 * t) * np.exp(-14.0 * t) * 0.25
    return _encode_wav_bytes((0.75 * bass + 0.45 * crackle + ring) * 0.85)


def _synth_collapse() -> bytes:
    """Deep seismic boom + crumbling concrete rumble."""
    rng = np.random.default_rng(42)
    n = int(SAMPLE_RATE * 0.52)
    t = np.linspace(0.0, 0.52, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    # Simple moving-average low-pass for deep rubble rumble
    kernel = np.ones(14, dtype=np.float32) / 14.0
    rumble = np.convolve(noise, kernel, mode="same")
    boom = np.sin(2.0 * np.pi * (85.0 * np.exp(-5.0 * t) + 28.0) * t) * np.exp(-4.5 * t)
    env = np.exp(-4.2 * t)
    return _encode_wav_bytes((0.7 * boom + 0.8 * rumble * env) * 0.85)


def _synth_domain() -> bytes:
    """Ominous deep resonant sub-hum for Domain Expansion."""
    n = int(SAMPLE_RATE * 0.65)
    t = np.linspace(0.0, 0.65, n, dtype=np.float32)
    env = np.minimum(1.0, t / 0.06) * np.exp(-2.8 * t)
    sig = (
        0.55 * np.sin(2.0 * np.pi * 62.0 * t)
        + 0.35 * np.sin(2.0 * np.pi * 93.0 * t)
        + 0.20 * np.sin(2.0 * np.pi * 124.5 * t)
    ) * env
    return _encode_wav_bytes(sig * 0.8)


def _synth_fuga() -> bytes:
    """Roaring thermobaric fire / Hollow Purple plasma blast."""
    rng = np.random.default_rng(99)
    n = int(SAMPLE_RATE * 0.48)
    t = np.linspace(0.0, 0.48, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    kernel = np.ones(7, dtype=np.float32) / 7.0
    whoosh = np.convolve(noise, kernel, mode="same") * np.minimum(1.0, t / 0.04) * np.exp(-4.5 * t)
    sub = np.sin(2.0 * np.pi * (110.0 * np.exp(-4.0 * t) + 32.0) * t) * np.exp(-4.0 * t)
    return _encode_wav_bytes((0.65 * sub + 0.75 * whoosh) * 0.85)


class ProceduralSoundBank:
    """Lazy-initialized in-memory WAV sound bank with per-sound cooldown throttling."""

    def __init__(self, *, enabled: bool = True):
        self.enabled = bool(enabled)
        self._clips: dict[str, bytes] = {}
        self._last_played: dict[str, float] = {}
        self._tmp = None

    def close(self):
        if self._tmp is not None:
            try:
                _winsound.PlaySound(None, 0)
            except (RuntimeError, OSError):
                pass
            self._tmp.cleanup()
            self._tmp = None
        self._last_played.clear()


    def ensure_loaded(self):
        if self._clips:
            return
        self._clips = {
            "wheel_klang": _synth_wheel_klang(),
            "slash": _synth_slash(),
            "black_flash": _synth_black_flash(),
            "collapse": _synth_collapse(),
            "domain": _synth_domain(),
            "fuga": _synth_fuga(),
        }

    def clip_names(self) -> tuple[str, ...]:
        self.ensure_loaded()
        return tuple(self._clips.keys())

    def get_wav(self, name: str) -> bytes | None:
        self.ensure_loaded()
        return self._clips.get(name)

    def play(self, name: str, *, cooldown: float = 0.09) -> bool:
        if not self.enabled:
            return False
        self.ensure_loaded()
        wav = self._clips.get(name)
        if wav is None:
            return False
        now = time.monotonic()
        if now - self._last_played.get(name, float("-inf")) < float(cooldown):
            return False
        self._last_played[name] = now
        if _winsound is not None:
            try:
                if self._tmp is None:
                    self._tmp = tempfile.TemporaryDirectory(prefix="sunfall-sound-")
                path = Path(self._tmp.name) / f"{name}.wav"
                if not path.exists():
                    path.write_bytes(wav)
                _winsound.PlaySound(
                    str(path),
                    _winsound.SND_FILENAME | _winsound.SND_ASYNC | _winsound.SND_NODEFAULT,
                )
            except (RuntimeError, OSError):
                return False
        return True


DEFAULT_SOUND_BANK = ProceduralSoundBank(enabled=False)


def play(name: str, *, cooldown: float = 0.09) -> bool:
    return DEFAULT_SOUND_BANK.play(name, cooldown=cooldown)
