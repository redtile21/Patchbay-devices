"""EB Sphere's panel as the hardware faceplate draws it (devices/common/retro.py): positions in grid units, 53 high."""
RETRO = {
    "width": 183,
    "window": (3, 4, 52, 45),                                       # the room in 3D
    "extra_windows": [(59, 8, 39, 39), (102, 8, 8, 39)],            # from above; height. panel.sksl tells them by shape
    "grooves": [(112.5, 1, 112.5, 52), (153.5, 1, 153.5, 52)],
    "text": [(78.5, 3.6, 2.1, "FRONT"), (78.5, 49.3, 2.1, "BACK"), (106, 3.6, 2.1, "UP"), (106, 49.3, 2.1, "DOWN")],
    "knobs": {
        "POS_X": {"x": 114, "y": 4, "size": 2, "caption": "LEFT/RIGHT", "caption_y": 18.4, "caption_h": 2.4, "marks": ("L", "", "R")},
        "POS_Y": {"x": 133, "y": 4, "size": 2, "caption": "BACK/FRONT", "caption_y": 18.4, "caption_h": 2.4, "marks": ("BACK", "", "FRONT")},
        "POS_Z": {"x": 114, "y": 29, "size": 2, "caption": "DOWN/UP", "caption_y": 43.4, "caption_h": 2.4, "marks": ("DOWN", "", "UP")},
        "NEAR_FAR": {"x": 133, "y": 29, "size": 2, "caption": "NEAR/FAR", "caption_y": 43.4, "caption_h": 2.4, "marks": ("NEAR", "", "FAR")},
        "ROOM": {"x": 155, "y": 5, "size": 1, "caption": "ROOM", "caption_y": 14.7, "caption_h": 2.1, "marks": ("0", "", "100")},
        "WIDTH": {"x": 169, "y": 5, "size": 1, "caption": "WIDTH", "caption_y": 14.7, "caption_h": 2.1, "marks": ("0", "", "100")},
        "FADE": {"x": 155, "y": 23, "size": 1, "caption": "FADE", "caption_y": 32.7, "caption_h": 2.1, "marks": ("0", "", "100")},
        "OUTPUT": {"x": 169, "y": 23, "size": 1, "caption": "OUTPUT", "caption_y": 32.7, "caption_h": 2.1, "marks": ("-24", "", "+12")},
    },
    "lamps": {"SPEAKERS": {"rect": (156, 40, 25, 9), "at": (160.5, 44.5), "caption": "SPEAKERS", "caption_at": (164, 43.4)}},
}
