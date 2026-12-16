"""Translate the subset of Nitro the EB units use (copied from EB WaveFilter) into C, so the device code itself can run offline
(test_nitro.py). Not a general Nitro compiler: ports become prefixed globals, state becomes statics, process and reset
become functions. Float literals get an f suffix and <tgmath.h> keeps the maths in single precision, like Nitro."""
import os
import re
import sys

EXPORT = os.environ.get("NITRO_C_EXPORT") == "1"   # member state as exported globals (for inspection)


def strip_comments(s):
    return re.sub(r"//[^\n]*", "", s)


def split_top(s):
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts]


def casts(s):
    while True:
        i = s.find("cast(")
        if i < 0:
            return s
        if i > 0 and (s[i - 1].isalnum() or s[i - 1] == "_"):
            raise SystemExit("unexpected cast")
        j, depth = i + 5, 1
        while depth:
            depth += {"(": 1, ")": -1}.get(s[j], 0)
            j += 1
        inner = s[i + 5:j - 1]
        expr, typ = split_top(inner)
        ct = {"f32": "float", "i32": "int", "f64": "double"}[typ]
        s = s[:i] + f"(({ct})({expr}))" + s[j:]


def vec_assign(line, ports):
    m = re.match(r"(\s*)(\w+) = <(.*)>;\s*$", line)
    if not m:
        return line
    ind, name, body = m.groups()
    vals = split_top(body)
    return "".join(f"{ind}{name}[{i}] = {v};\n" for i, v in enumerate(vals))[:-1]


def translate(src, prefix):
    s = strip_comments(src)
    body = s[s.index("{", s.index("component")) + 1:s.rindex("}")]
    ports = {}
    out = ["#include <tgmath.h>", f"float {prefix}_sr = 48000.0f;"]
    lines = body.split("\n")
    rest = []
    for ln in lines:
        m = re.match(r"\s*(audio_inport|audio_outport|value_inport)\s+(.*);\s*$", ln)
        if m:
            kind, decl = m.groups()
            decl = decl.split("=")[0].strip()
            toks = decl.split()
            if len(toks) == 1:
                typ, name, n = "f32<2>", toks[0], 2
            else:
                typ, name = toks
                n = int(re.search(r"<(\d+)>", typ).group(1)) if "<" in typ else 1
            ports[name] = n
            ct = "int" if typ in ("bool", "i32") else "float"
            out.append(f"{ct} {prefix}_{name}" + (f"[{n}]" if n > 1 else "") + ";")
        else:
            rest.append(ln)
    s = "\n".join(rest)
    for name in sorted(ports, key=len, reverse=True):
        s = re.sub(rf"(?<![\w.]){name}(?!\w)", f"{prefix}_{name}", s)
    s = s.replace("EC.samplerate", f"{prefix}_sr")
    s = casts(s)
    # float literals are single precision, except on lines that use 64-bit values
    wide = set(re.findall(r"\bf64(?:\[\d+\])?\s+(\w+)", s))
    lines = []
    for ln in s.split("\n"):
        if "double" in ln or "f64" in ln or any(re.search(rf"\b{w}\b", ln) for w in wide):
            lines.append(ln)
        else:
            lines.append(re.sub(r"(?<![\w.])(\d+\.\d+)(?![\w.])", r"\1f", ln))
    s = "\n".join(lines)
    s = re.sub(r"\breset\s*\{", f"void {prefix}_reset(void) {{", s)
    s = re.sub(r"\bprocess\s*\{", f"void {prefix}_process(void) {{", s)
    # vectors: f32<2> x = y;  ->  float x[2]; x[0] = y[0]; ...
    s = re.sub(r"f32<(\d)>\s+(\w+)\s*=\s*([\w]+);",
               lambda m: f"float {m.group(2)}[{m.group(1)}]; " + " ".join(
                   f"{m.group(2)}[{i}] = {m.group(3)}[{i}];" for i in range(int(m.group(1)))), s)
    s = "\n".join(vec_assign(ln, ports) for ln in s.split("\n"))
    # member arrays and scalars at depth 0 become statics
    res, depth = [], 0
    for ln in s.split("\n"):
        st = ln.strip()
        if depth == 0 and st:
            m = re.match(r"(f32|i32|f64)\[(\d+)\]\s+(\w+);", st)
            if m:
                ct = {"f32": "float", "i32": "int", "f64": "double"}[m.group(1)]
                ln = ("" if EXPORT else "static ") + f"{ct} {m.group(3)}[{m.group(2)}];"
            elif re.match(r"(f32|i32|f64|bool)\s+\w+\s*(=.*)?;", st):
                ln = ("" if EXPORT else "static ") + st
            elif re.match(r"(f32|i32|f64|void|bool)\s+\w+\s*\(", st) and not re.search(r"_(process|reset)\(", st):
                ln = ("" if EXPORT else "static ") + st
        depth += ln.count("{") - ln.count("}")
        res.append(ln)
    s = "\n".join(res)
    s = re.sub(r"\bf64\b", "double", s)
    s = re.sub(r"\bf32\b", "float", s)
    s = re.sub(r"\bi32\b", "int", s)
    s = re.sub(r"\bbool\b", "int", s)
    return "\n".join(out) + "\n" + s + "\n"


if __name__ == "__main__":
    src, prefix, dst = sys.argv[1:4]
    open(dst, "w").write(translate(open(src).read(), prefix))
