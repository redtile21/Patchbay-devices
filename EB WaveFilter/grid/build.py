"""Compile EB WaveFilter's Grid module (module_document.py): run inside the blueprint checkout by build.sh.

    --variant module   EB WaveFilter (the module), file "EB WaveFilter Grid.bwmodule"
    --variant p8       P5 with one job allowance shared by the voices (probe/P2.md, live test 7)
    --variant p6/p7    diagnostics (probe/P2.md, live test 6): P5 without reset; P5's state with the DSP bypassed
    --variant p5       EB WaveFilter P5, "EB WaveFilter Grid P5.bwmodule": P3 plus the fixed tables shared and built
                       once (wavefilter_grid.nitro as generated now; P3's build used the cache-only version)
    --variant p4       EB WaveFilter P4, "EB WaveFilter Grid P4.bwmodule": monophonic (every atom once; a Poly Grid
                       sums its voices into it, as into the device)
    --variant p3       EB WaveFilter P3, "EB WaveFilter Grid P3.bwmodule": P2 with the shared table cache
    --variant p2       EB WaveFilter P2, file "EB WaveFilter Grid P2.bwmodule": the P2 probe (DESIGN.md), the same
                       document under its own UUID, so a test copy never stands in for the real module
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

DESCRIPTION = ("Elodea Blackstar morphing filter as a Grid module: the filter takes its shape from a wavetable frame, "
               "and Position morphs through the table. Position and Cutoff jacks.")
VARIANTS = {
    "module": {"name": "EB WaveFilter", "file": "EB WaveFilter Grid", "uuid": "beda6285-5a3e-4704-a2f8-ac7670096359",
               "filter": "wavefilter.nitro", "polyphonic": False},   # the device's filter, once (DESIGN.md, 0.1.0)
    "p2": {"name": "EB WaveFilter P2", "file": "EB WaveFilter Grid P2", "uuid": "2653a2ed-c797-4c69-b5f8-a090bb9a6e8c",
           "filter": "wavefilter.nitro"},
    "p4": {"name": "EB WaveFilter P4", "file": "EB WaveFilter Grid P4", "uuid": "d717df3c-44f6-4eaa-8c92-43292d6a2457",
           "filter": "wavefilter.nitro", "polyphonic": False},
    "p5": {"name": "EB WaveFilter P5", "file": "EB WaveFilter Grid P5", "uuid": "df23a8a0-88b2-4dd8-9823-7f6f90e848c5"},
    "p6": {"name": "EB WaveFilter P6", "file": "EB WaveFilter Grid P6", "uuid": "9a86f305-e037-4072-9287-ba9552b9dfee",
           "filter": "wavefilter_grid_noreset.nitro"},
    "p7": {"name": "EB WaveFilter P7", "file": "EB WaveFilter Grid P7", "uuid": "bfcac112-1f88-4308-b527-38606ebba854",
           "filter": "wavefilter_grid_idle.nitro"},
    "p8": {"name": "EB WaveFilter P8", "file": "EB WaveFilter Grid P8", "uuid": "6db2c463-6291-49c6-ba77-3b61b370681f",
           "filter": "wavefilter_grid_pool.nitro"},
    "p9": {"name": "EB WaveFilter P9", "file": "EB WaveFilter Grid P9", "uuid": "3eeb79f5-26b9-4cb5-bdb0-d7d5b5a38a71",
           "filter": "wavefilter_grid_pool4.nitro"},
    "p10": {"name": "EB WaveFilter P10", "file": "EB WaveFilter Grid P10", "uuid": "20c8071c-0778-4a1a-89d5-477f1669d8c0",
            "filter": "wavefilter_grid_noreset_pool4.nitro"},
    "p11": {"name": "EB WaveFilter P11", "file": "EB WaveFilter Grid P11", "uuid": "ab633be8-b17f-4044-9e90-f106ed9845dd",
            "filter": "wavefilter_grid_shape.nitro"},
    "p12a": {"name": "EB WaveFilter P12a", "file": "EB WaveFilter Grid P12a", "uuid": "791cc430-0ec2-4eb6-b594-6db0d03479a9",
             "filter": "wavefilter_grid_mem16.nitro"},     # P6 + a 64 MB shared array
    "p12b": {"name": "EB WaveFilter P12b", "file": "EB WaveFilter Grid P12b", "uuid": "99b78a19-3001-4ca1-a7f5-5e3a9999a38d",
             "filter": "wavefilter_grid_mem64.nitro"},     # P6 + a 256 MB shared array
    "p13": {"name": "EB WaveFilter P13", "file": "EB WaveFilter Grid P13", "uuid": "83000be5-6c1b-43ef-80a0-fd5e98357d74",
            "filter": "wavefilter_grid_mono.nitro", "poly": "wavefilter_grid_poly.nitro"},   # Mono / Poly engines
    "p14": {"name": "EB WaveFilter P14", "file": "EB WaveFilter Grid P14", "uuid": "ce432da7-574b-44e4-be2d-64735fec9484",
            "filter": "wavefilter_grid_mono.nitro", "poly": "wavefilter_grid_poly.nitro"},   # P13 + live-CPU fixes
    "p3": {"name": "EB WaveFilter P3", "file": "EB WaveFilter Grid P3", "uuid": "6ad70858-8ca4-4e2e-b00e-f161e8ce36be"},
}
REVISION = 3


def help_strings() -> dict[str, str]:
    """help.properties (help_grid.py), as the gate reads it."""
    out = {}
    for line in (HERE / "help.properties").read_text(encoding="ascii").splitlines():
        if line.strip() and not line.startswith("#"):
            k, _, text = line.partition("=")
            out[k.strip()] = text.strip()
    return out
SOURCES = (("scan", "scan.nitro"), ("ctl", "ctl.nitro"), ("down", "down.nitro"), ("filter", "wavefilter_grid.nitro"),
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
    with TemporaryDirectory(prefix="eb-wavefilter-grid-", dir=out.parent) as temporary:
        stage = Path(temporary)
        bins = {}
        sources = SOURCES + ((("poly", variant["poly"]),) if "poly" in variant else ())
        for key, source in sources:
            if key == "filter":
                source = variant.get("filter", source)       # P2: the device's file, each voice its own cache
            compiled = stage / (key + ".nitrobin")
            compiler_profiles.compile_source(HERE / source, compiled, args.compiler_inputs)
            bins[key] = compiled.read_bytes()
        identity = {"name": variant["name"], "uuid": variant["uuid"], "description": DESCRIPTION, "revision": REVISION}
        doc = document(SPEC, identity, bins, profile, (HERE / "table_reference.json").read_text(encoding="utf-8"),
                       (HERE / "backdrop.sksl").read_text(encoding="utf-8"),
                       polyphonic=variant.get("polyphonic", True), help_text=help_strings())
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
