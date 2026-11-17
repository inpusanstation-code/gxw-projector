"""WebView2 런타임 확인·자동 설치.

pywebview는 WebView2가 없으면 오류 없이 IE(MSHTML) 엔진으로 바꿔 띄워 화면이 깨진다.
run.bat이 먼저 설치해 두고, 앱을 직접 실행했을 때는 main() 첫 줄의 require_webview2()가 대신한다.
"""
import sys

WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"
WEBVIEW2_SETUP_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"   # Microsoft 공식 Evergreen Bootstrapper(약 2MB)
WEBVIEW2_KEYS = ("{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}", "{2CD8A007-E189-409D-A2C8-9AF4EF3C72AA}",   # 런타임, 베타
                 "{0D50BFEC-CD6A-4F9A-964C-C7416E3ACB10}", "{65C35B14-6C1D-4122-AC46-7148CC9D6497}")   # 개발, 카나리


def webview2_version():
    """설치된 WebView2 런타임 버전 ('' = 없음) — pywebview와 같은 레지스트리 키를 본다. Windows가 아니면 '-'."""
    if sys.platform != "win32":
        return "-"
    import winreg
    for key in WEBVIEW2_KEYS:
        for root, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
                          (winreg.HKEY_CURRENT_USER, "Software")):
            try:
                with winreg.OpenKey(root, rf"{sub}\Microsoft\EdgeUpdate\Clients\{key}") as k:
                    v = str(winreg.QueryValueEx(k, "pv")[0])
                if v and v != "0.0.0.0":
                    return v
            except OSError:
                pass
    return ""


def install_webview2():
    """WebView2 설치 프로그램을 Microsoft에서 받아 조용히 설치한다. 관리자 권한이 없으면 이 사용자에게만 설치된다. 설치되면 True."""
    import os
    import subprocess
    import tempfile
    import urllib.request
    exe = os.path.join(tempfile.gettempdir(), "MicrosoftEdgeWebview2Setup.exe")
    try:
        urllib.request.urlretrieve(WEBVIEW2_SETUP_URL, exe)
        subprocess.run([exe, "/silent", "/install"], timeout=900, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        try:
            os.remove(exe)
        except OSError:
            pass
    return bool(webview2_version())


def require_webview2(app_name):
    """WebView2가 없으면(깨진 화면 대신) 자동 설치를 제안하고, 설치되면 그대로 실행한다. 안 되면 안내하고 종료.
    pythonw로 실행돼 콘솔이 없으므로 안내는 Windows 메시지 창으로."""
    if webview2_version():
        return
    import ctypes
    import webbrowser
    box = ctypes.windll.user32.MessageBoxW
    title = f"{app_name} — WebView2 런타임 필요"
    msg = (f"{app_name}은(는) 화면을 그리는 데 Microsoft Edge WebView2 런타임이 필요한데, 이 PC에서 찾지 못했습니다.\n\n"
           "지금 Microsoft에서 받아 자동으로 설치할까요? (인터넷 필요, 1~2분, 관리자 권한 없이도 됩니다)\n"
           "설치하는 동안 창이 따로 뜨지 않습니다. 끝나면 앱이 바로 열립니다.")
    if box(None, msg, title, 0x24) == 6:   # 예/아니오 + 물음표 아이콘, 6 = 예
        if install_webview2():
            return
        if box(None, "자동 설치에 실패했습니다. 인터넷 연결을 확인하거나, 설치 페이지에서 'Evergreen Bootstrapper'를 받아 "
                     "설치한 뒤 다시 실행하세요.\n\n지금 설치 페이지를 열까요?", title, 0x34) == 6:
            webbrowser.open(WEBVIEW2_URL)
    sys.exit(1)
