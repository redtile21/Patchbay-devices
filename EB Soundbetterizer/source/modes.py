"""EB Soundbetterizer voicings: what Amount = 100% means in each mode. gen.py (Nitro) and ref.py (Python) both read this.

Per band (low, mid, high): (depth dB the threshold drops to, ratio, attack ms, release ms, saturation drive dB, EQ dB).
width: extra side level on the high band (0.5 = +50%). clip: drive into the final soft clipper, dB.
"""
F1 = 150.0      # low / mid crossover, Hz
F2 = 2500.0     # mid / high crossover, Hz
CEIL_DB = -0.3  # soft clipper ceiling, dBFS
SAT_BASE = 0.3  # saturator input gain at Amount 0 (th(x * g) / g is nearly linear there)

MODES = [
    {"name": "Glue", "bands": [(18, 2.5, 20, 200, 6, 0.0), (18, 2.5, 15, 160, 6, 0.0), (18, 2.5, 10, 120, 5, 0.0)],
     "width": 0.1, "clip": 1.5},
    {"name": "Punch", "bands": [(20, 4.0, 30, 120, 9, 1.5), (18, 3.0, 25, 100, 6, 0.0), (14, 2.5, 15, 80, 3, 0.5)],
     "width": 0.0, "clip": 2.5},
    {"name": "Air", "bands": [(12, 2.0, 15, 150, 3, 0.0), (16, 2.5, 10, 120, 4, 0.0), (24, 4.0, 3, 60, 9, 2.5)],
     "width": 0.5, "clip": 1.5},
    {"name": "Loud", "bands": [(30, 6.0, 5, 80, 12, 1.0), (30, 6.0, 3, 60, 12, 0.0), (30, 6.0, 1, 40, 12, 1.5)],
     "width": 0.2, "clip": 6.0},
]
