"""Write bitwig-project.json from spec.py (keeps the control contract in sync)."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from spec import SPEC
import meta
project = {
    "schemaVersion": 1, "projectId": meta.PROJECT_ID, "name": meta.NAME, "surface": "device",
    "target": {"bitwigVersion": "6.1.3", "platform": "windows-x86_64"},
    "identity": {"uuid": meta.UUID, "creator": "Elodea Blackstar", "category": "Audio FX"},
    "presentation": {"type": "audio-fx", "description": meta.DESCRIPTION},
    "sources": {"nitro": [meta.NITRO], "sksl": ["panel.sksl"]},
    "adapter": {"type": "external-builder", "argv": ["python", "{workspace}/build.py", "--out", "{output}"]},
    "output": {"path": f"build/windows-6.1.3/{meta.NAME}.bwdevice", "libraryPath": f"{meta.NAME}.bwdevice"},
    # source-document: the hybrid profile accepts only linear knobs (patchbay-mods docs/solved-problems.md)
    "preflight": {"profile": "source-document", **SPEC.get("preflight_extra", {})},
}
(HERE / "bitwig-project.json").write_text(json.dumps(project, indent=2) + "\n")
overlay = {"extends": "bitwig-project.json", "target": {"bitwigVersion": "6.1.10", "platform": "macos-arm64"},
           "output": {"path": f"build/macos-6.1.10/{meta.NAME}.bwdevice", "libraryPath": f"{meta.NAME}.bwdevice"}}
(HERE / "bitwig-project.macos-6.1.10.json").write_text(json.dumps(overlay, indent=2) + "\n")
