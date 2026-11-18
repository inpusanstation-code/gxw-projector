"""새 프로젝트 올리기 — AI가 만든 명령 목록을 앱의 프로젝트로: data/projects/<이름>.txt + data/maps/<…>.json(매핑·이름).

앱 안에서는 app.Api.new_project가, 앱 밖(tools/fio_trial.py)에서는 via_mcp(켜져 있는 앱의 AI 조작 창구) 또는 write_project(파일만)가 쓴다.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

TABLES = ("inputs", "outputs", "input_registers", "holding_registers")


def safe_name(name: str) -> str:
    """파일 이름으로 쓸 수 있게 (한글은 그대로)"""
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(name or "").strip()).strip(". ")
    return s[:60] or "새 프로젝트"


def map_file_name(path: str, title: str) -> str:
    """프로젝트의 매핑 파일 이름 (app.Api._map_file과 같은 규칙)"""
    return re.sub(r"[^\w.-]+", "_", Path(path).stem + "__" + title.split("/")[-1].strip()) + ".json"


def project_path(data: Path, name: str) -> Path:
    return data / "projects" / f"{safe_name(name)}.txt"


def write_files(data: Path, name: str, il_text: str, mapping: dict | None) -> Path:
    """명령 목록과 매핑 파일을 쓴다 (설정은 건드리지 않는다). mapping이 없으면 매핑 파일을 만들지 않는다(앱이 자동으로 채움)"""
    path = project_path(data, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(il_text if il_text.endswith("\n") else il_text + "\n", encoding="utf-8")
    mf = data / "maps" / map_file_name(str(path), path.stem)
    edit = data / "edits" / (mf.stem + ".il.txt")
    if edit.exists():                                   # 같은 이름으로 다시 올리면 예전 편집본이 새것을 가리지 않게
        edit.unlink()
    if mapping:
        mf.parent.mkdir(parents=True, exist_ok=True)
        clean = {t: {str(k).upper(): int(v) for k, v in (mapping.get(t) or {}).items()} for t in TABLES}
        clean["names"] = {str(k).upper(): str(v) for k, v in (mapping.get("names") or {}).items() if str(v).strip()}
        if mapping.get("scene"):                        # 이 프로젝트와 이어진 Factory IO 장면 — 해설이 이 장면을 바탕으로 답한다
            clean["scene"] = str(mapping["scene"])
        mf.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    elif mf.exists():
        mf.unlink()
    return path


def write_project(data: Path, name: str, il_text: str, mapping: dict | None, server: dict | None = None) -> Path:
    """앱 밖에서: 파일을 쓰고 설정 파일의 최근 파일 맨 위에 올린다(Factory IO 주소도). 앱이 켜져 있으면 앱이 설정을 다시 덮어쓸 수 있다."""
    path = write_files(data, name, il_text, mapping)
    sf = data / "settings.json"
    try:
        s = json.loads(sf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    rec = [r for r in s.get("recent", []) if r.get("path") != str(path)]
    rec.insert(0, {"path": str(path), "title": path.stem, "at": time.strftime("%Y-%m-%d %H:%M")})
    s["recent"] = rec[:10]
    if server:
        s["fio_host"], s["fio_port"] = server["host"], int(server["port"])
    tmp = sf.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(sf)
    return path


def via_mcp(data: Path, name: str, il_text: str, scene_path: str | None, names: dict | None, server: dict | None) -> str | None:
    """켜져 있는 앱의 AI 조작 창구로 gxw_new_project를 부른다 → 화면이 바로 바뀐다. 창구가 꺼져 있으면 None, 거절되면 그 까닭."""
    try:
        cfg = json.loads((data / "mcp.json").read_text(encoding="utf-8"))
        url, token = cfg["url"], cfg["token"]
    except (OSError, ValueError, KeyError):
        return None
    args = {"name": name, "il": il_text, "names": names or {}}
    if scene_path:
        args["scene"] = scene_path
    if server:
        args["host"], args["port"] = server["host"], int(server["port"])
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "gxw_new_project", "arguments": args}}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.loads(r.read())["result"]
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        return None                                      # 앱이 꺼져 있거나 창구가 꺼져 있다
    text = res["content"][0]["text"]
    return ("앱이 거절했습니다: " if res.get("isError") else "앱에 올렸습니다 (화면에 바로 보입니다): ") + text
