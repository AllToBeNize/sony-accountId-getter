#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSN Account ID — one-click helper.

Flow:
  1. Starts Edge/Chrome with a throw-away profile and Sony's sign-in page.
  2. You log in once in that window.
  3. The script watches the browser tab (DevTools endpoint) and the clipboard,
     catches the ?code=... redirect by itself, exchanges it, prints:
        numeric Account ID + Base64 Account ID
  4. Browser window is closed automatically.

No third-party service, no NPSSO, password never leaves Sony's page.
"""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

if sys.version_info < (3, 8):
    sys.exit("Python 3.8+ is required (got %s)." % sys.version.split()[0])

CLIENT_ID = "ba495a24-818c-472b-b12d-ff231c1b5745"
CLIENT_SECRET = "mvaiZkRsAsI1IBkY"
REDIRECT = "https://remoteplay.dl.playstation.net/remoteplay/redirect"
AUTH_URL = "https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/authorize"
TOKEN_URL = "https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/token"

CODE_RE = re.compile(r"[?&]code=([A-Za-z0-9._~\-]+)")


def say(*a):
    print(*a, flush=True)

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]

CHROMIUM_EXES = {"msedge.exe", "chrome.exe", "brave.exe", "vivaldi.exe"}


def _parse_exe(cmdline: str):
    """Extract the executable path from a shell open command."""
    cmdline = (cmdline or "").strip()
    if not cmdline:
        return None
    if cmdline.startswith('"'):
        end = cmdline.find('"', 1)
        if end > 0:
            return os.path.expandvars(cmdline[1:end])
        return None
    return os.path.expandvars(cmdline.split(" ")[0])


def default_browser_exe():
    """Resolve the user's default browser from the registry.

    Returns the executable path, or None if it cannot be resolved.
    """
    try:
        import winreg
    except ImportError:
        return None

    for scheme in ("https", "http"):
        try:
            key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\{}\UserChoice".format(scheme)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                prog_id = winreg.QueryValueEx(k, "ProgId")[0]
        except OSError:
            continue
        if not prog_id:
            continue
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id + r"\shell\open\command") as k:
                exe = _parse_exe(winreg.QueryValueEx(k, "")[0])
        except OSError:
            continue
        if exe and os.path.exists(exe):
            return exe
    return None


def _from_app_paths(name: str):
    """Look up an installed browser through App Paths (no hardcoded drive)."""
    try:
        import winreg
    except ImportError:
        return None
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + name) as k:
                exe = _parse_exe(winreg.QueryValueEx(k, "")[0])
                if exe and os.path.exists(exe):
                    return exe
        except OSError:
            continue
    return None


def find_browser():
    """Prefer the system default browser, then any known Chromium browser.

    Only Chromium-based browsers expose the DevTools endpoint we need.
    """
    exe = default_browser_exe()
    if exe and os.path.basename(exe).lower() in CHROMIUM_EXES:
        return exe

    for name in ("msedge.exe", "chrome.exe"):
        exe = _from_app_paths(name)
        if exe:
            return exe

    for p in BROWSERS:
        if os.path.exists(p):
            return p
    return None


def build_login_url() -> str:
    q = {
        "service_entity": "urn:service-entity:psn",
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT,
        "scope": "psn:clientapp",
        "request_locale": "en_US",
        "ui": "pr",
        "service_logo": "ps",
        "layout_type": "popup",
        "smcid": "remoteplay",
        "prompt": "always",
        "PlatformPrivacyWs1": "minimal",
    }
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def basic_auth() -> str:
    return "Basic " + base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()


def exchange(code: str):
    body = urllib.parse.urlencode(
        {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT}
    ).encode()
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={
            "Authorization": basic_auth(),
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        token_json = json.loads(r.read().decode("utf-8"))
    access = token_json["access_token"]
    req2 = urllib.request.Request(
        TOKEN_URL + "/" + urllib.parse.quote(access),
        headers={"Authorization": basic_auth()},
    )
    with urllib.request.urlopen(req2, timeout=30) as r:
        info = json.loads(r.read().decode("utf-8"))
    return token_json, info


def report(info: dict) -> str:
    user_id = int(info["user_id"])
    b64 = base64.b64encode(user_id.to_bytes(8, "little")).decode()
    say("")
    say("=" * 46)
    say(f"  numeric Account ID : {user_id}")
    say(f"  base64  Account ID : {b64}")
    say("=" * 46)
    with open("psn-account-id.txt", "w", encoding="utf-8") as f:
        f.write(f"numeric={user_id}\nbase64={b64}\n")
    say("saved -> psn-account-id.txt")
    return b64


def devtools_targets(port: int):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return []


def code_from_targets(port: int):
    for t in devtools_targets(port):
        url = t.get("url") or ""
        if "remoteplay" in url:
            m = CODE_RE.search(url)
            if m:
                return url, m.group(1)
    return None, None


def make_clipboard_reader():
    try:
        import tkinter

        root = tkinter.Tk()
        root.withdraw()

        def read():
            try:
                return root.clipboard_get()
            except Exception:
                return ""

        return read
    except Exception:
        return lambda: ""


def main() -> int:
    url = build_login_url()
    browser = find_browser()
    if not browser:
        say("[!] Edge/Chrome not found. Open this URL manually and copy the redirect URL:")
        say(url)
        return 1

    profile = os.path.join(tempfile.gettempdir(), "psn-id-profile")
    port = 9222
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
        port = 9333
    except Exception:
        pass

    say("[*] starting browser ...")
    proc = subprocess.Popen(
        [
            browser,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=Translate,msEdgeTranslate",
            url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    say("[*] sign in with the PSN account you want the ID for.")
    say("[*] waiting for the redirect (max 10 min) ...")
    read_clip = make_clipboard_reader()
    initial_clip = read_clip()

    code = None
    source = None
    deadline = time.time() + 600
    while time.time() < deadline:
        page, c = code_from_targets(port)
        if c:
            code, source = c, "browser tab"
            break
        clip = read_clip()
        if clip and clip != initial_clip:
            m = CODE_RE.search(clip)
            if m and "redirect" in clip:
                code, source = m.group(1), "clipboard"
                break
        time.sleep(0.3)

    try:
        proc.terminate()
    except Exception:
        pass

    if not code:
        say("[!] timed out: no redirect code captured")
        return 1

    say(f"[*] captured code ({source}): {code}")
    say("[*] exchanging for token ...")
    try:
        token_json, info = exchange(code)
    except urllib.error.HTTPError as e:
        say(f"[!] token exchange failed: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:300]}")
        return 1
    report(info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
