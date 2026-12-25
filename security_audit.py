"""柚绘全面安全体检脚本"""
import os, sys, re, glob, json, ast

os.chdir(r"C:\Users\Pomelo\Downloads\项目\项目\柚绘")
os.chdir("backend")

issues = []

# ========== 1. Python 语法检查 ==========
print("=" * 60)
print("1. Python 语法检查")
print("=" * 60)
py_files = glob.glob("**/*.py", recursive=True)
py_files = [f for f in py_files if "node_modules" not in f and "__pycache__" not in f and "site-packages" not in f]
syntax_errors = 0
for f in py_files:
    try:
        with open(f, encoding='utf-8') as fh:
            ast.parse(fh.read())
    except SyntaxError as e:
        issues.append(("语法错误", f, str(e)))
        syntax_errors += 1
print(f"  检查 {len(py_files)} 个 Python 文件, {syntax_errors} 个语法错误")

# ========== 2. 硬编码密钥 ==========
print("\n" + "=" * 60)
print("2. 硬编码密钥检查")
print("=" * 60)
key_patterns = [
    (r'sk-[a-zA-Z0-9]{20,}', 'API Key'),
    (r'api_key\s*=\s*["\'][a-zA-Z0-9]{20,}["\']', '硬编码 api_key'),
    (r'password\s*=\s*["\'][^"\']{6,}["\']', '硬编码 password'),
    (r'secret\s*=\s*["\'][^"\']{8,}["\']', '硬编码 secret'),
]
hardcoded = 0
for f in py_files:
    try:
        with open(f, encoding='utf-8') as fh:
            content = fh.read()
        for pat, desc in key_patterns:
            matches = re.findall(pat, content)
            if matches:
                # 排除注释和测试文件
                if "test" in f.lower() or "example" in f.lower():
                    continue
                issues.append(("硬编码密钥", f, f"{desc}: {matches[0][:20]}..."))
                hardcoded += 1
    except:
        pass
print(f"  发现 {hardcoded} 处可能的硬编码密钥")

# ========== 3. 裸 except ==========
print("\n" + "=" * 60)
print("3. 裸 except 检查")
print("=" * 60)
bare_except = 0
for f in py_files:
    try:
        with open(f, encoding='utf-8') as fh:
            lines = fh.readlines()
        for i, line in enumerate(lines, 1):
            if re.match(r'\s*except\s*:', line):
                issues.append(("裸 except", f, f"行 {i}"))
                bare_except += 1
    except:
        pass
print(f"  发现 {bare_except} 处裸 except")

# ========== 4. SQL 注入风险 ==========
print("\n" + "=" * 60)
print("4. SQL 注入风险")
print("=" * 60)
sql_risk = 0
for f in py_files:
    try:
        with open(f, encoding='utf-8') as fh:
            content = fh.read()
        # 字符串拼接 SQL
        if re.search(r'execute\s*\(\s*["\'].*%.*["\']\s*%', content) or \
           re.search(r'execute\s*\(\s*f["\']', content):
            issues.append(("SQL 注入风险", f, "字符串拼接 SQL"))
            sql_risk += 1
    except:
        pass
print(f"  发现 {sql_risk} 处 SQL 注入风险")

# ========== 5. eval/exec 风险 ==========
print("\n" + "=" * 60)
print("5. eval/exec 风险")
print("=" * 60)
eval_risk = 0
for f in py_files:
    try:
        with open(f, encoding='utf-8') as fh:
            content = fh.read()
        if re.search(r'\beval\s*\(', content) and "test" not in f.lower():
            issues.append(("eval 使用", f, "可能执行任意代码"))
            eval_risk += 1
        if re.search(r'\bexec\s*\(', content) and "test" not in f.lower():
            issues.append(("exec 使用", f, "可能执行任意代码"))
            eval_risk += 1
    except:
        pass
print(f"  发现 {eval_risk} 处 eval/exec")

# ========== 6. CORS 配置 ==========
print("\n" + "=" * 60)
print("6. CORS 配置")
print("=" * 60)
cors_issue = 0
for f in py_files:
    try:
        with open(f, encoding='utf-8') as fh:
            content = fh.read()
        if "allow_origins" in content and "*" in content:
            issues.append(("CORS 过宽", f, "allow_origins=['*']"))
            cors_issue += 1
    except:
        pass
print(f"  发现 {cors_issue} 处 CORS 配置")

# ========== 7. 文件路径安全 ==========
print("\n" + "=" * 60)
print("7. 文件路径安全（路径穿越）")
print("=" * 60)
path_risk = 0
for f in py_files:
    try:
        with open(f, encoding='utf-8') as fh:
            content = fh.read()
        # 用户输入直接拼路径
        if re.search(r'open\s*\(\s*.*request\.', content):
            issues.append(("路径穿越风险", f, "用户输入直接拼路径"))
            path_risk += 1
    except:
        pass
print(f"  发现 {path_risk} 处路径风险")

# ========== 8. 工作流模板 JSON 有效性 ==========
print("\n" + "=" * 60)
print("8. 工作流模板 JSON")
print("=" * 60)
wf_files = glob.glob("workflow_engine/workflow_templates/**/*.json", recursive=True)
bad_json = 0
for f in wf_files:
    try:
        with open(f, encoding='utf-8') as fh:
            json.load(fh)
    except:
        issues.append(("JSON 损坏", f, "无法解析"))
        bad_json += 1
print(f"  检查 {len(wf_files)} 个模板, {bad_json} 个损坏")

# ========== 9. import 缺失 ==========
print("\n" + "=" * 60)
print("9. 关键模块 import 检查")
print("=" * 60)
key_modules = ["fastapi", "uvicorn", "aiohttp", "requests", "pydantic"]
for mod in key_modules:
    try:
        __import__(mod)
        print(f"  {mod}: OK")
    except ImportError:
        issues.append(("依赖缺失", mod, "未安装"))
        print(f"  {mod}: 缺失")

# ========== 汇总 ==========
print("\n" + "=" * 60)
print("汇总")
print("=" * 60)
print(f"总问题数: {len(issues)}")
by_type = {}
for t, f, d in issues:
    by_type[t] = by_type.get(t, 0) + 1
for t, c in sorted(by_type.items(), key=lambda x: -x[1]):
    print(f"  {t}: {c}")

if issues:
    print("\n前 20 个问题:")
    for t, f, d in issues[:20]:
        print(f"  [{t}] {f}: {d}")
