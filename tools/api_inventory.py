"""app.py의 Api 메서드를 영역별로 묶어 줄 수를 센다 + 아무 데서도 부르지 않는 함수 후보 (app.py 나누기 계획용)

    python tools/api_inventory.py [--md 출력.md] [--dead]

영역은 메서드 이름(앞머리)으로 정한다 — RULES 위에서부터 처음 맞는 것. 화면(web/*.js·*.html)에서 부르는지도 센다.
"""
from __future__ import annotations

import argparse
import ast
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (영역, 새 모듈 이름, 이름 정규식) — 위에서부터 처음 맞는 것
RULES = [
    ("업데이트", "api_update", r"^_?update"),
    ("작업 세이브·내보내기", "api_worksave", r"^_?work_|^save_as$|^_?export|^_plc_keep|^_plc_resume|^_?autosave"),
    ("AI 연결·해설·레슨", "api_ai", r"^_?(ai_|cli_|llm|_llm|tutor|lesson|ask|chat|anthropic|models?_|key_|vision)"),
    ("AI 팀·자율 QA 에이전트", "api_agent", r"^_?(team|qa_agent|agent|_agent|_halt_agent|_outside|_note_due|_user_imgs|mcp|_mcp|_bump_ui)"),
    ("QA 세션·아이템 추적", "api_qa", r"^_?(qa_|_qa|_track|_mark_lost|_timing|_missing|_struct|_rec|recent_events|trial|_speed_watch|probe)"),
    ("문제 고치기(fixer)", "api_fix", r"^_?fix_|^_fix"),
    ("공정 설계·흐름(spec·flow·mat)", "api_design", r"^_?(design|_design|scene_spec|flow_|_flow|mat_|_mat|proven|_proven|_clamp_line|_spec|trigger|routine|equip|sort|_sort|wh_|stacker|_stacker|template|pace|opt_|_export_ins|ladder_opt|failover|_heal|_boot|_repair|_layers|_item_seg)"),
    ("장면 편집(.factoryio)", "api_scene", r"^_?(scene|_scene|part_|_part|align|layout|_ensure_top|cam|_cam|project_layout|project_set_scene)"),
    ("Factory IO 연결·화면", "api_fio", r"^_?(fio|_fio|link_auto|_ctl|opc|mb_|serial|auto_setup|_embed|embed)"),
    ("PLC 실행·장치", "api_plc", r"^_?(plc|_plc|devices?|write_|read_|force|watch|state|_rt|_swap|run|step|reset|monitor)"),
    ("프로젝트·I/O·편집", "api_project", r"^_?(open|load|project|new_|recent|mapping|_map|names?|apply_|_with_raw|_adopt|il_|edit|gxw|csv|pycode|instr|check|close|title|set_title|_loaded)"),
    ("설정·창·기타", "api_misc", r".*"),
]


def classify(name: str):
    for area, mod, rx in RULES:
        if re.search(rx, name):
            return area, mod
    return RULES[-1][0], RULES[-1][1]


def api_methods(src: str):
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "Api":
            for f in node.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield f.name, f.lineno, f.end_lineno - f.lineno + 1


def corpus():
    py = {p: p.read_text(encoding="utf-8", errors="replace") for p in ROOT.rglob("*.py")
          if not {".venv", "data"} & set(p.relative_to(ROOT).parts)}
    web = {p: p.read_text(encoding="utf-8", errors="replace") for p in (ROOT / "web").glob("*") if p.suffix in (".js", ".html")}
    return py, web


def inventory():
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    py, web = corpus()
    webtxt = "\n".join(web.values())
    rows = []
    for name, line, n in api_methods(src):
        area, mod = classify(name)
        js = len(re.findall(r"\b" + re.escape(name) + r"\b", webtxt)) if not name.startswith("_") else 0
        rows.append({"name": name, "line": line, "lines": n, "area": area, "mod": mod, "js": js})
    return rows


def dead(rows):
    """정의 말고는 이름이 한 번도 안 나오는 함수(파이썬·화면 전체에서) — 후보일 뿐(getattr·문자열로 부르는 것은 못 본다)"""
    py, web = corpus()
    alltxt = "\n".join(list(py.values()) + list(web.values()))
    counts = defaultdict(int)
    for m in re.finditer(r"\b[A-Za-z_][A-Za-z0-9_]*\b", alltxt):
        counts[m.group(0)] += 1
    out = []
    for p, text in py.items():
        if "tests" in p.relative_to(ROOT).parts:
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("__"):
                if node.decorator_list:                      # @reg("MOV") 처럼 등록해 부르는 것은 이름이 안 나와도 쓰인다
                    continue
                if node.name in {"do_GET", "do_POST", "do_DELETE", "log_message", "main", "run", "handle"}:
                    continue
                if counts[node.name] <= 1:
                    out.append((str(p.relative_to(ROOT)), node.lineno, node.name, node.end_lineno - node.lineno + 1))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md")
    ap.add_argument("--dead", action="store_true")
    a = ap.parse_args()
    rows = inventory()
    by = defaultdict(list)
    for r in rows:
        by[(r["area"], r["mod"])].append(r)
    out = []
    total = sum(r["lines"] for r in rows)
    out.append(f"Api 메서드 {len(rows)}개 · {total}줄 (app.py 전체 {len((ROOT / 'app.py').read_text(encoding='utf-8').splitlines())}줄)\n")
    out.append("| 영역 | 새 모듈 | 메서드 수 | 줄 수 | 화면이 부르는 공개 메서드 |")
    out.append("|---|---|---:|---:|---:|")
    for (area, mod), rs in sorted(by.items(), key=lambda kv: -sum(r["lines"] for r in kv[1])):
        out.append(f"| {area} | `{mod}.py` | {len(rs)} | {sum(r['lines'] for r in rs)} | {sum(1 for r in rs if r['js'])} |")
    out.append("")
    for (area, mod), rs in sorted(by.items(), key=lambda kv: -sum(r["lines"] for r in kv[1])):
        out.append(f"### {area} → `{mod}.py`\n")
        pub = [r for r in rs if not r["name"].startswith("_")]
        prv = [r for r in rs if r["name"].startswith("_")]
        out.append("공개(화면·MCP가 부름): " + ", ".join(f"`{r['name']}`({r['lines']})" for r in sorted(pub, key=lambda r: r["line"])))
        out.append("")
        out.append("내부: " + ", ".join(f"`{r['name']}`({r['lines']})" for r in sorted(prv, key=lambda r: r["line"])))
        out.append("")
    if a.dead:
        out.append("## 아무 데서도 이름이 안 나오는 함수(후보)\n")
        for f, line, name, n in dead(rows):
            out.append(f"- `{f}:{line}` `{name}` ({n}줄)")
    text = "\n".join(out)
    if a.md:
        Path(a.md).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
