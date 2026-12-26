"""Write bitwig-project.json for EB Sphere (target: macOS, Bitwig 6.1.10)."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import meta
project = {
    "schemaVersion": 1, "projectId": meta.PROJECT_ID, "name": meta.NAME, "surface": "device",
    "target": {"bitwigVersion": "6.1.10", "platform": "macos-arm64"},
    "identity": {"uuid": meta.UUID, "creator": "Elodea Blackstar", "category": "Audio FX"},
    "presentation": {"type": "audio-fx", "description": meta.DESCRIPTION},
    "sources": {"nitro": ["sphere.nitro", "view.nitro"], "sksl": ["panel.sksl"]},
    "adapter": {"type": "external-builder", "argv": ["python", "{workspace}/build.py", "--out", "{output}"]},
    "output": {"path": f"build/macos-6.1.10/{meta.NAME}.bwdevice", "libraryPath": f"{meta.NAME}.bwdevice"},
    "preflight": {"profile": "source-document", "recallSafety": {"canary": "magic", "arrays": ["ring"]}},
}
(HERE / "bitwig-project.json").write_text(json.dumps(project, indent=2) + "\n")
