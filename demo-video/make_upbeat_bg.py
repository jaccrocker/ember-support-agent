#!/usr/bin/env python3
"""Original upbeat, positive background track for the demo video (no samples).

118 BPM, G major (G D Em C), four on the floor kick, offbeat hats, clap on 2 and 4,
bouncing bass, plucked arpeggio, soft pad and a bell hook. Drums enter at bar 5 and
drop out for two bars every 16 bars so it breathes. Built from sine and noise only.

Usage: uv run --with numpy python3 -I make_upbeat_bg.py OUT.wav SECONDS
Then:  ffmpeg -y -i OUT.wav -c:a libmp3lame -b:a 192k OUT.mp3
"""
import sys
import wave

import numpy as np

SR = 48000
BPM = 118
BEAT = 60 / BPM
BAR = 4 * BEAT
TARGET_RMS_DB = -22.0
# root MIDI (bass), chord tones for arp/pad, hook notes (G major pentatonic-ish)
PROG = [
    (43, [55, 59, 62, 67], [74, 71, 74, 79]),   # G
    (38, [57, 62, 66, 69], [74, 73, 74, 78]),   # D
    (40, [55, 59, 64, 67], [71, 74, 71, 76]),   # Em
    (36, [55, 60, 64, 67], [72, 76, 72, 79]),   # C
]
rng = np.random.default_rng(11)


def hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def place(buf, start, sig, gain=1.0, pan=0.0):
    i = int(start * SR)
    if i >= buf.shape[1]:
        return
    sig = sig[: buf.shape[1] - i]
    buf[0, i:i + len(sig)] += sig * gain * (1 - max(pan, 0))
    buf[1, i:i + len(sig)] += sig * gain * (1 + min(pan, 0))


def pluck(n, dur, bright=0.5):
    t = np.arange(int(dur * SR)) / SR
    f = hz(n)
    env = np.exp(-t * 7.0) * np.clip(t / 0.004, 0, 1)
    s = np.sin(2 * np.pi * f * t) + bright * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 12) + 0.15 * np.sin(2 * np.pi * 3 * f * t)
    return s * env


def bell(n, dur=1.1):
    t = np.arange(int(dur * SR)) / SR
    f = hz(n)
    env = np.exp(-t * 3.2) * np.clip(t / 0.003, 0, 1)
    return (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * 2.76 * f * t) * np.exp(-t * 5) + 0.25 * np.sin(2 * np.pi * 4 * f * t)) * env


def bass(n, dur):
    t = np.arange(int(dur * SR)) / SR
    f = hz(n)
    env = np.exp(-t * 4.5) * np.clip(t / 0.006, 0, 1)
    return (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t)) * env


def kick():
    t = np.arange(int(0.28 * SR)) / SR
    f = 45 + 95 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 11)


def hat(open_=False):
    d = 0.16 if open_ else 0.045
    t = np.arange(int(d * SR)) / SR
    n = np.diff(rng.standard_normal(len(t) + 1))
    return n * np.exp(-t * (22 if open_ else 90))


def clap():
    t = np.arange(int(0.16 * SR)) / SR
    n = rng.standard_normal(len(t))
    n = n - np.convolve(n, np.ones(8) / 8, mode="same")
    env = np.exp(-t * 26) + 0.5 * np.exp(-((t - 0.012) ** 2) / 3e-5)
    return n * env


def pad(notes, dur):
    t = np.arange(int(dur * SR)) / SR
    env = np.clip(t / 0.35, 0, 1) * np.clip((dur - t) / 0.35, 0, 1)
    s = sum(np.sin(2 * np.pi * hz(n) * t + rng.uniform(0, 6.28)) for n in notes) / len(notes)
    return s * env


def main():
    out, seconds = sys.argv[1], float(sys.argv[2])
    buf = np.zeros((2, int(SR * seconds)))
    bars = int(seconds / BAR) + 1
    for b in range(bars):
        t0 = b * BAR
        root, chord, hook = PROG[b % 4]
        drums_on = b >= 4 and (b % 16) not in (14, 15)
        place(buf, t0, pad([n - 12 for n in chord[1:]] + [chord[0]], BAR + 0.05), 0.22)
        # bass: root on 1, octave bounce on the "and" of 2 and 3, push into the next bar
        for beat, off in ((0, 0), (1.5, 12), (2, 0), (3.5, 12)):
            place(buf, t0 + beat * BEAT, bass(root + off, BEAT * 0.9), 0.55)
        # eighth note arpeggio, alternating sides
        for i in range(8):
            n = chord[[0, 1, 2, 3, 2, 1, 2, 3][i]] + (12 if i % 4 == 3 else 0)
            place(buf, t0 + i * BEAT / 2, pluck(n, 0.45), 0.34 if i % 2 == 0 else 0.26, pan=-0.35 if i % 2 else 0.35)
        # bell hook on beats 1, 2.5, 3, 4 of every second bar, every bar once drums are in
        if b >= 2 and (drums_on or b % 2 == 0):
            for beat, k in ((0, 0), (1.5, 1), (2, 2), (3, 3)):
                place(buf, t0 + beat * BEAT, bell(hook[k]), 0.2, pan=0.15)
        if drums_on:
            for beat in range(4):
                place(buf, t0 + beat * BEAT, kick(), 0.8)
                place(buf, t0 + beat * BEAT + BEAT / 2, hat(open_=(beat == 3)), 0.17)
            for beat in (1, 3):
                place(buf, t0 + beat * BEAT, clap(), 0.3)
    t = np.arange(buf.shape[1]) / SR
    buf *= np.clip(t / 1.5, 0, 1) * np.clip((seconds - t) / 3, 0, 1)
    buf *= 10 ** (TARGET_RMS_DB / 20) / np.sqrt((buf ** 2).mean())
    buf = np.tanh(buf * 1.2) / np.tanh(1.2) * 0.9
    pcm = (buf.T * 32767).astype("<i2")
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


main()
