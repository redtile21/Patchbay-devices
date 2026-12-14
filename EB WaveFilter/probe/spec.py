# name, identifier, min, max, default, digits, tooltip, nitro port name
SPEC = {
    "keywords": "elodea blackstar EB wavefilter probe test",
    "decimals": [
        ("Position", "POSITION", 0.0, 1.0, 0.0, 3, "Position in the wavetable (0..1, as the table view expects)", "position"),
    ],
    "choices": [
        ("Read", "READ", ("Read: table", "Read: audio in"), 0,
         "What the header and bars read: the wavetable (Bitwig's wavetable LFO, swept by Nitro through one cycle every 2048 samples), or the track's audio", "read"),
        ("Listen", "LISTEN", ("Out: audio in", "Out: table"), 0,
         "What the device outputs: the track's audio, or the swept table (a low buzz at sample rate / 2048). Turn the track down first", "listen"),
    ],
    "cols": 1, "display_w": 64, "display_h": 51, "table_h": 26,
    "knob_pos": [(0, 0)], "chooser_col": [(0, 39), (0, 45)], "free_labels": [],
    "knob_size": 1, "knob_w": 15, "knob_h": 12, "pitch_x": 16, "pitch_y": 12, "row0": 2,
    "chooser_style": 0, "meters": {"in": True}, "vectors": 2, "revision": 7,
}
