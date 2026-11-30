#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Locate a Chromium-based browser on Windows without hardcoding paths.

Resolution order:
  1. The system default browser (registry: UrlAssociations\\<scheme>\\UserChoice)
  2. App Paths registry entries for msedge.exe / chrome.exe
  3. Common install roots expanded from %ProgramFiles%, %ProgramFiles(x86)%,
     %LocalAppData%, plus anything on PATH

Only Chromium-based browsers expose the DevTools HTTP endpoint this project
relies on, so Firefox/Safari are intentionally skipped.
"""
import os
import shutil

CHROMIUM_EXES = ("msedge.exe", "chrome.exe", "brave.exe", "vivaldi.exe")

# Standard layout relative to a Program Files root (no absolute drive letters).
INSTALL_RELS = (
    r"Microsoft\Edge\Application\msedge.exe",
    r"Google\Chrome\Application\chrome.exe",
    r"BraveSoftware\Brave-Browser\Application\brave.exe",
    r"Vivaldi\Application\vivaldi.exe",
)


def _parse_exe(cmdline):
    """Extract the executable path from a shell 'open' command line."""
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
    """Resolve the user's default browser from the registry."""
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


def from_app_paths(name):
    """Look up an installed browser through App Paths."""
    try:
        import winreg
    except ImportError:
        return None
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + name
            with winreg.OpenKey(root, path) as k:
                exe = _parse_exe(winreg.QueryValueEx(k, "")[0])
                if exe and os.path.exists(exe):
                    return exe
        except OSError:
            continue
    return None


def candidates():
    """Yield browser executables from env-expanded roots and PATH."""
    roots = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LocalAppData"),
    ]
    seen = set()
    for root in roots:
        if not root:
            continue
        for rel in INSTALL_RELS:
            path = os.path.join(root, rel)
            if os.path.exists(path) and path.lower() not in seen:
                seen.add(path.lower())
                yield path
    for name in CHROMIUM_EXES:
        path = shutil.which(name)
        if path and path.lower() not in seen:
            seen.add(path.lower())
            yield path


def is_chromium(path):
    return bool(path) and os.path.basename(path).lower() in CHROMIUM_EXES


def find_chromium():
    """Return the best Chromium executable path, or None."""
    exe = default_browser_exe()
    if is_chromium(exe):
        return exe

    for name in ("msedge.exe", "chrome.exe", "brave.exe"):
        exe = from_app_paths(name)
        if exe:
            return exe

    for path in candidates():
        return path
    return None
