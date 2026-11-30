#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Environment self-check for the PSN Account ID helper."""
import importlib.util
import os
import sys
import urllib.error
import urllib.request

OK, WARN, FAIL = "OK", "WARN", "FAIL"
rows = []
failed = False


def add(name, status, detail=""):
    global failed
    rows.append((name, status, detail))
    if status == FAIL:
        failed = True


def main() -> int:
    # Python
    ver = sys.version.split()[0]
    if sys.version_info >= (3, 8):
        add("Python", OK, ver)
    else:
        add("Python", FAIL, f"{ver} (need 3.8+)")

    # stdlib modules
    for mod, required in [
        ("urllib.request", True),
        ("sqlite3", True),
        ("base64", True),
        ("tkinter", False),
    ]:
        spec = importlib.util.find_spec(mod.split(".")[0])
        if spec is None:
            add(mod, FAIL if required else WARN, "missing")
        else:
            add(mod, OK)

    # browser
    try:
        from browser_locate import default_browser_exe, find_chromium, is_chromium

        default = default_browser_exe()
        chosen = find_chromium()
        if chosen:
            tag = "default" if is_chromium(default) and os.path.normcase(chosen) == os.path.normcase(default) else "fallback"
            add("Browser", OK, "{} ({})".format(os.path.basename(chosen), tag))
        else:
            add("Browser", WARN, "no Chromium browser found (manual URL mode still works)")
    except Exception as exc:  # noqa: BLE001 - report, never crash the check
        add("Browser", WARN, "probe failed: {}".format(exc))

    # network
    url = "https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/authorize"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            add("Sony auth endpoint", OK, f"HTTP {r.status}")
    except urllib.error.HTTPError as e:
        # 4xx here is fine: it means we reached Sony, we just sent no parameters.
        add("Sony auth endpoint", OK, f"reachable (HTTP {e.code})")
    except Exception as e:
        add("Sony auth endpoint", WARN, f"{type(e).__name__}: {e}")

    width = max(len(r[0]) for r in rows) + 2
    print()
    print("PSN Account ID - environment check")
    print("-" * (width + 14))
    for name, status, detail in rows:
        print(f"{status:<5} {name:<{width}} {detail}")
    print("-" * (width + 14))
    print()
    if failed:
        print("One or more required items failed. Fix them and retry.")
        return 1
    print("Environment looks usable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
