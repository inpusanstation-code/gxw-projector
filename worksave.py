"""작업 세이브 파일(.gxwsave) — 하던 작업을 파일 하나로 저장하고 한 번에 되살린다.

사용자: "앱 다른 factoryio파일 로드하거나, 다른 ai붙였다가 다시 이전 작업그대로 돌아오려니까 방법이 없다 … 이 앱 자체적인 세이브 파일을 만들어서
한꺼번에 이전 작업하던거 한번에 불러오고 저장하고 하게", "유저가 일일이 factoryio켜고, modus opc 다시 연결하고 레더파일 다시 로드하고, 그걸 일일이 매번 다하라고?"

예전에는 작업이 여러 곳에 흩어져 있었다: 래더 원본(사용자 파일) · 편집본(data/edits) · I/O 매핑·장면 연결(data/maps) · 공정 설계(data/specs, 장면 경로별) ·
흐름도(data/mflow, 장면 이름별) · 창고 칸 표(data/stackers) · 연결 방식(설정 — 프로젝트와 상관없이 하나) · 화면 상태(localStorage). 다른 파일을 열면 돌아갈 길이 '최근 파일'뿐이었다.

세이브 파일 = zip:
  save.json            — 이름 · 저장 시각 · 원래 파일 경로·제목 · 장면 경로 · 연결 설정(conn) · AI 연결(ai — 키는 넣지 않는다) · AI와의 앞 요청(agent_hist) · 화면 상태(ui)
  source/<파일 이름>   — 연 파일 그대로(.gxw·.csv·.txt)
  program.il.txt       — 지금 래더(편집본 포함)의 명령 목록
  mapping.json         — I/O 매핑 · 장치 이름 · 이어진 장면
  spec.json            — 공정 설계
  mflow.json           — 흐름도 설정
  stackers.json        — 창고 칸 표
  hmi.json             — HMI · SCADA 화면 정의(hmiscada.py)
  scene/<이름>.factoryio — Factory IO 장면 파일

불러오기(restore)는 이것들을 제자리에 되돌리고 그 프로젝트를 연다. Factory IO를 그 장면으로 다시 열고 연결·실행하는 것은 화면이 이어서 한다(fioRefresh).
사용자의 장면 파일이 세이브 때와 다르면 **묻는다**(되돌리면 지금 것은 백업). 불러오기 직전의 작업은 data/saves/이전/에 남긴다.
자동 저장: data/saves/<이름>.gxwsave — 내용이 바뀌었을 때만, 한 시간에 한 번 예전 판을 data/saves/history/에(프로젝트마다 12개).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

EXT = ".gxwsave"
FORMAT = "gxw-ladder-save"
# 프로젝트마다 따로 기억할 연결 설정(예전엔 앱 전체에 하나라, 다른 파일에서 바꾸면 돌아왔을 때 달라져 있었다)
CONN_KEYS = ("open_autoconnect", "open_autorun", "fio_host", "fio_port", "fio_unit", "mb_role", "mb_master", "mb_slave", "mb_srv_host", "mb_srv_port",
             "mb_srv_unit", "mb_serial", "mb_serial_slave", "mb_baud", "mb_parity", "mb_stopbits", "opc_host", "opc_port", "scan_ms", "fio_speed")
# AI 연결(무엇으로 · 어떤 모델) — API 키는 자격 증명 관리자에 있고 세이브에 넣지 않는다
AI_KEYS = ("provider", "cli_tool", "cli_model", "gemini_model", "ollama_url", "ollama_model", "anthropic_model", "openai_url", "openai_model", "openrouter_model")
HISTORY_KEEP = 12
BEFORE_KEEP = 6


def saves_dir(data: Path) -> Path:
    return Path(data) / "saves"


def safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", str(name or "")).strip(" .")[:80] or "작업"


def default_path(data: Path, loaded) -> Path:
    return saves_dir(data) / (safe(Path(loaded.path).stem) + EXT)


def _program_name(loaded) -> str | None:
    return loaded.title.split("/")[-1].strip() if str(loaded.path).lower().endswith(".gxw") and "/" in loaded.title else None


def pack(api, ui=None) -> tuple[dict, dict]:
    """지금 열린 작업 → (meta, parts{zip 안 이름: bytes})"""
    import matflow
    L, rt = api._loaded, api._rt
    s = api._settings.get()
    parts: dict[str, bytes] = {}
    src = Path(L.path)
    if src.is_file():
        parts["source/" + src.name] = src.read_bytes()
    parts["program.il.txt"] = ("\n".join(str(i) for i in L.instructions) + "\n").encode("utf-8")
    mf = api._map_file(L)
    if mf.exists():
        parts["mapping.json"] = mf.read_bytes()
    else:                                                    # 저장한 적 없는 자동 매핑 — 지금 쓰는 것 그대로
        m = {k: v for k, v in (rt.mapping or {}).items() if k not in ("factoryio", "scan_ms")}
        parts["mapping.json"] = json.dumps(m, ensure_ascii=False, indent=2).encode("utf-8")
    scene = str((rt.mapping or {}).get("scene") or "")
    has = {"design": False, "flow": False, "scene": False, "lines": 0, "steps": 0}
    if scene:
        sp = Path(scene)
        if sp.is_file():
            parts["scene/" + sp.name] = sp.read_bytes()
            has["scene"] = True
        f = api._spec_file(scene)
        if f.exists():
            parts["spec.json"] = f.read_bytes()
            try:
                d = json.loads(parts["spec.json"].decode("utf-8"))
                has.update(design=True, lines=1 + len(d.get("lines") or []),
                           steps=len(d.get("steps") or []) + sum(len(x.get("steps") or []) for x in d.get("lines") or []))
            except ValueError:
                pass
        f = matflow.cfg_path(api_data(api), scene)
        if f.exists():
            parts["mflow.json"] = f.read_bytes()
            has["flow"] = True
        f = api_data(api) / "stackers" / (sp.stem + ".json")
        if f.exists():
            parts["stackers.json"] = f.read_bytes()
    hf = api_data(api) / "hmi" / (mf.stem + ".json")          # HMI · SCADA 화면 정의(hmiscada.py)
    if hf.exists():
        parts["hmi.json"] = hf.read_bytes()
        has["hmi"] = True
    io_n = sum(len((rt.mapping or {}).get(t) or {}) for t in ("inputs", "outputs", "input_registers", "holding_registers"))
    try:
        steps = int(api._project_json().get("step_total") or 0)
    except Exception:  # noqa: BLE001
        steps = 0
    meta = {
        "format": FORMAT, "version": 1, "name": Path(L.path).stem, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "title": L.title, "source": str(L.path), "program": _program_name(L), "edited": bool(api._edited),
        "scene": scene, "step_total": steps, "io": io_n, "has": has,
        "conn": {k: s[k] for k in CONN_KEYS if k in s}, "ai": {k: s[k] for k in AI_KEYS if k in s},
        "linked": {"modbus": bool(rt.link and getattr(rt.link, "connected", False)), "opc": bool(getattr(api, "_opc", None))},
        "agent_hist": list(getattr(api, "_agent_hist", None) or [])[-4:],
        "ui": {str(k): str(v) for k, v in (ui or {}).items()} if isinstance(ui, dict) else {},
    }
    return meta, parts


def api_data(api) -> Path:
    import sys
    return Path(sys.modules[type(api).__module__].DATA)      # app을 다시 import하지 않는다(앱은 __main__으로 돈다)


def signature(meta: dict, parts: dict) -> str:
    h = hashlib.sha1()
    h.update(json.dumps({k: v for k, v in meta.items() if k not in ("saved_at", "linked")}, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    for k in sorted(parts):
        h.update(k.encode("utf-8"))
        h.update(hashlib.sha1(parts[k]).digest())
    return h.hexdigest()


def write(path: Path, meta: dict, parts: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("save.json", json.dumps(meta, ensure_ascii=False, indent=1))
        for k, v in parts.items():
            z.writestr(k, v)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(buf.getvalue())
    os.replace(tmp, path)                                    # 쓰다가 꺼져도 예전 세이브가 깨지지 않게


def read(path: Path) -> tuple[dict, dict]:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "save.json" not in names:
            raise ValueError("세이브 파일이 아닙니다(save.json 없음)")
        meta = json.loads(z.read("save.json").decode("utf-8"))
        if meta.get("format") != FORMAT:
            raise ValueError("GXW Projector 세이브 파일이 아닙니다")
        parts = {n: z.read(n) for n in names if n != "save.json" and not n.endswith("/")}
    return meta, parts


def info(path: Path) -> dict | None:
    """목록에 보일 것(큰 파일은 읽지 않는다)"""
    try:
        p = Path(path)
        with zipfile.ZipFile(p) as z:
            meta = json.loads(z.read("save.json").decode("utf-8"))
        if meta.get("format") != FORMAT:
            return None
        conn = meta.get("conn") or {}
        return {"path": str(p), "file": p.name, "name": meta.get("name") or p.stem, "saved_at": meta.get("saved_at") or "", "mtime": p.stat().st_mtime,
                "title": meta.get("title") or "", "source": meta.get("source") or "", "scene": meta.get("scene") or "",
                "scene_name": Path(meta["scene"]).name if meta.get("scene") else "", "step_total": meta.get("step_total") or 0, "io": meta.get("io") or 0,
                "edited": bool(meta.get("edited")), "has": meta.get("has") or {}, "connect": conn.get("open_autoconnect") or "none",
                "port": conn.get("fio_port"), "ai": _ai_label(meta.get("ai") or {})}
    except Exception:  # noqa: BLE001 — 깨진 파일은 목록에서 뺀다
        return None


def _ai_label(ai: dict) -> str:
    p = ai.get("provider") or ""
    if p == "cli":
        return f"구독 {ai.get('cli_tool') or ''} {ai.get('cli_model') or ''}".strip()
    m = ai.get({"anthropic": "anthropic_model", "openai": "openai_model", "openrouter": "openrouter_model", "gemini": "gemini_model", "ollama": "ollama_model"}.get(p, ""), "")
    return f"{p} {m}".strip()


def _rotate(folder: Path, stem: str, keep: int) -> None:
    old = sorted(folder.glob(stem + "-*" + EXT), key=lambda x: x.stat().st_mtime, reverse=True)
    for f in old[keep:]:
        try:
            f.unlink()
        except OSError:
            pass


def save(api, path: Path | None = None, ui=None, auto=False) -> dict:
    """세이브 파일 쓰기. auto = 자동 저장(바뀐 것이 없으면 안 쓴다). 덮어쓰기 전에 한 시간에 한 번 예전 판을 history에."""
    if not api._loaded or not api._rt:
        return {"ok": False, "error": "먼저 프로젝트를 여세요"}
    data = api_data(api)
    meta, parts = pack(api, ui)
    sig = signature(meta, parts)
    out = Path(path) if path else default_path(data, api._loaded)
    if out.suffix.lower() != EXT:
        out = out.with_name(out.name + EXT)
    last = getattr(api, "_work_sig", None)
    if auto and last == (str(out), sig) and out.exists():
        return {"ok": True, "path": str(out), "same": True}
    if out.exists() and out.parent == saves_dir(data):       # 앱의 세이브 — 예전 판을 시간대마다 하나씩 남긴다(잘못된 것이 자동 저장으로 덮여도 돌아갈 수 있게)
        try:
            hist = saves_dir(data) / "history"
            tag = time.strftime("%Y%m%d-%H", time.localtime(out.stat().st_mtime))
            keep = hist / f"{out.stem}-{tag}{EXT}"
            if not keep.exists():
                hist.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(out, keep)
                _rotate(hist, out.stem, HISTORY_KEEP)
        except OSError:
            pass
    write(out, meta, parts)
    api._work_sig = (str(out), sig)
    return {"ok": True, "path": str(out), "name": meta["name"], "has": meta["has"], "size": out.stat().st_size}


def listing(api) -> list[dict]:
    """세이브 목록(가장 최근 것부터) — 앱의 세이브 폴더 + 다른 곳에 저장한 것(설정 saves). older = 그 작업의 예전 시점들"""
    data = api_data(api)
    sd = saves_dir(data)
    seen, rows = set(), []
    paths = list(sd.glob("*" + EXT)) if sd.is_dir() else []
    paths += [Path(p) for p in (api._settings.get().get("saves") or []) if p]
    for p in paths:
        k = os.path.normcase(os.path.abspath(str(p)))
        if k in seen or not Path(p).is_file():
            continue
        seen.add(k)
        i = info(p)
        if not i:
            continue
        i["app"] = Path(p).parent == sd
        older = []
        for folder, why in ((sd / "history", "자동 보관"), (sd / "이전", "불러오기 전")):
            if i["app"] and folder.is_dir():
                for h in folder.glob(Path(p).stem + "-*" + EXT):
                    older.append({"path": str(h), "at": time.strftime("%m-%d %H:%M", time.localtime(h.stat().st_mtime)), "mtime": h.stat().st_mtime, "why": why})
        i["older"] = sorted(older, key=lambda x: x["mtime"], reverse=True)[:HISTORY_KEEP]
        rows.append(i)
    rows += _legacy(api, {os.path.normcase(os.path.abspath(i["source"])) for i in rows if i["source"]})
    L = api._loaded
    cur = os.path.normcase(os.path.abspath(str(L.path))) if L else ""
    for i in rows:
        i["current"] = bool(cur and i["source"] and os.path.normcase(os.path.abspath(i["source"])) == cur)
    return sorted(rows, key=lambda x: x["mtime"], reverse=True)


def _legacy(api, covered: set) -> list[dict]:
    """세이브 파일이 생기기 전에 하던 작업(최근 파일 · data/projects) — 아직 세이브가 없어도 목록에 보인다(legacy).
    그 작업의 래더 편집본 · 매핑 · 설계 · 흐름도는 앱 데이터에 그대로 있으므로, 불러오기 = 그 파일을 열고 Factory IO를 그 장면으로 다시 여는 것. 한 번 열면 세이브가 생긴다."""
    import matflow
    import newproject
    data = api_data(api)
    s = api._settings.get()
    cands = [(str(r.get("path") or ""), str(r.get("title") or "")) for r in s.get("recent") or []]
    pd = data / "projects"
    if pd.is_dir():
        cands += [(str(p), p.stem) for p in pd.glob("*.txt")]
    out, seen = [], set(covered)
    for path, title in cands:
        k = os.path.normcase(os.path.abspath(path)) if path else ""
        p = Path(path)
        if not k or k in seen or not p.is_file() or p.suffix.lower() == ".factoryio":
            continue
        seen.add(k)
        mf = data / "maps" / newproject.map_file_name(path, title or p.stem)
        ef = data / "edits" / (mf.stem + ".il.txt")
        m = {}
        if mf.exists():
            try:
                m = json.loads(mf.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                m = {}
        scene = str(m.get("scene") or "")
        has = {"design": False, "flow": False, "scene": bool(scene and Path(scene).is_file()), "lines": 0, "steps": 0}
        times = [f.stat().st_mtime for f in (p, mf, ef) if f.exists()]
        if scene:
            sf = api._spec_file(scene)
            if sf.exists():
                times.append(sf.stat().st_mtime)
                try:
                    d = json.loads(sf.read_text(encoding="utf-8"))
                    has.update(design=True, lines=1 + len(d.get("lines") or []),
                               steps=len(d.get("steps") or []) + sum(len(x.get("steps") or []) for x in d.get("lines") or []))
                except ValueError:
                    pass
            ff = matflow.cfg_path(data, scene)
            if ff.exists():
                has["flow"] = True
                times.append(ff.stat().st_mtime)
        mt = max(times)
        out.append({"legacy": True, "app": False, "path": path, "file": p.name, "name": p.stem, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mt)),
                    "mtime": mt, "title": title, "source": path, "scene": scene, "scene_name": Path(scene).name if scene else "", "step_total": 0,
                    "io": sum(len(m.get(t) or {}) for t in ("inputs", "outputs", "input_registers", "holding_registers")), "edited": ef.exists(),
                    "has": has, "connect": s.get("open_autoconnect") or "none", "port": s.get("fio_port"), "ai": "", "older": []})
    return out


def _backup(f: Path, tag: str) -> None:
    try:
        shutil.copyfile(f, f.with_name(f"{f.name}.bak-{tag}"))
    except OSError:
        pass


def restore(api, path, scene_mode=None) -> dict:
    """세이브 파일 → 모두 제자리에 되돌리고 그 프로젝트를 연다.
    scene_mode: None = 장면 파일이 세이브 때와 다르면 묻는다({need_scene}) · "restore" = 세이브의 장면으로(지금 것은 백업) · "keep" = 지금 장면 그대로."""
    import matflow
    import newproject
    data = api_data(api)
    try:
        meta, parts = read(Path(path))
    except (OSError, ValueError, zipfile.BadZipFile, KeyError) as e:
        return {"ok": False, "error": f"세이브 파일을 읽지 못했습니다 ({e})"}
    tag = time.strftime("%Y%m%d-%H%M%S")
    scene = str(meta.get("scene") or "")
    sbytes = next((v for k, v in parts.items() if k.startswith("scene/")), None)
    sname = next((k.split("/", 1)[1] for k in parts if k.startswith("scene/")), "")
    # ---- 장면 파일: 사용자의 파일이라 다르면 묻는다
    scene_note = ""
    if scene and sbytes is not None:
        sp = Path(scene)
        if sp.is_file():
            if sp.read_bytes() != sbytes:
                if scene_mode not in ("restore", "keep"):
                    return {"ok": True, "need_scene": True, "path": str(path), "scene": scene, "name": meta.get("name") or "",
                            "saved_at": meta.get("saved_at") or "", "scene_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(sp.stat().st_mtime))}
                if scene_mode == "restore":
                    _backup(sp, "gxwsave-" + tag)
                    from gxw_ladder import sceneguard
                    sceneguard.write_bytes(sp, sbytes, "restore", "세이브 파일의 장면으로")     # 사용자가 [되돌리기]를 고른 것 — 기록만(sceneguard)
                    scene_note = "장면 파일을 세이브 때의 것으로 되돌렸습니다(지금 것은 백업)"
                else:
                    scene_note = "장면 파일은 지금 것 그대로(세이브 때와 다릅니다)"
        else:                                                # 장면 파일이 없다(다른 PC · 지움) → 제자리에, 폴더도 없으면 앱 폴더에
            if not sp.parent.is_dir():
                sp = data / "scenes" / (sname or sp.name)
                sp.parent.mkdir(parents=True, exist_ok=True)
            sp.write_bytes(sbytes)
            scene = str(sp)
            scene_note = f"장면 파일을 되살렸습니다 — {sp}"
    # ---- 하던 AI는 멈추고, 지금 작업은 남겨 둔다
    try:
        if getattr(api, "_halt_agent", None):
            api._halt_agent()
    except Exception:  # noqa: BLE001
        pass
    if api._loaded and api._rt:
        try:
            m0, p0 = pack(api, getattr(api, "_work_ui", None))
            bdir = saves_dir(data) / "이전"
            stem = safe(Path(api._loaded.path).stem)
            write(bdir / f"{stem}-{tag}{EXT}", m0, p0)
            _rotate(bdir, stem, BEFORE_KEEP)
        except Exception:  # noqa: BLE001 — 남기지 못해도 불러오기는 한다
            pass
    # ---- 래더 파일
    src = Path(str(meta.get("source") or ""))
    sb = next((v for k, v in parts.items() if k.startswith("source/")), None)
    prog = parts.get("program.il.txt", b"")
    if not src.is_file():
        if sb is not None:
            if not src.parent.is_dir():
                src = data / "projects" / src.name
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_bytes(sb)
        else:                                                # 원래 파일 없이 저장된 세이브 → 지금 래더를 명령 목록 프로젝트로
            src = data / "projects" / (safe(meta.get("name")) + ".txt")
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_bytes(prog)
    title = str(meta.get("title") or src.stem)
    maps = data / "maps"
    mf = maps / newproject.map_file_name(str(src), title)
    ef = data / "edits" / (mf.stem + ".il.txt")
    same_src = sb is not None and src.read_bytes() == sb
    if meta.get("edited") or not same_src:                   # 편집본(원래 파일이 그사이 달라졌어도 세이브의 래더가 열리게)
        if prog.strip():
            ef.parent.mkdir(parents=True, exist_ok=True)
            ef.write_bytes(prog)
    elif ef.exists():
        ef.unlink()
    # ---- 매핑 · 설계 · 흐름도 · 창고 칸 표
    if "mapping.json" in parts:
        try:
            m = json.loads(parts["mapping.json"].decode("utf-8"))
        except ValueError:
            m = None
        if isinstance(m, dict):
            if scene:
                m["scene"] = scene
            maps.mkdir(parents=True, exist_ok=True)
            mf.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    restored = ["래더", "I/O 매핑"]
    if "hmi.json" in parts:                                  # HMI · SCADA 화면 — 매핑 파일과 같은 이름
        hf = data / "hmi" / (mf.stem + ".json")
        if hf.exists() and hf.read_bytes() != parts["hmi.json"]:
            _backup(hf, tag)
        hf.parent.mkdir(parents=True, exist_ok=True)
        hf.write_bytes(parts["hmi.json"])
        restored.append("HMI · SCADA 화면")
    if scene:
        for key, f, label in (("spec.json", api._spec_file(scene), "공정 설계"), ("mflow.json", matflow.cfg_path(data, scene), "흐름도"),
                              ("stackers.json", data / "stackers" / (Path(scene).stem + ".json"), "창고 칸 표")):
            if key in parts:
                if f.exists() and f.read_bytes() != parts[key]:
                    bak = f.parent / "bak"
                    bak.mkdir(parents=True, exist_ok=True)
                    try:
                        shutil.copyfile(f, bak / f"{f.stem}-{tag}{f.suffix}")
                    except OSError:
                        pass
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(parts[key])
                restored.append(label)
    # ---- 연결 설정 · AI 연결
    s = api._settings.get()
    # AI 연결은 되돌리지 않는다 — 작업(래더·설정)과 AI는 따로다: 어떤 AI를 붙여도 작성된 래더·설정은 그대로 돌아야 하고,
    # 세이브를 불러왔다고 방금 붙인 AI가 예전 것으로 바뀌면 안 된다(사용자: "다른AI를 붙여도 … 다 작성된 레더나 설정은 그대로 구현되어야"). meta["ai"]는 기록용.
    patch = {k: v for k, v in (meta.get("conn") or {}).items() if k in CONN_KEYS and s.get(k) != v}
    ai_changed = any(k in AI_KEYS for k in patch)
    if patch:
        api._settings.update(**patch)
        if ai_changed:
            try:
                import aicli
                aicli.LAST_MODEL.clear()
            except Exception:  # noqa: BLE001
                pass
    if meta.get("agent_hist"):
        api._agent_hist = [str(x) for x in meta["agent_hist"]][-4:]
    for a in ("_qa_cache", "_part_cache", "_need_cache", "_missing_cache", "_repair_key", "_fio_ctl"):
        if hasattr(api, a):
            setattr(api, a, None)
    api._work_busy = True                                    # open_project가 '떠나기 전 자동 저장'을 하지 않게(방금 '이전'에 남겼다)
    try:
        r = api.open_project(str(src), meta.get("program"))
    finally:
        api._work_busy = False
    if not r.get("ok"):
        return r
    api._work_ui = dict(meta.get("ui") or {})
    conn = meta.get("conn") or {}
    r["work"] = {"name": meta.get("name") or src.stem, "file": str(path), "saved_at": meta.get("saved_at") or "", "restored": restored,
                 "scene": scene if scene and Path(scene).is_file() else "", "scene_note": scene_note, "ui": meta.get("ui") or {},
                 "old_source": str(meta.get("source") or ""), "source": str(src), "connect": conn.get("open_autoconnect") or "none",
                 "ai": _ai_label(meta.get("ai") or {}) if ai_changed else ""}
    r["settings"] = api._settings.get()
    return r
