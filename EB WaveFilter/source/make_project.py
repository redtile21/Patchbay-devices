"""Write bitwig-project.json (target: macOS, Bitwig 6.1.10)."""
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
    "sources": {"nitro": ["scan.nitro", "wavefilter.nitro", "mix.nitro"], "sksl": ["panel.sksl", "ground.sksl"]},
    "adapter": {"type": "external-builder", "argv": ["python", "{workspace}/build.py", "--out", "{output}"]},
    "output": {"path": f"build/macos-6.1.10/{meta.NAME}.bwdevice", "libraryPath": f"{meta.NAME}.bwdevice"},
    "preflight": {"profile": "source-document", "recallSafety": {"canary": "magic", "arrays": [
        {"name": n, "requiredBeforeFirstAccess": ["magic != 613"]} for n in ("costab", "bins", "re", "im", "idx", "pts", "sm", "cache", "valid", "last", "cur", "fb", "tgt", "tge", "pm", "aug", "cg", "ca1", "cm0", "cm1", "cm2", "dg", "da1", "dm0", "dm1", "dm2", "l1", "l2", "r1", "r2")]}},
}
(HERE / "bitwig-project.json").write_text(json.dumps(project, indent=2) + "\n")
