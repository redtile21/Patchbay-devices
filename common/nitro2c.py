"""Translate the subset of Nitro EB WaveFilter and EB TableShaper use into C, so the device code itself can run offline
(test_nitro.py). Not a general Nitro compiler: ports become prefixed globals, state becomes statics, process and reset
become functions. Float literals get an f suffix and <tgmath.h> keeps the maths in single precision, like Nitro."""
import os
import re
import sys

EXPORT = os.environ.get("NITRO_C_EXPORT") == "1"   # member state as exported globals (for inspection)
# `mono` members (one copy for all voices of a Grid atom): "" (default) one voice, mono is plain state; "extern" this
# unit is one voice of several and its mono members are the shared globals mono_<name> (declared extern); "defs" emit
# only the definitions of those globals (link once, with the voices)
MONO = os.environ.get("NITRO_C_MONO", "")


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
    out = ["#include <tgmath.h>", "#include <stdbool.h>", f"float {prefix}_sr = 48000.0f;"]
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
    # mono members: names and declarations at depth 0
    monos, depth0 = {}, 0
    for ln in s.split("\n"):
        st = strip_comments(ln).strip()
        if depth0 == 0:
            m = re.match(r"mono\s+(f32|i32|f64|bool)(?:\[(\d+)\])?\s+(\w+)\s*(=\s*[^;]*)?;", st)
            if m:
                monos[m.group(3)] = m.groups()
        depth0 += ln.count("{") - ln.count("}")
    s = re.sub(r"^(\s*)mono\s+", r"\1", s, flags=re.M)
    if MONO:
        for name in sorted(monos, key=len, reverse=True):
            s = re.sub(rf"(?<![\w.]){name}(?!\w)", f"mono_{name}", s)
    if MONO == "defs":
        cts = {"f32": "float", "i32": "int", "f64": "double", "bool": "int"}
        d = ["#include <tgmath.h>"]
        for name, (typ, n, _, init) in monos.items():
            iv = casts(init.replace("=", "").strip()) if init else ""
            iv = re.sub(r"\btrue\b", "1", re.sub(r"\bfalse\b", "0", iv))
            d.append(f"{cts[typ]} mono_{name}" + (f"[{n}]" if n else "") + (f" = {iv}" if iv else "") + ";")
        return "\n".join(d) + "\n"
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
    s = re.sub(r"\bstop\s*\{", f"void {prefix}_stop(void) {{", s)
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
            mm = re.match(r"(?:f32|i32|f64|bool)(?:\[\d+\])?\s+(mono_\w+)\b", st)
            if MONO == "extern" and mm:
                ct = {"f32": "float", "i32": "int", "f64": "double", "bool": "int"}[st.split()[0].split("[")[0]]
                arr = re.match(r"\w+\[(\d+)\]", st)
                ln = f"extern {ct} {mm.group(1)}" + (f"[{arr.group(1)}]" if arr else "") + ";"
            elif m:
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
    # prototypes, so a function may call one defined further down (Nitro allows it)
    protos = [m.group(1) + ";" for m in re.finditer(r"^\s*((?:static )?(?:float|int|double|void) \w+\([^)]*\))\s*$", s, re.M)
              if not re.search(r"_(process|reset|stop)\(", m.group(1))]
    return "\n".join(out) + "\n" + "\n".join(protos) + "\n" + s + "\n"


if __name__ == "__main__":
    src, prefix, dst = sys.argv[1:4]
    open(dst, "w").write(translate(open(src).read(), prefix))
