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

from browser_locate import find_chromium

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

def find_browser():
    """Return a Chromium-based browser executable, or None."""
    return find_chromium()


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


def _exchange_once(code: str):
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
    with urllib.request.urlopen(req, timeout=45) as r:
        token_json = json.loads(r.read().decode("utf-8"))
    access = token_json["access_token"]
    req2 = urllib.request.Request(
        TOKEN_URL + "/" + urllib.parse.quote(access),
        headers={"Authorization": basic_auth()},
    )
    with urllib.request.urlopen(req2, timeout=45) as r:
        info = json.loads(r.read().decode("utf-8"))
    return token_json, info


def exchange(code: str, attempts: int = 3):
    """Exchange the code, retrying on transport errors (not on HTTP 400)."""
    last = None
    for attempt in range(1, attempts + 1):
        try:
            return _exchange_once(code)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[:300]
            if exc.code == 400:
                raise RuntimeError(
                    "索尼拒绝了这枚 code（HTTP 400）。它是一次性的，"
                    "可能已过期或被用掉，需要重新登录拿新 code。\n" + detail
                ) from None
            last = exc
            say(f"[!] attempt {attempt}/{attempts} failed: HTTP {exc.code}")
        except Exception as exc:  # network / TLS hiccups
            last = exc
            say(f"[!] attempt {attempt}/{attempts} failed: {type(exc).__name__}: {exc}")
        if attempt < attempts:
            time.sleep(2 * attempt)
    raise last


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
    except Exception as exc:
        say(f"[!] token exchange failed: {exc}")
        say("[!] 提示：这通常是网络抖动/代理不稳；code 只能用一次，")
        say("    重试请重新运行脚本、重新登录拿一枚新 code。")
        return 1
    report(info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
