"""Xiaohongshu SSR __INITIAL_STATE__ parser, media extractor & caption formatter."""

import json
import re
from datetime import datetime
from typing import List, Optional, Tuple

from core.base_platform import ImageItem, VideoInfo, VideoVariant
from platforms.xiaohongshu.url_parser import encode_ref, sanitize_filename

_STATE_MARKER = 'window.__INITIAL_STATE__='
_JS_SCAN_RE = re.compile(
    r'"(?:\\.|[^"\\])*"'
    r'|new\s+(?:Map|Set|Date|RegExp)\s*\('
    r'|\bvoid\s+0\b'
    r'|-?\b(?:undefined|NaN|Infinity)\b'
)
_ORIGIN_VIDEO_HOST = 'https://sns-video-bd.xhscdn.com/'


def _skip_balanced_parens(text: str, open_paren_pos: int) -> int:
    """Return index immediately after matching ')' for '(' at open_paren_pos."""
    depth = 1
    i = open_paren_pos + 1
    n = len(text)
    in_str = False
    while i < n and depth > 0:
        ch = text[i]
        if in_str:
            if ch == '\\':
                i += 2
                continue
            if ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
        i += 1
    return i


def _sanitize_js_to_json(raw_js: str) -> str:
    """Convert JS-only tokens (undefined, new Map/Set/Date, NaN, Infinity) outside strings to JSON."""
    out = []
    pos = 0
    for match in _JS_SCAN_RE.finditer(raw_js):
        start, end = match.span()
        if start < pos:
            continue
        out.append(raw_js[pos:start])
        token = match.group(0)
        if token.startswith('"'):
            out.append(token)
            pos = end
        elif token.startswith('new'):
            pos = _skip_balanced_parens(raw_js, end - 1)
            out.append('{}' if 'Map' in token else ('[]' if 'Set' in token else 'null'))
        else:
            out.append('null')
            pos = end
    out.append(raw_js[pos:])
    return ''.join(out)


def extract_initial_state(html: str) -> dict:
    """Extract and parse `window.__INITIAL_STATE__` JSON object from SSR HTML."""
    if not html:
        return {}
    start = html.find(_STATE_MARKER)
    if start < 0:
        return {}
    payload = html[start + len(_STATE_MARKER):]
    end = payload.find('</script>')
    if end >= 0:
        payload = payload[:end]
    payload = payload.strip().rstrip(';').strip()
    if not payload or not payload.startswith('{'):
        return {}
    cleaned = _sanitize_js_to_json(payload)
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def extract_note_dict(state: dict, note_id: str = '') -> Optional[dict]:
    """Locate the note payload inside parsed __INITIAL_STATE__."""
    note_section = (state or {}).get('note') or {}
    detail_map = note_section.get('noteDetailMap') or {}
    if not isinstance(detail_map, dict) or not detail_map:
        return None
    if note_id and isinstance(detail_map.get(note_id), dict):
        entry = detail_map[note_id].get('note')
        if isinstance(entry, dict) and entry:
            return entry
    for entry in detail_map.values():
        if isinstance(entry, dict):
            note = entry.get('note')
            if isinstance(note, dict) and (note.get('noteId') or note.get('title') or note.get('imageList') or note.get('video')):
                return note
    return None


def _normalize_url(url: str) -> str:
    text = str(url or '').strip()
    if text.startswith('//'):
        return 'https:' + text
    if text.startswith('http://'):
        return 'https://' + text[7:]
    return text


def _timestamp_to_seconds(ts) -> Optional[int]:
    try:
        value = int(ts)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    return value // 1000 if value > 10_000_000_000 else value


def build_caption_text(note: dict, note_id: str = '') -> str:
    """Format note title, author, publish time, URL, tags, and body text for .txt export."""
    nid = str(note.get('noteId') or note.get('id') or note_id or '').strip()
    title = str(note.get('title') or '').strip()
    desc = str(note.get('desc') or '').strip()
    user = note.get('user') or {}
    nickname = str(user.get('nickname') or user.get('nickName') or '').strip()
    user_id = str(user.get('userId') or user.get('user_id') or '').strip()
    pub_sec = _timestamp_to_seconds(note.get('time') or note.get('lastUpdateTime'))
    pub_str = datetime.fromtimestamp(pub_sec).strftime('%Y-%m-%d %H:%M:%S') if pub_sec else ''

    tags = []
    for tag in (note.get('tagList') or []):
        name = str((tag or {}).get('name') or '').strip()
        if name and name not in tags:
            tags.append(name)

    lines = []
    if title:
        lines.append(f'标题：{title}')
    if nickname:
        author_line = f'{nickname}（{user_id}）' if user_id else nickname
        lines.append(f'作者：{author_line}')
    if pub_str:
        lines.append(f'发布时间：{pub_str}')
    if nid:
        lines.append(f'笔记链接：https://www.xiaohongshu.com/explore/{nid}')
    if tags:
        lines.append('话题标签：' + ' '.join(f'#{t}' for t in tags))
    if desc:
        if lines:
            lines.append('')
        lines.append('正文：')
        lines.append(desc)
    return '\n'.join(lines).strip()


_STREAM_CODEC_PRIORITY = (
    ('h264', 'H.264'),
    ('ef4', 'H.264'),
    ('avc', 'H.264'),
    ('h265', 'H.265'),
    ('ef5', 'H.265'),
    ('hevc', 'H.265'),
    ('av1', 'AV1'),
    ('ef6', 'AV1'),
)


def _iter_stream_entries(stream_root: dict):
    """Yield (codec_label, stream_dict) preferring H.264/EF4, then H.265/EF5, AV1/EF6, and any other keys."""
    if not isinstance(stream_root, dict):
        return
    lower_map = {str(k).lower(): (str(k), v) for k, v in stream_root.items() if isinstance(v, list)}
    visited = set()
    for pref_key, label in _STREAM_CODEC_PRIORITY:
        if pref_key in lower_map:
            orig_key, entries = lower_map[pref_key]
            visited.add(orig_key)
            for item in entries:
                if isinstance(item, dict):
                    yield label, item
    for orig_key, entries in stream_root.items():
        if str(orig_key) in visited or not isinstance(entries, list):
            continue
        for item in entries:
            if isinstance(item, dict):
                yield str(orig_key), item


def _extract_video_variants(note: dict) -> List[VideoVariant]:
    """Extract watermark-free video stream candidates, preferring H.264 highest resolution."""
    video = note.get('video') or {}
    if not isinstance(video, dict):
        return []

    variants: List[VideoVariant] = []
    seen_urls = set()

    def _add_stream(stream_dict: dict, codec_name: str):
        master = _normalize_url(stream_dict.get('masterUrl') or '')
        backups = [
            _normalize_url(u) for u in (stream_dict.get('backupUrls') or []) if u
        ]
        if not master and backups:
            master, backups = backups[0], backups[1:]
        if not master or master in seen_urls:
            return
        seen_urls.add(master)
        width = stream_dict.get('width')
        height = stream_dict.get('height')
        bitrate = stream_dict.get('videoBitrate') or stream_dict.get('avgBitrate')
        size = stream_dict.get('size')
        short_edge = min(int(width), int(height)) if width and height else 0
        res_label = f'{short_edge}P' if short_edge else (stream_dict.get('qualityType') or '视频')
        variants.append(VideoVariant(
            label=f'{res_label} ({codec_name})',
            url=master,
            width=int(width) if width else None,
            height=int(height) if height else None,
            bitrate=int(bitrate) if bitrate else None,
            size=int(size) if size else None,
            backup_urls=[u for u in backups if u and u != master],
            codec=codec_name.lower(),
        ))

    stream_root = ((video.get('media') or {}).get('stream')) or {}
    for codec_label, item in _iter_stream_entries(stream_root):
        _add_stream(item, codec_label)

    origin_key = ((video.get('consumer') or {}).get('originVideoKey') or '').strip().lstrip('/')
    if origin_key:
        origin_url = _ORIGIN_VIDEO_HOST + origin_key
        if origin_url not in seen_urls:
            seen_urls.add(origin_url)
            variants.append(VideoVariant(label='原画无水印', url=origin_url, codec='origin'))

    return variants


def _extract_image_items(note: dict) -> List[ImageItem]:
    """Extract watermark-free images and optional Live Photo video streams."""
    items: List[ImageItem] = []
    for raw in (note.get('imageList') or []):
        if not isinstance(raw, dict):
            continue
        candidates = []
        url_default = _normalize_url(raw.get('urlDefault') or '')
        if url_default:
            candidates.append(url_default)
        for info in (raw.get('infoList') or []):
            if not isinstance(info, dict):
                continue
            scene = (info.get('imageScene') or '').upper()
            u = _normalize_url(info.get('url') or '')
            if not u:
                continue
            if 'DFT' in scene:
                candidates.insert(0, u)
            else:
                candidates.append(u)
        url_pre = _normalize_url(raw.get('urlPre') or '')
        if url_pre:
            candidates.append(url_pre)

        deduped = []
        for u in candidates:
            if u and u not in deduped:
                deduped.append(u)
        if not deduped:
            continue

        live_url = None
        live_backups = []
        if raw.get('livePhoto') and isinstance(raw.get('stream'), dict):
            live_stream = raw['stream']
            for _codec_label, entry in _iter_stream_entries(live_stream):
                m_url = _normalize_url(entry.get('masterUrl') or '')
                b_urls = [_normalize_url(u) for u in (entry.get('backupUrls') or []) if u]
                if m_url:
                    if not live_url:
                        live_url = m_url
                    elif m_url not in live_backups:
                        live_backups.append(m_url)
                for bu in b_urls:
                    if bu and bu != live_url and bu not in live_backups:
                        live_backups.append(bu)

        items.append(ImageItem(
            url=deduped[0],
            backup_urls=deduped[1:],
            live_video_url=live_url,
            live_video_backup_urls=live_backups,
            width=raw.get('width'),
            height=raw.get('height'),
            ext='.jpg',
        ))
    return items


def parse_note_to_video_info(note: dict, *, fallback_note_id: str = '', subdir: str = '') -> VideoInfo:
    """Convert a Xiaohongshu note JSON object into a platform-agnostic VideoInfo."""
    note_id = str(note.get('noteId') or note.get('id') or fallback_note_id or '').strip()
    raw_title = str(note.get('title') or '').strip()
    desc = str(note.get('desc') or '').strip()
    title = raw_title or (desc.splitlines()[0][:50] if desc else '') or f'小红书笔记_{note_id}'
    safe_title = sanitize_filename(title)

    user = note.get('user') or {}
    author = str(user.get('nickname') or user.get('nickName') or '').strip()
    pub_sec = _timestamp_to_seconds(note.get('time') or note.get('lastUpdateTime'))
    caption_text = build_caption_text(note, note_id=note_id)
    variants = _extract_video_variants(note)
    images = _extract_image_items(note)
    is_video = bool(variants) and (str(note.get('type') or '').lower() == 'video' or not images)

    cover_url = images[0].url if images else None
    duration = ((note.get('video') or {}).get('media') or {}).get('video', {}).get('duration')
    extra = {
        'author': author,
        'caption_text': caption_text,
        'note_type': 'video' if is_video else 'normal',
        'filename': f'{safe_title}.mp4' if is_video else safe_title,
        'image_folder': safe_title,
    }
    if subdir:
        extra['subdir'] = sanitize_filename(subdir)

    return VideoInfo(
        video_id=note_id,
        title=title,
        video_url=variants[0].url if is_video else '',
        cover_url=cover_url,
        duration=int(duration) if duration else None,
        video_variants=variants if is_video else [],
        images=[] if is_video else images,
        extra=extra,
        publish_time=pub_sec,
    )


def parse_profile_card_to_video_info(card: dict, author_name: str = '') -> Optional[VideoInfo]:
    """Convert a creator profile note card into a lazy-resolved VideoInfo."""
    if not isinstance(card, dict):
        return None
    note_id = str(card.get('note_id') or card.get('noteId') or card.get('id') or '').strip()
    if not note_id:
        return None
    xsec_token = str(card.get('xsec_token') or card.get('xsecToken') or '').strip()
    xsec_source = str(card.get('xsec_source') or card.get('xsecSource') or 'pc_user').strip()
    title = str(card.get('display_title') or card.get('displayTitle') or card.get('title') or '').strip()
    if not title:
        title = f'小红书笔记_{note_id}'
    safe_title = sanitize_filename(title)
    note_type = str(card.get('type') or 'normal').lower()
    is_video = note_type == 'video'

    extra = {
        'lazy_resolve': True,
        'xhs_note_ref': encode_ref(note_id, xsec_token, xsec_source),
        'note_type': 'video' if is_video else 'normal',
        'media_type': 'video' if is_video else 'image',
        'filename': f'{safe_title}.mp4' if is_video else safe_title,
        'image_folder': safe_title,
        'preserve_filename': not is_video,
    }
    if author_name:
        extra['subdir'] = sanitize_filename(author_name)

    return VideoInfo(
        video_id=note_id,
        title=title,
        video_url='',
        extra=extra,
    )


def extract_profile_ssr_data(state: dict) -> Tuple[str, List[dict], Optional[bool]]:
    """Extract (author_nickname, note_cards, has_more) from profile __INITIAL_STATE__."""
    user_section = (state or {}).get('user') or {}
    page_data = user_section.get('userPageData') or {}
    basic_info = page_data.get('basicInfo') or {}
    nickname = str(basic_info.get('nickname') or basic_info.get('nickName') or '').strip()

    notes_raw = user_section.get('notes') or []
    cards: List[dict] = []
    if isinstance(notes_raw, list):
        first_tab = notes_raw[0] if notes_raw and isinstance(notes_raw[0], list) else notes_raw
        for entry in first_tab:
            if not isinstance(entry, dict):
                continue
            card = entry.get('noteCard') or entry
            if isinstance(card, dict):
                merged = dict(card)
                if not merged.get('note_id') and not merged.get('noteId'):
                    merged['note_id'] = entry.get('id') or card.get('noteId') or ''
                if not merged.get('xsec_token') and entry.get('xsecToken'):
                    merged['xsec_token'] = entry.get('xsecToken')
                if merged.get('note_id') or merged.get('noteId') or merged.get('id'):
                    cards.append(merged)

    has_more = None
    tab_meta = user_section.get('noteQueries') or user_section.get('tabMeta') or {}
    if isinstance(tab_meta, dict) and 'hasMore' in tab_meta:
        has_more = bool(tab_meta.get('hasMore'))
    return nickname, cards, has_more
