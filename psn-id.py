#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fetch your own PSN Account ID (numeric + Base64) using Sony's own sign-in.

Adapted from chiaki-ng's scripts/psn-account-id.py (same OAuth client as the
official Remote Play Windows client). No third-party service, no NPSSO.

Usage:
    python psn-id.py              # opens the Sony login page, then watches clipboard
    python psn-id.py "<url>"      # exchange an already-obtained redirect URL
"""
import base64
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import webbrowser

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
    raw = f"{CLIENT_ID}:{CLIENT_SECRET}".encode()
    return "Basic " + base64.b64encode(raw).decode()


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
    with urllib.request.urlopen(req, timeout=30) as resp:
        token_json = json.loads(resp.read().decode("utf-8"))

    access = token_json["access_token"]
    req2 = urllib.request.Request(
        TOKEN_URL + "/" + urllib.parse.quote(access),
        headers={"Authorization": basic_auth()},
    )
    with urllib.request.urlopen(req2, timeout=30) as resp:
        info = json.loads(resp.read().decode("utf-8"))
    return token_json, info


def report(info: dict):
    user_id = int(info["user_id"])
    b64 = base64.b64encode(user_id.to_bytes(8, "little")).decode()
    print()
    print("---------------------------------------------")
    print("numeric Account ID :", user_id)
    print("base64  Account ID :", b64)
    print("---------------------------------------------")
    with open("psn-account-id.txt", "w", encoding="utf-8") as f:
        f.write(f"onlineId/numeric={user_id}\nbase64={b64}\n")
    return b64


def from_url(url: str):
    m = CODE_RE.search(url)
    if not m:
        print("[!] no ?code= found in that URL")
        return 1
    code = urllib.parse.unquote(m.group(1))
    print("[*] exchanging authorization code ...")
    token_json, info = exchange(code)
    print("[*] token ok, expires_in =", token_json.get("expires_in"))
    print("[*] account info keys:", sorted(info.keys()))
    report(info)
    return 0


def watch_clipboard():
    import tkinter

    root = tkinter.Tk()
    root.withdraw()

    def clip() -> str:
        try:
            return root.clipboard_get()
        except Exception:
            return ""

    initial = clip()
    deadline = time.time() + 15 * 60
    while time.time() < deadline:
        text = clip()
        if text and text != initial:
            m = CODE_RE.search(text)
            if m:
                print("\n[*] caught redirect URL from clipboard")
                return text
        time.sleep(1)
    root.destroy()
    return ""


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1].startswith("http"):
        return from_url(sys.argv[1])

    url = build_login_url()
    print("=" * 60)
    print("PSN Account ID helper (Sony OAuth, no third-party service)")
    print("=" * 60)
    print()
    print("[1] A browser window will open. Sign in with the PSN account")
    print("    whose Account ID you want (e.g. YourPSN_ID).")
    print("[2] After signing in, the page will land on a 'redirect' URL.")
    print("    Copy that full URL from the address bar (Ctrl+C).")
    print("[3] This script watches the clipboard and picks it up by itself.")
    print()
    print("If no browser opens, paste this URL manually:")
    print()
    print(url)
    print()
    try:
        webbrowser.open(url)
    except Exception as e:
        print("[!] could not open browser:", e)

    raw = watch_clipboard()
    if not raw:
        print("[!] timed out waiting for the redirect URL")
        return 1
    return from_url(raw)


if __name__ == "__main__":
    sys.exit(main())
