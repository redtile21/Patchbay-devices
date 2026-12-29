"""Compile EB Sphere's Nitro unit and write the device."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts"), str(ROOT / "devices" / "eb-gain")]

import compiler_profiles, project_contracts
import help
from sphere_document import document
from devices.common import help_ids
from devices.common.document_graph import run


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler-inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--project-file", type=Path, default=HERE / "bitwig-project.json")
    cli.add_argument("--json", type=Path, help="also write the document as JSON here")
    args = cli.parse_args()
    project = project_contracts.load(args.project_file.resolve())
    inputs, profile = compiler_profiles.validate_inputs(args.compiler_inputs)
    codec, _ = compiler_profiles.document_parser(inputs, profile)
    output = args.out.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="sphere-", dir=output.parent) as temporary:
        staging = Path(temporary)
        bins = []
        for name in ("sphere.nitro", "view.nitro"):
            compiled = staging / (name + "bin")
            compiler_profiles.compile_source(HERE / name, compiled, args.compiler_inputs)
            bins.append(compiled.read_bytes())
        # one drawing: EB's shared letters and figures, then the panel's own code. The first line marks it as an EB device's
        # for EB Strip Console, which keeps saved projects from bringing back old drawings
        unit = ROOT / "devices" / "eb-unit"
        shader = "// EB Sphere\n" + "".join(p.read_text(encoding="utf-8") for p in (unit / "frame.sksl", unit / "retro.sksl", HERE / "panel.sksl"))
        doc = document(project, *bins, shader)
        help_ids.apply(doc, "sphere")          # F1 help; also checks the names the panel expressions use
        source = staging / "device.json"
        source.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        if args.json:
            args.json.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        candidate = staging / output.name
        run([str(codec), "from-json", str(source), str(candidate)])
        candidate.replace(output)
    # the F1 help texts next to the device (read by the Framework Device Help mod); every help ID needs one
    used, texts = help.help_ids_used(doc), {k for k in help.TEXT if k.count(".") >= 2}
    if used != texts:
        raise SystemExit(f"help texts: missing {sorted(used - texts)}, not on the panel {sorted(texts - used)} (source/help.py)")
    output.with_name(f"{project['name']}.help.properties").write_text(help.properties(project["name"]), encoding="utf-8")
    print(f"{hashlib.sha256(output.read_bytes()).hexdigest()}  {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
