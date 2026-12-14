"""Quick check of the EB WaveFilter core idea (design stage, not the device's DSP).

A bank of 0 dB-peak bandpass filters, band k at k x Frequency with gain |X_k| (the frame's k-th harmonic), should
reproduce the frame's harmonic levels as a magnitude response. Checks: level error at the harmonics, and the
bank's peak gain, for plain and alternating band polarity, over the bandwidths the Resonance knob would cover.
Run: uv run --with numpy python bank_check.py
"""
import numpy as np

FS, F, K = 48000.0, 200.0, 64
f = np.geomspace(20, 20000, 4000)
z = np.exp(2j * np.pi * f / FS)


def bandpass(fc, q, z=z):
    """RBJ constant-0-dB-peak bandpass, evaluated at the points z (default: the plotting grid)."""
    w = 2 * np.pi * fc / FS
    a = np.sin(w) / (2 * q)
    return (a - a / z**2) / ((1 + a) - 2 * np.cos(w) / z + (1 - a) / z**2)


def bank(g, bw_over_spacing, alternate, z=z):
    h = 0
    for k in range(1, K + 1):
        fc = k * F
        if fc > 0.45 * FS:
            break
        sign = (-1) ** k if alternate else 1
        h = h + sign * g[k - 1] * bandpass(fc, fc / (bw_over_spacing * F), z)
    return h


k = np.arange(1, K + 1)
tables = {
    "saw": 1 / k,
    "square": np.where(k % 2 == 1, 1 / k, 0),
    "flat": np.ones(K),
    "vowel": np.exp(-(((k - 3) / 2.0) ** 2)) + 0.5 * np.exp(-(((k - 12) / 3.0) ** 2)) + 0.01,
}
z_centres = np.exp(2j * np.pi * F * np.arange(1, 40) / FS)  # exactly at the harmonics
print("table   bandwidth  polarity     peak   max error at harmonics (levels above -26 dB)")
for name, g in tables.items():
    g = g / g.max()
    target = 20 * np.log10(np.maximum(g[:39], 1e-4))
    keep = g[:39] > 0.05
    for bw in (1.0, 0.7, 0.5, 0.3, 1 / 75):
        for alt in (False, True):
            m = 20 * np.log10(abs(bank(g, bw, alt)) + 1e-12)
            at = 20 * np.log10(abs(bank(g, bw, alt, z_centres)) + 1e-12)
            err = np.max(abs(at - target)[keep])
            print(f"{name:7} {bw:5.3f}xF   {'alternate' if alt else 'plain    '}  {m.max():+5.1f} dB  {err:5.1f} dB")
