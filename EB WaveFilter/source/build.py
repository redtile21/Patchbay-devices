"""Compile EB WaveFilter's three Nitro units and write the device (see wavefilter_document.py)."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts"), str(ROOT / "devices" / "eb-unit")]

import compiler_profiles, project_contracts
import help
from spec import SPEC
from wavefilter_document import document
from devices.common.document_graph import run


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler-inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--project-file", type=Path, default=HERE / "bitwig-project.json")
    cli.add_argument("--json", type=Path, help="also write the document as JSON here")
    args = cli.parse_args()
    project = project_contracts.load(args.project_file.resolve())
    inputs, profile = compiler_profiles.validate_inputs(args.compiler_inputs)
    compiler_profiles.require_target(profile, project["target"])
    codec, _ = compiler_profiles.document_parser(inputs, profile)
    output = (args.out or HERE / project["output"]["path"]).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    scan_src, filter_src, mix_src = project["sources"]["nitro"]
    sksl, ground_sksl = project["sources"]["sksl"]
    with TemporaryDirectory(prefix="eb-wavefilter-", dir=output.parent) as temporary:
        staging = Path(temporary)
        bins = []
        for name in (scan_src, filter_src, mix_src):
            compiled = staging / (name + "bin")
            compiler_profiles.compile_source(HERE / name, compiled, args.compiler_inputs)
            bins.append(compiled.read_bytes())
        doc = (document(SPEC, project, bins[0], bins[1], bins[2], (HERE / sksl).read_text(encoding="utf-8"),
                                (HERE / ground_sksl).read_text(encoding="utf-8")))
        source = staging / "device.json"
        source.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        if args.json:
            args.json.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        candidate = staging / output.name
        run([str(codec), "from-json", str(source), str(candidate)])
        candidate.replace(output)
    # the F1 help texts next to the device (read by the Framework Device Help mod); every help ID needs one
    missing = help.help_ids_used(doc) - set(help.TEXT)
    if missing:
        raise SystemExit(f"no help text for {sorted(missing)} (source/help.py)")
    output.with_name(f"{project['name']}.help.properties").write_text(help.properties(project["name"]), encoding="utf-8")
    print(f"{hashlib.sha256(output.read_bytes()).hexdigest()}  {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
