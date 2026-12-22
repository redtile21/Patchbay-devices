"""Compile EB TableShaper's Grid module (module_document.py): run inside the blueprint checkout by build.sh.

    --variant module   EB TableShaper (the module), file "EB TableShaper Grid.bwmodule"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts"), str(ROOT / "devices" / "eb-unit")]

import compiler_profiles  # noqa: E402
from devices.common.document_graph import run  # noqa: E402
from module_document import document  # noqa: E402
from spec import SPEC  # noqa: E402  (the device's, staged unchanged)

DESCRIPTION = ("Elodea Blackstar wavetable waveshaper as a Grid module: each frame of the table is a transfer curve, "
               "and Position morphs from curve to curve. Position and Drive jacks.")
VARIANTS = {
    "module": {"name": "EB TableShaper", "file": "EB TableShaper Grid", "uuid": "f0aff715-09de-491b-96ad-c08f4493ff41"},
}
REVISION = 2


def help_strings() -> dict[str, str]:
    """help.properties (help_grid.py), as the gate reads it."""
    out = {}
    for line in (HERE / "help.properties").read_text(encoding="ascii").splitlines():
        if line.strip() and not line.startswith("#"):
            k, _, text = line.partition("=")
            out[k.strip()] = text.strip()
    return out
SOURCES = (("scan", "scan.nitro"), ("ctl", "ctl.nitro"), ("down", "down.nitro"), ("shaper", "tableshaper.nitro"),
           ("mix", "mix.nitro"), ("up", "up.nitro"))


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler-inputs", type=Path, required=True)
    cli.add_argument("--variant", choices=VARIANTS, default="module")
    cli.add_argument("--out", type=Path, help="the .bwmodule to write")
    cli.add_argument("--json", type=Path, help="also write the document as JSON here")
    cli.add_argument("--project-file", type=Path, help="(the blueprint's preflight passes it; unused)")
    args = cli.parse_args()
    variant = VARIANTS[args.variant]
    inputs, profile = compiler_profiles.validate_inputs(args.compiler_inputs)
    codec, _ = compiler_profiles.document_parser(inputs, profile)
    out = (args.out or HERE / "build" / f"{variant['file']}.bwmodule").resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="eb-tableshaper-grid-", dir=out.parent) as temporary:
        stage = Path(temporary)
        bins = {}
        for key, source in SOURCES:
            compiled = stage / (key + ".nitrobin")
            compiler_profiles.compile_source(HERE / source, compiled, args.compiler_inputs)
            bins[key] = compiled.read_bytes()
        identity = {"name": variant["name"], "uuid": variant["uuid"], "description": DESCRIPTION, "revision": REVISION}
        doc = document(SPEC, identity, bins, profile, (HERE / "table_reference.json").read_text(encoding="utf-8"),
                       (HERE / "backdrop.sksl").read_text(encoding="utf-8"),
                       help_text=help_strings())
        source = stage / "module.json"
        source.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        if args.json:
            args.json.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        candidate = stage / out.name
        run([str(codec), "from-json", str(source), str(candidate)])
        candidate.replace(out)
    # F1 help beside the module, as Bitwig's own modules have it (resources/<file name>/resources.properties)
    sidecar = out.parent / "resources" / out.stem / "resources.properties"
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar.write_bytes((HERE / "help.properties").read_bytes())
    print(f"{hashlib.sha256(out.read_bytes()).hexdigest()}  {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
