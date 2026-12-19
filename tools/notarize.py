#!/usr/bin/env python3
# Copyright (c) 2026 Wayne Davies
# SPDX-License-Identifier: GPL-3.0-or-later (see LICENSE at the repository root)

"""Notarises the release build with Apple and staples the ticket to it, so Gatekeeper opens it
without a warning, offline too. make release runs it (tools/release.py); it needs a Developer ID
Application certificate in APPLE_SIGNING_IDENTITY and a notarytool keychain profile in
NOTARY_PROFILE, both in signing.local (signing.local.example says how to make them).

    python3 tools/notarize.py check    # are signing.local and the profile ready? Fails if not
    python3 tools/notarize.py app      # after make app: the .app, before the updater packs it
    python3 tools/notarize.py dmg      # after make dmg: signs the DMG, then the same

The password stays in the keychain: notarytool reads it from the profile.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = json.loads((ROOT / "src-tauri/tauri.conf.json").read_text())["productName"]
APP = ROOT / f"src-tauri/target/release/bundle/macos/{NAME}.app"
DMG = ROOT / f"dist-release/{NAME.replace(' ', '-')}.dmg"  # tools/dmg/make_dmg.py writes it
DEVELOPER_ID = "Developer ID Application:"


def settings(text: str) -> dict[str, str]:
    """signing.local's `KEY = value` lines, as make reads them (comments and blanks skipped)."""
    out = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if "=" in line:
            key, value = (part.strip() for part in line.split("=", 1))
            out[key] = value
    return out


def problems(conf: dict[str, str]) -> list[str]:
    """What stops a notarised release, from signing.local's settings."""
    out = []
    if not conf.get("APPLE_SIGNING_IDENTITY", "").startswith(DEVELOPER_ID):
        out.append(f"APPLE_SIGNING_IDENTITY in signing.local isn't a {DEVELOPER_ID} … one")
    if not conf.get("NOTARY_PROFILE"):
        out.append("NOTARY_PROFILE in signing.local isn't set")
    return out


def run(*cmd: str) -> str:
    print("+", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)  # says why, below
    if result.returncode:
        sys.exit(f"notarize: {cmd[0]} {cmd[1]} failed:\n{result.stdout}{result.stderr}")
    return result.stdout


def submit(path: Path, profile: str):
    """Sends `path` to Apple, waits for the verdict, prints the log when it's refused."""
    out = json.loads(
        run(
            "xcrun",
            "notarytool",
            "submit",
            str(path),
            "--keychain-profile",
            profile,
            "--wait",
            "--output-format",
            "json",
        )
    )
    if out.get("status") != "Accepted":
        log = subprocess.run(
            ["xcrun", "notarytool", "log", out.get("id", ""), "--keychain-profile", profile],
            capture_output=True,
            text=True,
            check=False,  # the verdict is already known; the log is extra
        )
        sys.exit(
            f"notarize: Apple said {out.get('status')} for {path.name}\n{log.stdout}{log.stderr}"
        )
    print(f"notarised {path.name}")


def main():
    what = sys.argv[1] if len(sys.argv) == 2 else ""
    if what not in ("check", "app", "dmg"):
        sys.exit("usage: notarize.py check|app|dmg")
    local = ROOT / "signing.local"
    conf = settings(local.read_text() if local.exists() else "")
    if found := problems(conf):
        sys.exit(
            "notarize: can't notarise:\n  "
            + "\n  ".join(found)
            + "\n(signing.local.example says how to set them up)"
        )
    identity, profile = conf["APPLE_SIGNING_IDENTITY"], conf["NOTARY_PROFILE"]
    if what == "check":
        if identity not in run("security", "find-identity", "-v", "-p", "codesigning"):
            sys.exit(f"notarize: no valid {identity!r} with its private key in the keychain")
        run("xcrun", "notarytool", "history", "--keychain-profile", profile)
        print("ready to notarise")
    elif what == "app":
        with tempfile.TemporaryDirectory() as tmp:
            # notarytool takes a zip, a pkg or a dmg, not a bare .app.
            zipped = Path(tmp) / f"{APP.stem}.zip"
            run("ditto", "-c", "-k", "--keepParent", str(APP), str(zipped))
            submit(zipped, profile)
        run("xcrun", "stapler", "staple", str(APP))
    else:
        run("codesign", "--force", "--timestamp", "--sign", identity, str(DMG))
        submit(DMG, profile)
        run("xcrun", "stapler", "staple", str(DMG))
        run(
            "spctl",
            "--assess",
            "--type",
            "open",
            "--context",
            "context:primary-signature",
            "-v",
            str(DMG),
        )


if __name__ == "__main__":
    main()
