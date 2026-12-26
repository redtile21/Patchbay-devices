"""EB Sphere's presets: anything left out stays at the device's default. OUTPUT is set so each is about as loud as the
sound going in (test_presets.py), so switching presets moves the sound without changing its level much."""
PRESETS = {
    "Init": {},
    "Whisper Close": {"POS_X": 55, "POS_Y": 20, "POS_Z": 0, "NEAR_FAR": 0, "ROOM": 10, "WIDTH": 0, "FADE": 30, "OUTPUT": -5},
    "Behind You": {"POS_Y": -70, "NEAR_FAR": 35, "ROOM": 35, "WIDTH": 40, "OUTPUT": 3},
    "Overhead": {"POS_Y": 15, "POS_Z": 90, "NEAR_FAR": 35, "ROOM": 30, "WIDTH": 40, "OUTPUT": 2},
    "Far Hall": {"POS_Y": 100, "NEAR_FAR": 80, "ROOM": 75, "WIDTH": 50, "FADE": 40, "OUTPUT": 7},
    "Wide Room": {"POS_Y": 60, "NEAR_FAR": 45, "ROOM": 50, "WIDTH": 100, "OUTPUT": 2.5},
}
