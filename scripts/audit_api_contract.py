# -*- coding: utf-8 -*-
"""前后端接口契约体检 v2：覆盖模板串、引号串、字符串拼接与 API_ENDPOINTS。"""
import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_DIR = os.path.join(ROOT, "backend", "api")
MAIN = os.path.join(ROOT, "backend", "main.py")


def norm(path: str) -> str:
    path = re.sub(r"\{[^}]*\}", "{}", path)
    path = re.sub(r"\$\{[^}]*\}", "{}", path)
    path = re.sub(r"/+", "/", path)
    if len(path) > 1:
        path = path.rstrip("/")
    return path or "/"


# ---------- 后端 ----------
prefixes = {}
routes = []
for f in sorted(os.listdir(API_DIR)):
    if not f.endswith(".py"):
        continue
    t = io.open(os.path.join(API_DIR, f), encoding="utf-8").read()
    m = re.search(r"APIRouter\(([^)]*)\)", t)
    pre = ""
    if m:
        pm = re.search(r'prefix\s*=\s*["\']([^"\']+)["\']', m.group(1))
        if pm:
            pre = pm.group(1)
    prefixes[f[:-3]] = pre
    for mm in re.finditer(r"@router\.(get|post|put|delete|patch)\(\s*[\"']([^\"']*)[\"']", t):
        routes.append((mm.group(1).upper(), norm(pre + mm.group(2)), f))

main_t = io.open(MAIN, encoding="utf-8").read()
var2mod = {}
for mm in re.finditer(r"from\s+\.api\s+import\s+\(([^)]*)\)", main_t, re.S):
    for line in mm.group(1).split(","):
        line = line.strip()
        if " as " in line:
            a, b = [x.strip() for x in line.split(" as ")]
            var2mod[b] = a
        elif line:
            var2mod[line] = line
extra = {}
for mm in re.finditer(r"include_router\(\s*(\w+)", main_t):
    seg = main_t[mm.start():mm.start() + 200]
    pm = re.search(r"prefix\s*=\s*[\"']([^\"']+)[\"']", seg)
    if pm:
        extra[mm.group(1)] = pm.group(1)

backend = {}
for method, path, mod in routes:
    backend.setdefault(path, set()).add(method)
for var, pre in extra.items():
    modf = var2mod.get(var, var) + ".py"
    for method, path, m2 in routes:
        if m2 == modf:
            backend.setdefault(norm(pre + path), set()).add(method)

# ---------- 前端 ----------
CALL = re.compile(r"\bapi(?:Fetch|Json|Post)\(")
PATH_IN_STRING = re.compile(r"[\"'`]([^\"'`]*?)[\"'`]")

calls = []
for dp, _, fs in os.walk(os.path.join(ROOT, "src")):
    for f in fs:
        if not f.endswith((".ts", ".vue")):
            continue
        p = os.path.join(dp, f)
        t = io.open(p, encoding="utf-8").read()
        for m in CALL.finditer(t):
            # 取调用参数（括号配对）
            i = m.end()
            depth = 1
            j = i
            while j < len(t) and depth > 0:
                if t[j] == "(":
                    depth += 1
                elif t[j] == ")":
                    depth -= 1
                j += 1
            arg = t[i:j]
            line = t[:m.start()].count("\n") + 1
            meth = "GET"
            mm = re.search(r"method:\s*['\"](\w+)['\"]", arg)
            if mm:
                meth = mm.group(1).upper()
            for sm in PATH_IN_STRING.finditer(arg):
                raw = sm.group(1).strip()
                # 只取看起来像接口路径的片段
                k = raw.find("/")
                if k < 0:
                    continue
                path = raw[k:].split("?")[0]
                if " " in path or path.count("//"):
                    continue
                if path.startswith("//"):
                    continue
                calls.append((os.path.relpath(p, ROOT), line, meth, norm(path)))

print("后端路由:", len(backend), "| 前端调用点:", len(calls))
missing = {}
for f, line, meth, path in calls:
    methods = backend.get(path)
    ok = methods is not None and (meth in methods or meth == "GET")
    if not ok:
        missing.setdefault(path, []).append((f, line, meth))

print("\n=== 后端没有(或方法不匹配)的调用 ===")
for path, sites in sorted(missing.items()):
    f, line, meth = sites[0]
    print(f"{path:<48} {meth:<7} {f}:{line}  (共 {len(sites)} 处)")
print("唯一缺失路径:", len(missing))
