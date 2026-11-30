#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSN Account ID — zero-copy grabber.

Opens Sony's sign-in in your normal browser (existing session => instant
redirect), then watches the browser's own history database for the
.../remoteplay/redirect?code=... entry, exchanges it, and prints the ID.

No clipboard, no manual copy, no third-party service.
"""
import base64
import glob
import json
import os
import re
import shutil
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
import webbrowser

try:
    sys.stdout.reconfigure(encoding="utf-8")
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

HISTORY_GLOBS = [
    os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*\History"),
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data\*\History"),
    os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\*\History"),
]


def say(*a):
    print(*a, flush=True)


def build_login_url(force_login=False) -> str:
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
        "PlatformPrivacyWs1": "minimal",
    }
    if force_login:
        q["prompt"] = "always"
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
        headers={"Authorization": basic_auth(), "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        tok = json.loads(r.read().decode("utf-8"))
    req2 = urllib.request.Request(
        TOKEN_URL + "/" + urllib.parse.quote(tok["access_token"]),
        headers={"Authorization": basic_auth()},
    )
    with urllib.request.urlopen(req2, timeout=30) as r:
        info = json.loads(r.read().decode("utf-8"))
    return tok, info


def chrome_now_us() -> int:
    return int((time.time() + 11644473600) * 1_000_000)


def scan_history(since_us: int):
    tmpdir = os.path.join(os.environ.get("TEMP", "."), "psn-hist-scan")
    os.makedirs(tmpdir, exist_ok=True)
    found = []
    for pattern in HISTORY_GLOBS:
        for hist in glob.glob(pattern):
            try:
                dst = os.path.join(tmpdir, "h.db")
                shutil.copyfile(hist, dst)
                wal = hist + "-wal"
                if os.path.exists(wal):
                    shutil.copyfile(wal, dst + "-wal")
                con = sqlite3.connect(dst)
                rows = con.execute(
                    "select url from urls where last_visit_time > ? and url like '%/remoteplay/redirect?%' order by last_visit_time desc limit 5",
                    (since_us,),
                ).fetchall()
                con.close()
                found += [r[0] for r in rows]
            except Exception:
                continue
    return found


def main() -> int:
    force = "--login" in sys.argv
    url = build_login_url(force_login=force)
    say("[*] opening Sony sign-in in your default browser ...")
    say("[*] if it asks you to sign in, do it once; otherwise it redirects by itself.")
    if "--no-open" not in sys.argv:
        try:
            webbrowser.open(url)
        except Exception as e:
            say("[!] browser open failed:", e)
            say(url)
    else:
        say("[*] --no-open: paste this URL yourself:")
        say(url)

    start = chrome_now_us()
    deadline = time.time() + 1800
    tried = []
    while time.time() < deadline:
        for u in scan_history(start):
            m = CODE_RE.search(u)
            if not m:
                continue
            code = m.group(1)
            if code in tried:
                continue
            tried.append(code)
            say(f"[*] new code seen in browser history: {code}")
            try:
                tok, info = exchange(code)
            except Exception as e:
                say(f"[!] exchange failed for {code}: {e}")
                continue
            uid = int(info["user_id"])
            b64 = base64.b64encode(uid.to_bytes(8, "little")).decode()
            say("=" * 46)
            say(f"  numeric Account ID : {uid}")
            say(f"  base64  Account ID : {b64}")
            say("=" * 46)
            with open("psn-account-id.txt", "w", encoding="utf-8") as f:
                f.write(f"numeric={uid}\nbase64={b64}\n")
            return 0
        time.sleep(1)
    say("[!] timed out")
    return 1


if __name__ == "__main__":
    sys.exit(main())
