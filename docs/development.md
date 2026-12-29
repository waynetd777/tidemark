# Development

Building, checking and changing Tidemark, on macOS and on Windows.

## Build

You need Rust, Node, Python 3 with Pillow (for the screenshots and icons), ruff, shellcheck and SwiftLint (for `make lint`), and a code-signing certificate for `make install-app` (see Signing and releasing, below).

```bash
git clone https://github.com/waynetd777/tidemark ~/Projects/tidemark
cd ~/Projects/tidemark
npm install
git config core.hooksPath .githooks   # the lint hook
make dev              # hot reload
cp signing.local.example signing.local   # then set your certificate's name in it
make install-app      # signed build, copied to /Applications
```

## Commands

| Command | What it does |
|---|---|
| `make dev` | Run with hot reload (Open at Login and the helper need the installed app) |
| `make install-app` | Build the signed app and replace the copy in /Applications. It quits a running Tidemark without reopening it, and stops and restarts the background helper if it is loaded |
| `make dmg` | Build the installer, `dist-release/Tidemark.dmg`, and the updater's files beside it (`Tidemark.app.tar.gz`, its `.sig`, `latest.json`). The first run asks to let the terminal control Finder, which lays out the window. macOS 27's Finder shows a disk image's dot-named items (`.background`, `.fseventsd`) and moves the icons down to make room for them, so the script flags them invisible and its layout puts them outside the window. Before uploading a DMG, open it and check the window: only the app, the arrow and Applications, level with each other. |
| `make release NOTES="…"` | Publish a release: bump, `make dmg`, commit, push, GitHub release, install (`tools/release.py`) |
| `make check` | Lint, Rust tests, TypeScript type-check and the Python tests (`tools/*_test.py`) |
| `make lint` | rustfmt, clippy, ESLint, Prettier, ruff, shellcheck and SwiftLint; fails on any warning |
| `make fmt` | Reformat everything in place |
| `make icons` | Redraw the icon artwork and regenerate the icon set |
| `make screenshots` | Retake the screenshots in `docs/images/` and the site's `site/img/*.webp` from demo data. It runs the debug build, so run `make dev` first to bring it up to date; needs Pillow |

- The pre-commit hook runs `make lint` for any commit that touches code.
- Screenshots come from demo data, never this Mac's: see [images/index.md](images/index.md).
- The docs show each screenshot in the reader's theme with a `<picture>` element, linked to [images/index.md](images/index.md), which lists them all in light and dark. A new screenshot goes in that list too.

## Signing and releasing

- macOS ties privacy grants to the signature, so builds use a certificate named in `signing.local` (copy `signing.local.example`): a self-signed one will do for `make app` and `make install-app`, but releases need a Developer ID Application certificate (below).
- To release: `make release NOTES="What's new"` (`tools/release.py`). It refuses to start without notes, with uncommitted changes, or unless `tools/notarize.py check` finds the Developer ID certificate and the notarytool profile, then moves to the next patch version once the current one has been released, that is, once `v<version>` is tagged on GitHub (`tools/bump_version.py`, which keeps `tauri.conf.json`, `package.json`, `Cargo.toml` and the lock files in step; `VERSION=2.2.0` sets it), builds the app, has Apple notarise it and staples the ticket (`tools/notarize.py app`, before the updater packs it), runs `make -o app dmg` (the notes go in the update offer), signs, notarises and staples the DMG (`tools/notarize.py dmg`), commits the bump as `Tidemark <version>`, pushes, creates the GitHub release with `Tidemark.dmg`, `Tidemark.app.tar.gz` and `latest.json`, and installs the app, opening it again if it was running. `INSTALL=0` skips the install, `DRY_RUN=1` prints the steps. After a failure, run it again: the unreleased version is kept.
- Releases are signed with a Developer ID Application certificate and notarised, so Gatekeeper opens them without a warning. Setting that up, once per Mac that releases:
  1. Xcode › Settings › Accounts › Manage Certificates › + › Developer ID Application (the team's Account Holder only). Check `security find-identity -v -p codesigning` lists it.
  2. Make an app-specific password at account.apple.com (Sign-In and Security), then store it in the keychain as a notarytool profile: `xcrun notarytool store-credentials apple-notary --apple-id <Apple ID> --team-id <Team ID>`, which asks for the password.
  3. In `signing.local`, set `APPLE_SIGNING_IDENTITY` to the Developer ID certificate's full name and `NOTARY_PROFILE = apple-notary`. `python3 tools/notarize.py check` says whether it's ready.
- Notarising takes a few minutes per submission, twice a release. `make app` and `make install-app` sign with the same certificate but don't notarise: an app built on this Mac isn't quarantined, so Gatekeeper doesn't ask. `make dmg` on its own doesn't notarise either.
- Full Disk Access is tied to the certificate, so the first build signed with the Developer ID certificate (installed or updated) needs Full Disk Access granted once more.
- The hardened runtime, which notarisation requires, is on for every signed build. `src-tauri/Entitlements.plist` holds the one exception the app needs: sending Apple Events, for Get Info's Finder window.
- Updates: the installed app checks the latest release's `latest.json` 20 seconds after launch and then daily (`src-tauri/src/updates.rs`, endpoint and public key in `tauri.conf.json` under `plugins.updater`), and installs only a package signed with the matching private key, `~/.tauri/waynetd777-updater.key`, which `tools/update_files.py` signs with. The key is not in the repo: keep a copy somewhere safe, because without it no installed copy will accept another update. Installing stops the background helper while the app is replaced and starts it again on the new build, as `make install-app` does. `python3 tools/update_files.py --notes "…"` adds notes to the update prompt.
- `TIDEMARK_TIMING=1 "/Applications/Tidemark.app/Contents/MacOS/Tidemark"` prints startup timings.

## Windows

Tidemark builds and runs on Windows 10 and 11 (64-bit) too. The Makefile's targets are macOS's; on Windows use npm and the Tauri CLI directly.

You need Rust with the MSVC toolchain, Node, Python 3, and Visual Studio Build Tools with the "Desktop development with C++" workload. WebView2 ships with Windows 10 and 11.

```powershell
git clone https://github.com/waynetd777/tidemark
cd tidemark
npm ci
npx tauri dev       # hot reload
npx tauri build     # the installer, in src-tauri/target/release/bundle/nsis
```

- The installer is NSIS, installed per user (`src-tauri/tauri.windows.conf.json`, with `src-tauri/windows/hooks.nsh`); updates install in passive mode, with a progress window.
- The Rust tests run on Windows with `cargo test --lib` in `src-tauri`. CI runs clippy and the tests on `windows-latest` for every push to main that touches the code (`.github/workflows/windows-tests.yml`), so code that only builds on macOS is caught on the push that adds it.
- CodeQL code scanning (`.github/workflows/codeql.yml`) checks the Rust, TypeScript, Python and workflows on every push to main, on pull requests and weekly; its alerts are under the repository's Security tab. GitHub's default CodeQL setup can't scan Rust, so it's off and this workflow replaces it.
- Windows' code lives in `*_win.rs` modules beside the macOS ones: `system_win.rs` (GPU, disk I/O, memory split and pressure, cooling, core kinds, from the performance counters), `power_win.rs` (the battery), `crashes_win.rs` (the Application event log), `recorder_win.rs` (the background helper), `login_win.rs` (the Run key, for the helper and Open at Login), `single_instance_win.rs` (one copy per session), `snap_win.rs` (the maximise button's snap layouts), with `dirlist.rs` for the folder walk and `volume.rs` for paths and drives.
- The main window has no title bar on Windows either: `lib.rs` turns its decorations off (in code, since a `tauri.windows.conf.json` window list would replace the shared one rather than merge into it), `src/WindowControls.tsx` draws minimise, maximise and close at the top right, and close goes through the window's close request, so it hides to the notification area as the native X did. The top bar and sidebar are drag regions on both systems (`DRAG` in `src/App.tsx`); neither scrolls, and their buttons and fields keep their clicks. Windows 11's snap layouts need the maximise button to answer the system's hit-test as `HTMAXBUTTON`, which the page can't (the pointer there is over WebView2's window, another process's), so `snap_win.rs` puts a child window over the button, placed by the `window_max_button` command; it maximises on a click and reports hover back as `window-controls-hover`. The window-state file never restores decorations (`STATE_FLAGS`).
- One copy per session is settled first thing in `run` (`single_instance_win.rs`), not by tauri-plugin-single-instance alone: the plugin takes its mutex inside the builder and makes its hidden hand-over window only afterwards, so a copy started in that gap found the mutex taken and no window and ran on as a full instance. The guard owns a second named mutex (`<identifier>-launch`) from the start; a copy that can't take it waits for the first copy's plugin window, hands its arguments over through it in the plugin's own format (payload kind 1543 in 2.5.4: check it against the plugin's `platform_impl/windows.rs` when the plugin is upgraded) and exits, and after a minute without an answer says so and exits rather than run on. Release builds only, as the plugin. `python tools/single_instance_burst.py --exe src-tauri/target/release/Tidemark.exe` launches a build eight times in a burst and checks that one copy is left.
- Paths keep macOS's form inside the app, with `/` the system drive's root, and are shown in Windows' form (`C:\Users\…`) by `shown` in `src/util.ts`. The words and keys that differ (Finder or File Explorer, ⌘ or Ctrl) are in `src/keys.ts`.

### Writing for both platforms

The in-app help (`src/help/*.md`, also Ask's guide) and these docs are written once for both. Mark what only one platform has:

- `<!-- mac -->…<!-- /mac -->` for macOS only, `<!-- windows -->…<!-- /windows -->` for Windows only, and `<!-- github -->…<!-- /github -->` for the words that join the two on GitHub, which shows both; the help never shows them. For example `<!-- mac -->Finder<!-- /mac --><!-- github --> (Mac) or <!-- /github --><!-- windows -->File Explorer<!-- /windows --><!-- github --> (Windows)<!-- /github -->`.
- Markers are written exactly so, don't nest, and each opener has its closer. `forPlatform` in `src/guides.ts` (and `src-tauri/src/assistant/mod.rs` for Ask's copy) drops the github parts, then the other platform's, then the markers, and squeezes blank lines. To keep a list or a table whole, put the opener at the end of the line before a platform's bullet or row and the closer at the end of that bullet or row, not on lines of their own, which break a table on GitHub.
- Write shortcuts as macOS does (⌘1, ⌘⇧R, ⌘-click): the app shows Ctrl on Windows. Prefer neutral words ("your computer", "the disk") to markers where they read naturally.
- A `##` heading is a section the help opens by title (`FOR_SCREEN` in `src/Help.tsx`). A heading that differs by platform needs both titles there.

## Where things live

| What | Where |
|---|---|
| Scans, settings, the history, the helper's log (`helper.log`) | `~/Library/Application Support/Tidemark/`, or on Windows `%LOCALAPPDATA%\com.wayned.tidemark\` (see [Recording](recording.md#the-history)) |
| Ask's working folders, one per AI tool | `~/Library/Application Support/com.wayned.tidemark/`, or on Windows `%APPDATA%\com.wayned.tidemark\` |
| Scanning and disk commands | `src-tauri/src/scan.rs`, `disk.rs`, `cache.rs` |
| The recorder and incidents | `src-tauri/src/monitor.rs` |
| Energy, GPU and memory, crashes | `src-tauri/src/energy.rs`, `system.rs`, `crashes.rs`; on Windows `power_win.rs`, `system_win.rs`, `crashes_win.rs` |
| History and trends | `src-tauri/src/history.rs`, `trends.rs` |
| Schedule, the background helper, Open at Login | `src-tauri/src/schedule.rs`, `recorder.rs`, `login_item.rs`, `login_launch.rs`; on Windows `recorder_win.rs`, `login_win.rs` |
| Updates | `src-tauri/src/updates.rs`, its dialog `src/Update.tsx`, `tools/update_files.py` |
| The menu-bar window (the notification area's on Windows) | `src-tauri/src/tray.rs`, `src/Tray.tsx` |
| The window, sidebar and shortcuts | `src/App.tsx` |
| Screens and charts | `src/Now.tsx`, `Performance.tsx` (Recent), `Trends.tsx`, `Settings.tsx`, `charts.tsx`, `status.ts` |
| Ask | `src/Ask.tsx`, `askDetails.ts`, `src-tauri/src/assistant/` |
| The map and file table | `src/Treemap.tsx`, `src/FileTable.tsx` |
| In-app help | `src/help/*.md`, loaded by `src/guides.ts`, which keeps this platform's parts |
| Platform words and keys, paths shown Windows' way | `src/keys.ts`, `src/util.ts` (`shown`), `src-tauri/src/volume.rs` |
| Installer and icons | `tools/dmg/`, `tools/make_icons.py`, `design/icon.png`; on Windows `src-tauri/tauri.windows.conf.json`, `src-tauri/windows/` |
