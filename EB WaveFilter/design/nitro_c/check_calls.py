"""Every function a Nitro source calls must be its own or one Bitwig's runtime compiler knows: the local compile check
only parses, so an unknown builtin (atan2) passes it and fails at load in Bitwig. The list is read from Bitwig 6.1.10's
com.bitwig.nitro.CallExpression (math builtins). Run: python3 check_calls.py file.nitro ..."""
import re
import sys

RUNTIME = set("""ceil cos exp exp2 floor fmax fmin log log10 pow round sin
sqrt fabs copysign trunc cast""".split())
KEYWORDS = {"if", "while", "return", "process", "reset", "component"}

bad = 0
for path in sys.argv[1:]:
    src = re.sub(r"//[^\n]*", "", open(path).read())
    own = set(re.findall(r"\b(?:f32|f64|i32|void|bool)\s+(\w+)\s*\(", src))
    for name in sorted(set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", src))):
        if name not in RUNTIME and name not in own and name not in KEYWORDS:
            print(f"{path}: {name}() is not a Bitwig runtime builtin")
            bad += 1
print("calls OK" if not bad else f"{bad} unknown call(s)")
sys.exit(1 if bad else 0)
