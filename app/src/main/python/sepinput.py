"""Synthetic input for the vocals-separation timing test (shared by the app and CI's reference run).

Shape and rate follow the desktop app's separate.py: one window of 7.8 s at 44.1 kHz, stereo,
fed to the model as "mix" with shape (1, 2, N_SAMPLES). Noise + a 440 Hz sine: only time and memory matter.
"""
import numpy as np

SAMPLE_RATE = 44100
N_SAMPLES = int(7.8 * SAMPLE_RATE)  # 343980
VOCALS = 3  # stems come out as drums, bass, other, vocals


def make():
    rng = np.random.default_rng(0)
    t = np.arange(N_SAMPLES, dtype=np.float64) / SAMPLE_RATE
    x = 0.1 * rng.standard_normal((2, N_SAMPLES)) + 0.3 * np.sin(2 * np.pi * 440.0 * t)
    return x.astype(np.float32)[np.newaxis]


def chunks_for(seconds):
    """Number of model windows separate.py runs for a song of this length (25% overlap)."""
    total = int(seconds * SAMPLE_RATE)
    stride = N_SAMPLES - N_SAMPLES // 4
    return max(1, (total + stride - 1) // stride)
