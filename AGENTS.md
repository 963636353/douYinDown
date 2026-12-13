# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## Project Overview

Douyin (TikTok China), Bilibili, and Xiaohongshu media downloader with a modular QFluentWidgets GUI ("青柠视频下载"). Supports Douyin browser QR-code login (Playwright via local Edge/Chrome) & `a_bogus` API signing, Bilibili in-app QR-code login & WBI signing, Xiaohongshu browser QR-code login, SSR note parsing & Playwright profile scrolling, bundled FFmpeg DASH muxing & `.m4a`/`.mp3` audio extraction, WebP-to-JPG image compatibility & `.txt` caption export, share-text URL extraction, single video/image/Live Photo/multi-P/bangumi downloads, collection selection, author/UP profile pagination, structured error diagnosis, and concurrent downloads. Designed for extensibility — add new platforms by implementing `BasePlatform`.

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
│   ├── downloader.py           — streaming video, DASH muxing, audio stream & image/Live Photo downloader
│   ├── media_postprocess.py    — non-standard image (WebP) → JPG conversion & .txt caption exporter
│   ├── download_runner.py      — batch renumbering, media dispatch, progress throttle & Explorer opener
│   ├── ffmpeg_util.py          — FFmpeg discovery (bundled/imageio-ffmpeg/PATH), mux & MP3 conversion
│   ├── changelog.py            — structured recent changelog data & HTML formatter
│   ├── url_extractor.py        — extract & deduplicate URLs from share copy / mixed text
│   ├── quality.py              — video quality normalization & preference matching
│   ├── parse_service.py        — batch parse orchestrator (collection / video / profile)
│   ├── error_diagnosis.py      — structured error diagnosis & cross-platform recovery guidance
│   ├── update_checker.py       — remote version (`APP_VERSION`) & startup announcement checker
│   ├── payment_config.py       — payment API endpoint & local credential paths
│   └── paths.py                — runtime path resolution (source vs PyInstaller exe)
│
├── platforms/                  — one package per platform
│   ├── douyin/
│   │   ├── platform.py         — DouyinPlatform(BasePlatform) API & pagination
│   │   ├── api.py              — a_bogus signing, param building, endpoints
│   │   ├── aweme_parser.py     — Aweme JSON → VideoInfo/ImageItem/VideoVariant parser
│   │   └── url_parser.py       — URL parsing (video/note/collection/profile) & filename sanitize
│   ├── bilibili/
│   │   ├── platform.py         — BilibiliPlatform(BasePlatform) UGC/multi-P/bangumi/collection/space
│   │   ├── api.py              — Bilibili HTTP/WBI endpoints & unified error handling
│   │   ├── wbi.py              — WBI key caching & query signing
│   │   ├── qr_login.py         — official QR login polling & buvid3/buvid4 initialization
│   │   ├── stream_parser.py    — DASH (AVC-first) & durl fallback stream parser
│   │   ├── collection_parser.py — multi-P, ugc_season, series, favlist, bangumi & space builders
│   │   └── url_parser.py       — BV/av/b23.tv/ep/ss/season/series/favlist/space URL parser
│   └── xiaohongshu/
│       ├── platform.py         — XiaohongshuPlatform(BasePlatform), lazy profile resolve & login guard
│       ├── api.py              — SSR note/profile HTTP fetching & risk-control error handling
│       ├── note_parser.py      — __INITIAL_STATE__ video/image/Live Photo, profile SSR & caption parser
│       ├── profile_fetcher.py  — SSR fast path + headless Playwright scroll interception for full profile
│       └── url_parser.py       — explore/discovery/profile/xhslink.com parser with xsec_token support
│
├── gui/                        — QFluentWidgets interface
│   ├── app.py                  — MainWindow, left navigation, status bar & startup flow
│   ├── startup_dialogs.py      — UpdateDialog, UpdateCheckFailedDialog, AnnouncementDialog
│   ├── download_tab.py         — Douyin download page & reusable queue/batch base tab
│   ├── bilibili_download_tab.py — dedicated Bilibili download tab (4K/DASH, m4a/mp3, quick QR)
│   ├── xiaohongshu_download_tab.py — dedicated Xiaohongshu tab (caption .txt, WebP→JPG, quick login)
│   ├── download_feedback.py    — queue item builder, batch summary dialog & InfoBar helpers
│   ├── platform_icons.py       — inline SVG brand badge icons for Douyin, Bilibili & Xiaohongshu
│   ├── bilibili_qr_dialog.py   — in-app Bilibili QR login dialog
│   ├── collection_dialog.py    — collection/multi-P/bangumi episode selection dialog
│   ├── error_widgets.py        — ParseNoticeBanner, ParseFailureDialog, DownloadErrorDialog
│   ├── parse_progress_banner.py — animated indeterminate parse progress banner with stop action
│   ├── compact_style.py        — compact spacing/sizing & light/dark theme helpers
│   ├── login_tab.py            — multi-platform QR login & cookie management
│   ├── settings_tab.py         — config.json editor (dir, proxy, concurrency)
│   ├── about_tab.py            — version, author contact, computer ID, tutorial links
│   ├── authorization_tab.py    — background authorization check & download stats reporting
│   ├── payment_dialog.py       — expired-license changelog, plan selection & QR payment dialog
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
