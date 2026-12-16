"""Nitro trap (patchbay-mods docs, kb/04): never declare the same local name twice in one function, even in separate
blocks. Lists every function body's repeated declarations. Run: python3 check_locals.py file.nitro ..."""
import re
import sys

TYPES = r"(?:f32|f64|i32|bool)(?:<\d+>)?(?:\[\d+\])?"
bad = 0
for path in sys.argv[1:]:
    lines = open(path).read().split("\n")
    depth = 0
    fname = None
    fdepth = None
    seen = {}
    for no, raw in enumerate(lines, 1):
        line = re.sub(r"//.*", "", raw)
        m = re.match(rf"\s*(?:{TYPES}|void)\s+(\w+)\s*\(([^)]*)\)\s*$", line)
        if m and depth == 1:
            fname, fdepth, seen = m.group(1), None, {}
            for a in re.findall(rf"{TYPES}\s+(\w+)", m.group(2)):
                seen[a] = no
        elif re.match(r"\s*process\s*\(|\s*reset\s*\(", line) and depth == 1:
            fname, fdepth, seen = line.strip(), None, {}
        if fname and depth >= 2:
            for d in re.findall(rf"(?:^|[;{{]\s*)\s*{TYPES}\s+(\w+)\s*(?:=|;)", line):
                if d in seen:
                    print(f"{path}:{no}: '{d}' declared again in {fname} (first at line {seen[d]})")
                    bad += 1
                else:
                    seen[d] = no
        for ch in line:
            if ch == "{":
                depth += 1
                if fname and fdepth is None:
                    fdepth = depth
            elif ch == "}":
                depth -= 1
                if fname and fdepth is not None and depth < fdepth:
                    fname = None
print("locals OK" if not bad else f"{bad} repeated local(s)")
sys.exit(1 if bad else 0)
