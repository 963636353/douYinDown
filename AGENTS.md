# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## Project Overview

Douyin (TikTok China) media downloader with a modular QFluentWidgets GUI ("青柠视频下载"). Supports browser QR-code login (Playwright via local Edge/Chrome), `a_bogus` API signing, share-text URL extraction, single video/image/Live Photo downloads, collection selection, author profile pagination, structured error diagnosis, and concurrent downloads. Designed for extensibility — add new platforms by implementing `BasePlatform`.

## Commands

```powershell
# Activate venv (.venv preferred, fallback venv)
.\.venv\Scripts\Activate.ps1

# Launch the GUI app
python main.py

# CLI fallback (legacy, still works)
python douyin_downloader.py

# Install client dependencies
python -m pip install -r requirements.txt

# Run full unit + GUI test suite (requires server requirements too)
python -m unittest discover -s tests -v
```

## Architecture

```
main.py                         — entry point: registers platforms, launches GUI
│
├── core/                       — platform-agnostic infrastructure
│   ├── base_platform.py        — BasePlatform ABC + VideoInfo/VideoVariant/ImageItem/CollectionInfo
│   ├── cookie_manager.py       — Netscape-format cookie persistence (per platform)
│   ├── browser_login.py        — Playwright login orchestrator (Edge → Chrome)
│   ├── chromedriver_util.py    — legacy CLI ChromeDriver auto-download & cache
│   ├── downloader.py           — streaming video & multi-fallback image/Live Photo downloader
│   ├── url_extractor.py        — extract & deduplicate URLs from share copy / mixed text
│   ├── quality.py              — video quality normalization & preference matching
│   ├── parse_service.py        — batch parse orchestrator (collection / video / profile)
│   ├── error_diagnosis.py      — structured error diagnosis & actionable recovery guidance
│   ├── update_checker.py       — remote version & startup announcement checker
│   ├── payment_config.py       — payment API endpoint & local credential paths
│   └── paths.py                — runtime path resolution (source vs PyInstaller exe)
│
├── platforms/                  — one package per platform
│   └── douyin/
│       ├── platform.py         — DouyinPlatform(BasePlatform) API & pagination
│       ├── api.py              — a_bogus signing, param building, endpoints
│       ├── aweme_parser.py     — Aweme JSON → VideoInfo/ImageItem/VideoVariant parser
│       └── url_parser.py       — URL parsing (video/note/collection/profile) & filename sanitize
│
├── gui/                        — QFluentWidgets interface
│   ├── app.py                  — MainWindow, navigation, status bar, update/announcement dialogs
│   ├── download_tab.py         — download page UI orchestration & concurrent queue
│   ├── collection_dialog.py    — collection episode selection dialog
│   ├── error_widgets.py        — ParseNoticeBanner, ParseFailureDialog, DownloadErrorDialog
│   ├── compact_style.py        — compact spacing/sizing & light/dark theme helpers
│   ├── login_tab.py            — QR login & cookie management
│   ├── settings_tab.py         — config.json editor (dir, proxy, concurrency, cover)
│   ├── about_tab.py            — version, author contact, computer ID, tutorial links
│   ├── authorization_tab.py    — background authorization check & download stats reporting
│   ├── payment_dialog.py       — expired-license plan selection & QR payment dialog
│   └── widgets.py              — ProgressPanel, DownloadList
│
├── payment_kit/                — client payment/UUID identity/license/stats helper package
├── 服务端/                     — standalone payment, license, stats & update server
├── tests/                      — unittest suite (API, images, collections, diagnosis, GUI, server)
├── cookies/                    — per-platform cookie files (Netscape format, gitignored)
├── downloads/                  — downloaded media output (gitignored)
├── logs/                       — runtime logs (gitignored)
└── config.json                 — user preferences (gitignored; see config.example.json)
```

## Adding a New Platform

1. Create `platforms/<name>/` with `platform.py`, `api.py`, `url_parser.py`
2. Implement `BasePlatform` in `platform.py`
3. Register in `main.py` by appending to the `platforms` list
4. Cookie manager and browser login work automatically via the base class contract

## Key Dependencies

- `f2` — provides `f2.utils.abogus` for `a_bogus` signing and browser fingerprint generation
- `playwright` — GUI QR login via local Edge (fallback Chrome)
- `undetected_chromedriver` / `selenium` — legacy CLI login only (`douyin_downloader.py`)
- `PyQt5` + `PyQt-Fluent-Widgets` — QFluentWidgets GUI component library
- `requests` — HTTP client for API calls and streaming downloads

## Data Flow

1. **Login** → `LoginTab` → `browser_login.perform_browser_login(platform)` → local Edge/Chrome opens → user scans QR → cookies saved to `cookies/<name>_cookies.txt`
2. **Parse URL** → `core.url_extractor.extract_urls` → `core.parse_service.run_batch_parse` → `platform.extract_*` / `platform.get_*` → `VideoInfo` / `CollectionInfo` (or structured `ErrorDiagnosis`)
3. **Download** → `DownloadTab._start_download_batch` → authorization check → `core.downloader.download_video` / `download_images` → streams to `downloads/` with progress reported via Qt signals

## Key Files

- `config.json` — user settings (download directory, proxy, concurrency)
- `cookies/<platform>_cookies.txt` — persisted login cookies
- Existing `douyin_cookies.txt` at root is auto-migrated to `cookies/douyin_cookies.txt` on first run
