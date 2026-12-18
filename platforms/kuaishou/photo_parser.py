"""Parsers converting Kuaishou GraphQL / SSR payloads into VideoInfo models."""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from core.base_platform import ImageItem, VideoInfo, VideoVariant


def _format_quality_label(
    width: Optional[int],
    height: Optional[int],
    quality: Optional[str],
) -> str:
    if width and height:
        short_edge = min(width, height)
        if short_edge >= 2000:
            return '4K'
        if short_edge >= 1000:
            return '1080P'
        if short_edge >= 700:
            return '720P'
        if short_edge >= 500:
            return '540P'
        return f'{short_edge}P'
    return quality or '默认画质'

_APOLLO_STATE_RE = re.compile(
    r'window\.__APOLLO_STATE__\s*=\s*(\{.*?\})\s*;\s*(?:\(function|</script>)',
    re.DOTALL,
)


def _as_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip().startswith('{'):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def _to_int(value: Any) -> Optional[int]:
    try:
        if value is None or value == '':
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _normalize_timestamp(value: Any) -> Optional[int]:
    ts = _to_int(value)
    if not ts or ts <= 0:
        return None
    if ts > 10_000_000_000:
        ts //= 1000
    return ts


def _normalize_duration(value: Any) -> Optional[int]:
    dur = _to_int(value)
    if not dur or dur <= 0:
        return None
    if dur > 10_000:
        return max(1, dur // 1000)
    return dur


def _guess_image_ext(url: str) -> str:
    path = urlparse(url or '').path or ''
    _, ext = os.path.splitext(path)
    ext_lower = ext.lower()
    if ext_lower in ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'):
        return '.jpg' if ext_lower == '.jpeg' else ext_lower
    return '.jpg'


def _build_cdn_url(cdn: str, path: str) -> str:
    raw_path = (path or '').strip()
    if raw_path.startswith(('http://', 'https://')):
        return raw_path
    host = (cdn or '').strip().rstrip('/')
    if not host:
        return ''
    if not host.startswith(('http://', 'https://')):
        host = f'https://{host}'
    if not raw_path.startswith('/'):
        raw_path = '/' + raw_path
    return f'{host}{raw_path}'


def _is_h265_codec(codec: str) -> bool:
    lower = (codec or '').lower()
    return any(tag in lower for tag in ('hev', 'hvc', '265'))


def _extract_variants_from_manifest(manifest: Dict[str, Any]) -> List[VideoVariant]:
    adaptation_sets = manifest.get('adaptationSet')
    if isinstance(adaptation_sets, dict):
        adaptation_sets = [adaptation_sets]
    if not isinstance(adaptation_sets, list):
        return []

    variants: List[VideoVariant] = []
    seen_urls = set()
    for aset in adaptation_sets:
        if not isinstance(aset, dict):
            continue
        reps = aset.get('representation') or []
        if not isinstance(reps, list):
            continue
        for rep in reps:
            if not isinstance(rep, dict):
                continue
            url = (rep.get('url') or '').strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            backups = [
                u.strip() for u in (rep.get('backupUrl') or [])
                if isinstance(u, str) and u.strip() and u.strip() != url
            ]
            width = _to_int(rep.get('width'))
            height = _to_int(rep.get('height'))
            bitrate = _to_int(rep.get('maxBitrate') or rep.get('avgBitrate'))
            size = _to_int(rep.get('fileSize'))
            codec = str(rep.get('codecs') or '').strip() or None
            quality = str(rep.get('qualityLabel') or rep.get('qualityType') or '').strip() or None
            label = _format_quality_label(width, height, quality)
            variants.append(
                VideoVariant(
                    label=label,
                    url=url,
                    width=width,
                    height=height,
                    bitrate=bitrate,
                    quality=quality,
                    size=size,
                    backup_urls=backups,
                    codec=codec,
                )
            )

    # Prefer higher resolution/bitrate and H.264 over H.265 for broad player compatibility.
    variants.sort(
        key=lambda v: (
            0 if _is_h265_codec(v.codec or '') else 1,
            min(v.width or 0, v.height or 0),
            max(v.width or 0, v.height or 0),
            v.bitrate or 0,
        ),
        reverse=True,
    )
    return variants


def _extract_video_variants(photo: Dict[str, Any]) -> List[VideoVariant]:
    manifest = _as_dict(photo.get('manifest'))
    variants = _extract_variants_from_manifest(manifest)
    if variants:
        return variants

    candidates: List[Tuple[str, str]] = []
    for key, label in (('photoUrl', '默认画质'), ('photoH265Url', 'H265')):
        val = (photo.get(key) or '').strip()
        if val:
            candidates.append((val, label))
    for entry in (photo.get('mainMvUrls') or []):
        if isinstance(entry, dict) and (entry.get('url') or '').strip():
            candidates.append((entry['url'].strip(), '默认画质'))

    deduped: List[VideoVariant] = []
    seen = set()
    for url, label in candidates:
        if url in seen:
            continue
        seen.add(url)
        deduped.append(VideoVariant(label=label, url=url))
    return deduped


def _extract_images_from_atlas(photo: Dict[str, Any]) -> List[ImageItem]:
    ext_params = _as_dict(photo.get('ext_params'))
    atlas = _as_dict(ext_params.get('atlas') or photo.get('atlas'))
    raw_list = atlas.get('list')
    if not isinstance(raw_list, list) or not raw_list:
        return []

    cdns = [
        c.strip() for c in (atlas.get('cdn') or atlas.get('cdnList') or [])
        if isinstance(c, str) and c.strip()
    ]
    if not cdns:
        cdns = ['tx2.a.kwimgs.com']

    items: List[ImageItem] = []
    for entry in raw_list:
        width = None
        height = None
        if isinstance(entry, str):
            raw_path = entry.strip()
        elif isinstance(entry, dict):
            raw_path = str(entry.get('url') or entry.get('path') or '').strip()
            width = _to_int(entry.get('width'))
            height = _to_int(entry.get('height'))
        else:
            continue
        if not raw_path:
            continue

        urls = []
        for cdn in cdns:
            built = _build_cdn_url(cdn, raw_path)
            if built and built not in urls:
                urls.append(built)
        if not urls:
            continue
        items.append(
            ImageItem(
                url=urls[0],
                backup_urls=urls[1:],
                width=width,
                height=height,
                ext=_guess_image_ext(urls[0]),
            )
        )
    return items


def _extract_collection_meta(
    detail: Dict[str, Any],
    photo: Dict[str, Any],
) -> Tuple[Optional[str], Optional[str]]:
    for container in (
        detail.get('collection'),
        photo.get('collection'),
        photo.get('serialInfo'),
        photo.get('collectionInfo'),
    ):
        data = _as_dict(container)
        cid = str(data.get('id') or data.get('collectionId') or data.get('serialId') or '').strip()
        if cid:
            title = str(data.get('name') or data.get('title') or '').strip() or f'快手合集_{cid}'
            return cid, title
    return None, None


def parse_photo_to_video_info(
    photo: Dict[str, Any],
    *,
    author: Optional[Dict[str, Any]] = None,
    detail: Optional[Dict[str, Any]] = None,
    fallback_id: str = '',
) -> Optional[VideoInfo]:
    """Convert a Kuaishou photo dict (from GraphQL or SSR) into VideoInfo."""
    if not isinstance(photo, dict):
        return None
    video_id = str(photo.get('id') or photo.get('photoId') or fallback_id or '').strip()
    if not video_id:
        return None

    images = _extract_images_from_atlas(photo)
    variants = [] if images else _extract_video_variants(photo)
    video_url = variants[0].url if variants else ''
    if not images and not video_url:
        return None

    caption = str(photo.get('caption') or photo.get('title') or '').strip()
    title = caption or f'快手作品_{video_id}'
    author_dict = author if isinstance(author, dict) else _as_dict(photo.get('author'))
    author_name = str(author_dict.get('name') or author_dict.get('userName') or '').strip()
    collection_id, collection_title = _extract_collection_meta(detail or {}, photo)

    extra: Dict[str, Any] = {'platform': 'kuaishou'}
    if author_name:
        extra['author'] = author_name
    if photo.get('isTop') or photo.get('top'):
        extra['is_top'] = True
    if collection_id:
        extra['collection_id'] = collection_id
        extra['collection_title'] = collection_title

    return VideoInfo(
        video_id=video_id,
        title=title,
        video_url=video_url,
        cover_url=(photo.get('coverUrl') or '').strip() or None,
        duration=_normalize_duration(photo.get('duration')),
        video_variants=variants,
        images=images,
        extra=extra,
        publish_time=_normalize_timestamp(photo.get('timestamp')),
    )


def extract_apollo_state(html: str) -> Dict[str, Any]:
    """Extract window.__APOLLO_STATE__ JSON object from a Kuaishou SSR page."""
    if not html:
        return {}
    match = _APOLLO_STATE_RE.search(html)
    if not match:
        return {}
    raw = match.group(1).strip()
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def parse_apollo_video_info(html: str, photo_id: str) -> Optional[VideoInfo]:
    """Parse a single Kuaishou photo from SSR __APOLLO_STATE__ as fallback."""
    state = extract_apollo_state(html)
    if not state:
        return None

    candidates = []
    default_client = state.get('defaultClient')
    if isinstance(default_client, dict):
        candidates.append(default_client)
    candidates.append(state)

    for bucket in candidates:
        for prefix in ('VisionVideoDetailPhoto:', 'PhotoEntity:'):
            node = bucket.get(f'{prefix}{photo_id}')
            if isinstance(node, dict):
                return parse_photo_to_video_info(node, fallback_id=photo_id)
        for key, value in bucket.items():
            if not isinstance(value, dict):
                continue
            if str(value.get('id') or value.get('photoId') or '') == photo_id:
                info = parse_photo_to_video_info(value, fallback_id=photo_id)
                if info is not None:
                    return info
    return None
