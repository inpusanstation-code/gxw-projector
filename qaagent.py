"""AI 자율 QA — 연결된 AI(구독 Claude Code CLI)가 **앱의 조작 창구를 직접 쥐고** 공장이 끝까지 돌 때까지 스스로 실험·수정·확인을 되풀이한다.

사용자: "앱에서 연결된 AI가 방금 니가 한 작업들을 스스로 하게끔 앱에서 구성을 하고 설정을 니가 만들어 놓으라고".
예전 방식(기록 + 그림 한 장 → 설계 수정안)은 AI에게 손이 없어 시간 값만 바꾸며 헛돌았다. 여기서는 AI가 도구를 직접 부른다(agenttools.py · mcp_server.py):
설비를 하나씩 켜 보기 · 되돌림 신호 점검 · 화면 찍기 · 설계 고쳐 래더 다시 만들기 · 장면 설정·자리 고치기 · Factory IO 다시 열기 · 처음부터 돌려 지켜보기.

- `Agent(api, goal)`(스레드): 조작 창구를 '조작' 수준으로 잠깐 올리고(override — 사용자의 설정은 그대로) 꺼져 있으면 켠다 → 임시 폴더에 MCP 설정 파일과 지침 파일 →
  `claude -p --output-format stream-json --verbose --mcp-config <파일> --strict-mcp-config --allowedTools mcp__gxw --tools "" --system-prompt-file <파일>` (할 일은 표준 입력).
  옵션은 `claude --help`에서 확인한 것만(2.1.x). 앱의 창구 말고는 아무 도구도 없다(파일·명령 실행 없음).
- 나오는 줄(JSON)을 읽어 `log`에 쌓는다: AI의 말 · 부른 도구 · 끝 결과. 화면은 `view()`를 1초마다 묻는다.
- 끝나면(멈춰도) override를 치우고, 앱이 창구를 켰던 것이면 끈다. 강제해 둔 장치는 풀지 않는다(AI가 마지막에 gxw_start로 돌려 놓게 지침에 적었다).
- 지금은 Claude Code만(다른 CLI는 도구 연결 옵션을 확인하지 못했다).
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import aicli

SERVER = "gxw"
MAX_LOG = 600

PLAYBOOK = """너는 GXW Ladder 앱에 연결된 QA 기술자다. 앱의 도구(mcp__gxw__*)로 사용자의 Factory IO 공장을 직접 움직여, 부품이 흐름의 시작부터 끝까지 **실제로** 가게 만든다.
말로 추리하지 말고 손으로 확인해라. 사용자는 "문제 없다"는 답을 가장 싫어한다 — 끝까지 간 횟수가 늘지 않으면 문제는 있다.

[일하는 순서]
1. gxw_status · gxw_flow_state · gxw_design_get으로 지금 상태와 설계를 읽는다. 연결이 안 돼 있으면 gxw_connect(role tcp_client).
2. gxw_start로 처음부터 돌리고 gxw_watch로 지켜본다(한 번에 60~90초, 필요하면 되풀이). 단계가 어디서 서는지, 끝까지 간 횟수가 느는지 본다.
3. 서는 곳이 있으면 그 자리에서 **원인을 실험으로** 찾는다:
   - gxw_watch(until = 그 구간에 들어온 것을 알리는 센서, stop_plc = true)로 부품을 그 자리에 세운다(STOP에서는 래더가 방해하지 않는다).
   - gxw_selfcheck(near = 그 설비의 장치)로 설비가 실제로 움직이는지 본다. 되돌림 신호가 안 오면 **막혀 있다** — gxw_layout(near)로 곁 0.6 m 안에 무엇이 있는지 본다.
   - gxw_pulse로 설비를 하나씩 켜 보고 바뀐 센서를 본다. gxw_screenshot(near)로 부품이 어디에 서 있는지 본다(위 카메라).
   - 순서를 손으로(gxw_pulse keep=true · gxw_force) 끝까지 한 번 성공시킨 뒤에만 설계에 옮긴다.
4. 고친다 — 고칠 수 있는 것은 셋이다:
   - 설계(gxw_design_apply): 단계의 outs · until · sets, 단계 넣기/빼기. 래더는 설계에서 다시 만들어진다. 래더를 직접 고치지 않는다.
   - 장면 설정(gxw_scene_settings): Emitter 간격·개수, 센서 감지 거리.
   - 설비의 자리·방향(gxw_scene_move): 앱이 넣은 센서·Emitter가 다른 설비를 막거나 방향이 틀렸을 때. 사용자가 놓은 큰 설비(랙·크레인·컨베이어)는 **기본 장면과 비교해 근거가 있을 때만**.
   장면 파일을 고쳤으면 gxw_fio_refresh로 Factory IO를 다시 연다(1~3분).
5. gxw_start로 처음부터 다시 돌려 확인한다. **끝까지 간 횟수가 2번 이상 늘고**, gxw_screenshot으로 마지막 자리(창고·랙·회수)에 제품이 제대로 놓인 것을 본 뒤에만 끝났다고 한다.
6. 끝낼 때: 공장을 gxw_start로 돌려 둔 채(강제를 남기지 않는다) 한국어로 보고한다 — 찾은 원인(무엇으로 확인했는지) · 고친 것 · 확인한 것 · 아직 안 된 것.

[실제 공장에서 확인된 사실 — 먼저 의심할 것]
- 위치 결정기(PositioningRightBar): Clamp는 제품을 로봇 쪽으로 밀어 집게 바로 아래에 놓는다. Clamp를 켜도 Clamped가 안 켜지면 곁에 놓인 센서 같은 것이 클램프를 막고 있는 것이다 → 그 센서를 옮긴다.
  집는 순서: 컨베이어로 바에 붙이기 → 컨베이어 정지 → Clamp → Clamped 켜짐 → Z 내림 → 집게의 Detected 켜짐 → Grab 0.5초 → Clamp 풀고 Z 올림(1초) → X(1.5초) → Z 내림(1초) → Grab 풂 → Z 올림 → X 복귀.
  Detected를 기다리던 것을 '시간'으로 바꾸는 것은 고친 것이 아니다(빈손으로 지나간다).
- Emitter: 간격(Min/MaxTimeToEmit)이 0이면 켜져 있는 동안 같은 자리에 겹쳐 나온다(팔레트 세 장) → 간격 60, 출력은 0.3초만. 팔레트 Emitter는 롤러의 방향(Forward)과 나란해야 한다 — 가로로 나오면 롤러 옆 틀에 얹혀 움직이지 않는다.
- 엘리베이터: 층의 (하)·(상) 센서가 **둘 다** 켜져야 높이가 맞다. (상)에서 멈추면 조금 높아 들어오는 팔레트가 턱에 걸린다 → (상)까지 간 뒤 저속(하강 + 저속)으로 (하)가 켜질 때까지 내리는 단계를 넣는다.
- 스태커 크레인(Numerical): Target 55 = 입고 자리, 1~54 = 칸(1 = 입고 쪽 첫 열 맨 아래). 입고: 포크를 컨베이어 쪽으로(그쪽 Limit) → Lift 1초 → 포크 접기(Middle Limit) → Target = 칸 → 1초 뒤 Moving-X·Moving-Z 꺼짐 →
  포크를 랙 쪽으로(그쪽 Limit) → Lift 끄고 1초 → 포크 접기 → Target 55. 칸 번호는 sets[{dev, value: 0, add_done: true}](바퀴마다 하나씩).
  팔레트는 입고 컨베이어에서 **포크의 가운데**(크레인 레일에서 1.125 m)에 서야 한다 — 컨베이어 끝까지 가서 서면 치우쳐 실려 크레인이 움직일 때 랙에 걸려 떨어진다 → 끝 센서를 0.25 m 앞으로 옮긴다.
- 설비 사이의 간격이 의심되면 계산하지 말고 gxw_stock_scene으로 기본 장면의 같은 설비와 비교한다(창고는 'Automated Warehouse', 조립은 'Assembler', 엘리베이터는 'Elevator (Basic)').
  사용자가 놓은 자리가 기본 장면과 같으면 옮기지 않는다.
- 맨 부품은 롤러 컨베이어·엘리베이터에 못 올린다(롤러 사이로 빠진다) — 팔레트에 실은 뒤에만.
- 시간은 실제 초다. Factory IO는 보통 4배속으로 돌고 있다(컨베이어가 1초에 1.8 m쯤 간다). 센서로 넘어갈 수 있는 곳은 센서로.

[지킬 것]
- 한 번에 한 가지 원인만 고치고 돌려서 확인한다. 같은 것을 두 번 고쳐도 안 풀리면 원인이 다른 것이다 — 실험을 다시 한다.
- 태그·장치 이름을 지어내지 않는다(gxw_layout · gxw_design_get에 있는 것만).
- 사용자의 파일은 도구가 백업을 남긴다. 그래도 장면의 자리를 옮기는 것은 화면과 기본 장면으로 확인한 것만.
- 도구가 거절되거나 막히면 같은 것을 되풀이하지 말고, 무엇이 안 됐는지 보고에 적는다.
"""


class Agent(threading.Thread):
    """state: starting | running | done | failed | stopped.  log[{t, kind say|tool|result|error|info, text}]"""

    def __init__(self, api, goal: str = "", minutes: float = 40):
        super().__init__(daemon=True)
        self.api, self.goal, self.minutes = api, (goal or "").strip(), float(minutes)
        self.state, self.log, self.summary, self.error = "starting", [], "", ""
        self.t0, self.calls, self.proc = time.time(), 0, None
        self._stop_ev = threading.Event()
        self._started_mcp = False

    # ---- 화면이 묻는 것
    def view(self, since: int = 0) -> dict:
        return {"state": self.state, "sec": round(time.time() - self.t0), "calls": self.calls, "summary": self.summary, "error": self.error,
                "n": len(self.log), "log": self.log[int(since or 0):]}

    def halt(self):
        self._stop_ev.set()
        p = self.proc
        if p and p.poll() is None:
            try:
                p.kill()
            except OSError:
                pass

    def _add(self, kind, text):
        self.log.append({"t": round(time.time() - self.t0), "kind": kind, "text": str(text)[:1500]})
        del self.log[:-MAX_LOG]

    # ---- 돌리기
    def _task(self) -> str:
        scene = ""
        try:
            scene = (self.api._rt.mapping.get("scene") or "") if self.api._rt else ""
        except Exception:  # noqa: BLE001
            pass
        return ("할 일: 이 프로젝트의 공장이 시작부터 끝까지 돌게 만들어라. 끝까지 간 횟수가 2번 이상 늘고 화면으로 마지막 자리를 확인할 때까지 스스로 실험하고 고쳐라.\n"
                + (f"사용자가 본 것 · 바라는 것: {self.goal}\n" if self.goal else "")
                + (f"이어진 장면 파일: {scene}\n" if scene else "")
                + f"쓸 수 있는 시간은 {int(self.minutes)}분쯤이다. 먼저 gxw_status부터.")

    def run(self):
        api, mcp = self.api, self.api._mcp
        exe = aicli.find("claude")
        if not exe:
            self.state, self.error = "failed", "Claude Code가 이 PC에 없습니다 — 설정 → AI 연결 → 구독 플랜에서 설치·로그인하세요(자율 QA는 지금 Claude Code로만 됩니다)"
            return
        work = tempfile.mkdtemp(prefix="gxw-agent-")
        try:
            mcp.override = "control"
            if not mcp.httpd:
                if not mcp.start(int(api._settings.get().get("mcp_port") or 8770)):
                    raise OSError(mcp.error or "AI 조작 창구를 열지 못했습니다")
                self._started_mcp = True
            cfg = Path(work) / "mcp.json"
            cfg.write_text(json.dumps({"mcpServers": {SERVER: {"type": "http", "url": mcp.url, "headers": {"Authorization": f"Bearer {mcp.token}"}}}}), encoding="utf-8")
            book = Path(work) / "playbook.txt"
            book.write_text(PLAYBOOK, encoding="utf-8")
            model = (api._settings.get().get("cli_model") or "").strip()
            cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--mcp-config", str(cfg), "--strict-mcp-config",
                   "--allowedTools", f"mcp__{SERVER}", "--tools", "", "--no-session-persistence", "--system-prompt-file", str(book)]
            cmd += ["--model", model] if model else []
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=work,
                                         creationflags=getattr(aicli, "_NO_WINDOW", 0))
            self.proc.stdin.write(self._task().encode("utf-8"))
            self.proc.stdin.close()
            self.state = "running"
            self._add("info", "AI가 공장을 붙잡았습니다 — 도구를 부르는 대로 여기에 적힙니다")
            threading.Thread(target=self._watchdog, daemon=True).start()
            err_tail = []
            threading.Thread(target=lambda: err_tail.extend(self.proc.stderr.read().decode("utf-8", "replace")[-600:].splitlines()), daemon=True).start()
            for raw in self.proc.stdout:
                self._line(raw.decode("utf-8", "replace").strip())
            code = self.proc.wait()
            if self._stop_ev.is_set():
                self.state = "stopped"
                self._add("info", "멈췄습니다")
            elif code != 0 and not self.summary:
                self.state, self.error = "failed", f"Claude Code가 오류로 끝났습니다 (코드 {code}): {' '.join(err_tail)[-300:]}"
            else:
                self.state = "done"
        except OSError as e:
            self.state, self.error = "failed", str(e)
        finally:
            mcp.override = None
            if self._started_mcp and api._settings.get().get("mcp_level", "off") == "off":
                mcp.stop()
            try:
                import shutil
                shutil.rmtree(work, ignore_errors=True)
            except Exception:  # noqa: BLE001
                pass
            if self.error:
                self._add("error", self.error)

    def _watchdog(self):
        end = self.t0 + self.minutes * 60 + 120
        while self.proc and self.proc.poll() is None:
            if time.time() > end:
                self._add("error", "시간이 다 됐습니다 — 여기서 멈춥니다")
                self.halt()
                return
            time.sleep(2)

    def _line(self, s: str):
        if not s:
            return
        try:
            ev = json.loads(s)
        except ValueError:
            return
        kind = ev.get("type")
        if kind == "assistant":
            for b in (ev.get("message") or {}).get("content") or []:
                if b.get("type") == "text" and b.get("text", "").strip():
                    self._add("say", b["text"].strip())
                elif b.get("type") == "tool_use":
                    self.calls += 1
                    name = str(b.get("name") or "").replace(f"mcp__{SERVER}__", "")
                    self._add("tool", f"{name} {json.dumps(b.get('input') or {}, ensure_ascii=False)[:300]}")
        elif kind == "user":
            for b in (ev.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
                    c = b.get("content")
                    txt = " ".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else str(c)
                    self._add("error", "도구가 거절·실패: " + txt[:300])
        elif kind == "result":
            self.summary = str(ev.get("result") or "").strip()
            if ev.get("is_error"):
                self.error = self.summary[:400] or "AI가 오류로 끝났습니다"
            self._add("result", self.summary or "(끝 — 보고 글 없음)")
