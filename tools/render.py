"""Headless LSDj renderer: boots the ROM with a save in PyBoy and records audio.

Usage: python render.py ROM SAV OUT.wav|OUT.mp3 [--seconds N] [--shots DIR]

MP3 output needs the optional `lameenc` package.
"""

from __future__ import annotations

import argparse
import io
import wave
from pathlib import Path

import numpy as np
from pyboy import PyBoy

SAMPLE_RATE = 48000
FPS = 59.7275
BOOT_FRAMES = 240


def boot(rom: str, sav: bytes, sound: bool = True) -> PyBoy:
    pb = PyBoy(rom, window="null", ram_file=io.BytesIO(sav), sound_emulated=sound,
               sound_sample_rate=SAMPLE_RATE, sound_volume=100)
    pb.set_emulation_speed(0)
    for _ in range(BOOT_FRAMES):
        pb.tick()
    return pb


def press(pb: PyBoy, button: str, frames: int = 4) -> None:
    pb.button_press(button)
    for _ in range(frames):
        pb.tick()
    pb.button_release(button)
    for _ in range(frames):
        pb.tick()


def record(pb: PyBoy, seconds: float, on_frame=None) -> np.ndarray:
    chunks = []
    for f in range(int(seconds * FPS)):
        pb.tick()
        chunks.append(pb.sound.ndarray.copy())
        if on_frame:
            on_frame(pb, f)
    return np.concatenate(chunks).astype(np.int16)


def normalize(audio: np.ndarray) -> np.ndarray:
    peak = max(1, int(np.abs(audio).max()))
    return (audio.astype(np.float64) * (30000 / peak)).astype(np.int16)


def write_wav(path: str, audio: np.ndarray) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(normalize(audio).tobytes())


def write_mp3(path: str, audio: np.ndarray, kbps: int = 128) -> None:
    import lameenc  # optional dependency, only needed for MP3 output

    enc = lameenc.Encoder()
    enc.set_bit_rate(kbps)
    enc.set_in_sample_rate(SAMPLE_RATE)
    enc.set_channels(2)
    enc.set_quality(2)
    Path(path).write_bytes(enc.encode(normalize(audio).tobytes()) + enc.flush())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("sav")
    ap.add_argument("out")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--shots", help="directory for a screenshot every 10 s")
    args = ap.parse_args()

    pb = boot(args.rom, Path(args.sav).read_bytes())
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
        pb.screen.image.save(shots / "boot.png")
    press(pb, "start")

    def snap(p: PyBoy, f: int) -> None:
        if shots and f % int(FPS * 10) == 0:
            p.screen.image.save(shots / f"t{int(f / FPS):04d}.png")

    audio = record(pb, args.seconds, snap)
    pb.stop(save=False)
    (write_mp3 if args.out.lower().endswith(".mp3") else write_wav)(args.out, audio)
    print(f"wrote {args.out}: {len(audio) / SAMPLE_RATE:.1f} s")


if __name__ == "__main__":
    main()
