"""Xiaohongshu platform implementation (BasePlatform contract)."""

from contextlib import suppress
from typing import Callable, List, Optional

from core.base_platform import BasePlatform, VideoInfo
from core.quality import build_video_quality_options, select_quality_option
from platforms.xiaohongshu.api import fetch_note_dict
from platforms.xiaohongshu.note_parser import (
    parse_note_to_video_info,
    parse_profile_card_to_video_info,
)
from platforms.xiaohongshu.profile_fetcher import fetch_all_profile_notes
from platforms.xiaohongshu.url_parser import (
    DEFAULT_USER_AGENT,
    decode_ref,
    extract_note_ref,
    extract_profile_ref,
    resolve_short_url,
    sanitize_filename,
)


class XiaohongshuPlatform(BasePlatform):
    """Xiaohongshu (小红书) downloader platform."""

    @property
    def name(self) -> str:
        return 'xiaohongshu'

    @property
    def display_name(self) -> str:
        return '小红书'

    @property
    def cookie_domain(self) -> str:
        return '.xiaohongshu.com'

    @property
    def login_url(self) -> str:
        return 'https://www.xiaohongshu.com/explore'

    @property
    def session_cookie_names(self) -> list:
        return ['web_session', 'id_token']

    @property
    def queue_item_extra_keys(self) -> tuple:
        return ('lazy_resolve', 'xhs_note_ref', 'caption_text')

    def extract_video_id(self, url: str) -> Optional[str]:
        return extract_note_ref(url)

    def extract_profile_id(self, url: str) -> Optional[str]:
        return extract_profile_ref(url)

    def resolve_short_url(self, url: str, raise_on_error: bool = False) -> Optional[str]:
        return resolve_short_url(url, raise_on_error=raise_on_error)

    def sanitize_filename(self, title: str) -> str:
        return sanitize_filename(title)

    def build_download_headers(self, cookies: dict) -> dict:
        return {
            'User-Agent': DEFAULT_USER_AGENT,
            'Referer': 'https://www.xiaohongshu.com/',
            'Origin': 'https://www.xiaohongshu.com',
        }

    def get_video_info(self, video_id: str, cookies: dict) -> VideoInfo:
        note_id, _token, _source = decode_ref(video_id)
        note = fetch_note_dict(video_id, cookies or {})
        return parse_note_to_video_info(note, fallback_note_id=note_id)

    def get_profile_videos(
        self,
        profile_id: str,
        cookies: dict,
        progress_callback: Optional[Callable[[int, int, bool], None]] = None,
        *,
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
        cancel_event=None,
    ) -> List[VideoInfo]:
        author, cards = fetch_all_profile_notes(
            profile_id, cookies or {}, progress_callback, cancel_event=cancel_event
        )
        results: List[VideoInfo] = []
        for card in cards:
            info = parse_profile_card_to_video_info(card, author_name=author)
            if info is not None:
                results.append(info)
        return results

    def resolve_download_media(
        self,
        item_data: dict,
        cookies: dict,
        quality_preference: str = 'highest',
    ) -> dict:
        """Resolve a lazy profile card into full video URLs or image items + caption text."""
        note_ref = item_data.get('xhs_note_ref') or item_data.get('video_id') or ''
        info = self.get_video_info(note_ref, cookies or {})
        extra = info.extra or {}
        if info.images:
            return {
                'media_type': 'image',
                'images': info.images,
                'video_urls': [],
                'audio_urls': [],
                'caption_text': extra.get('caption_text', ''),
            }
        options = build_video_quality_options(info)
        selected = select_quality_option(options, quality_preference)
        video_urls = [
            u for u in (selected.get('url') or info.video_url or '', *(selected.get('backup_urls') or [])) if u
        ]
        return {
            'media_type': 'video',
            'images': [],
            'video_urls': video_urls,
            'audio_urls': [],
            'caption_text': extra.get('caption_text', ''),
        }

    @property
    def auto_shows_login_prompt(self) -> bool:
        return True

    @staticmethod
    def has_login_prompt(page) -> bool:
        """Return True once Xiaohongshu's auto-popup login/QR modal is visibly rendered."""
        with suppress(Exception):
            return bool(
                page.evaluate(
                    """() => {
                        const els = document.querySelectorAll('.login-container, .qrcode-img');
                        for (const el of els) {
                            const style = window.getComputedStyle(el);
                            if (!style || style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
                                continue;
                            }
                            const rect = el.getBoundingClientRect();
                            if (rect.width > 0 && rect.height > 0) return true;
                        }
                        return false;
                    }"""
                )
            )
        return False

    @staticmethod
    def is_browser_logged_in(page, cookies: list, initial_cookies: dict) -> bool:
        """Detect real Xiaohongshu login while ignoring guest `web_session` cookies."""
        cookie_map = {c.get('name'): str(c.get('value') or '').strip() for c in (cookies or [])}
        web_session = cookie_map.get('web_session') or ''
        id_token = cookie_map.get('id_token') or ''
        if not web_session and not id_token:
            return False

        # In a fresh browser context, `id_token` is only issued after real user authentication.
        if id_token:
            return True

        initial_session = str((initial_cookies or {}).get('web_session') or '').strip()
        session_upgraded = bool(web_session and initial_session and web_session != initial_session)

        with suppress(Exception):
            dom_logged_in = page.evaluate(
                """() => {
                    const isVisible = (el) => {
                        if (!el) return false;
                        const style = window.getComputedStyle(el);
                        if (!style || style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
                            return false;
                        }
                        const rect = el.getBoundingClientRect();
                        return rect.width > 0 && rect.height > 0;
                    };
                    for (const el of document.querySelectorAll('.login-container, .qrcode-img')) {
                        if (isVisible(el)) return false;
                    }
                    const s = window.__INITIAL_STATE__;
                    if (s && s.user) {
                        const logged = s.user.loggedIn;
                        if (logged === true || (logged && logged._value === true) || (logged && logged.value === true)) {
                            return true;
                        }
                    }
                    const navSel = '.side-bar a[href*="/user/profile/"], nav a[href*="/user/profile/"], a.user[href*="/user/profile/"]';
                    for (const a of document.querySelectorAll(navSel)) {
                        if (isVisible(a)) return true;
                    }
                    for (const a of document.querySelectorAll('a[href*="/user/profile/"]')) {
                        if (isVisible(a) && (a.textContent || '').trim() === '我') return true;
                    }
                    return false;
                }"""
            )
            if dom_logged_in:
                return True

        return session_upgraded and not XiaohongshuPlatform.has_login_prompt(page)
