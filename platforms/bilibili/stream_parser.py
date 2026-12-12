"""Parse Bilibili DASH & fallback durl playurl payloads into VideoVariant objects."""

from typing import Dict, List, Optional, Tuple

from core.base_platform import VideoVariant

# qn -> (display_label, quality_key, nominal_height)
_QN_META: Dict[int, Tuple[str, str, int]] = {
    127: ('8K', '4320', 4320),
    126: ('杜比视界', '2160', 2160),
    125: ('HDR', '2160', 2160),
    120: ('4K (2160p)', '2160', 2160),
    116: ('1080P60', '1080p60', 1080),
    112: ('1080P高码率', '1080p+', 1080),
    80: ('1080P', '1080', 1080),
    64: ('720P', '720', 720),
    32: ('480P', '480', 480),
    16: ('360P', '360', 360),
}

# Prefer AVC (7) for universal playback compatibility, then HEVC (12), then AV1 (13).
_CODEC_PRIORITY = {7: 3, 12: 2, 13: 1}
_CODEC_NAMES = {7: 'avc', 12: 'hevc', 13: 'av1'}


def _extract_urls(stream: dict) -> Tuple[str, List[str]]:
    primary = stream.get('baseUrl') or stream.get('base_url') or stream.get('url') or ''
    backups = stream.get('backupUrl') or stream.get('backup_url') or []
    dedup = []
    seen = {primary} if primary else set()
    for candidate in backups:
        if candidate and candidate not in seen:
            seen.add(candidate)
            dedup.append(candidate)
    return primary, dedup


def pick_best_audio_stream(dash: dict) -> Tuple[Optional[str], List[str]]:
    """Select the highest-bitrate standard DASH AAC audio stream and its backups."""
    audio_list = list(dash.get('audio') or [])
    if not audio_list:
        dolby = (dash.get('dolby') or {}).get('audio') or []
        audio_list = list(dolby)
    if not audio_list:
        flac_audio = (dash.get('flac') or {}).get('audio')
        if flac_audio:
            audio_list = [flac_audio]
    if not audio_list:
        return None, []

    ranked = sorted(
        audio_list,
        key=lambda item: (int(item.get('id') or 0), int(item.get('bandwidth') or 0)),
        reverse=True,
    )
    primary, backups = _extract_urls(ranked[0])
    return (primary or None), backups


def parse_playurl_streams(playurl_data: dict) -> Tuple[List[VideoVariant], Optional[str], List[str]]:
    """Convert playurl JSON into (video_variants, best_audio_url, audio_backup_urls)."""
    dash = playurl_data.get('dash') or {}
    video_streams = dash.get('video') or []
    if video_streams:
        audio_url, audio_backups = pick_best_audio_stream(dash)
        best_by_qn: Dict[int, dict] = {}
        for stream in video_streams:
            qn = int(stream.get('id') or 0)
            url, _ = _extract_urls(stream)
            if not qn or not url:
                continue
            rank = (
                _CODEC_PRIORITY.get(int(stream.get('codecid') or 0), 0),
                int(stream.get('bandwidth') or 0),
            )
            prev = best_by_qn.get(qn)
            if prev is None or rank > prev['_rank']:
                best_by_qn[qn] = {**stream, '_rank': rank}

        variants: List[VideoVariant] = []
        for qn in sorted(best_by_qn.keys(), reverse=True):
            stream = best_by_qn[qn]
            url, backups = _extract_urls(stream)
            label, quality_key, nominal_h = _QN_META.get(qn, (f'{qn}P', str(qn), int(stream.get('height') or 0)))
            codecid = int(stream.get('codecid') or 0)
            variants.append(VideoVariant(
                label=label,
                url=url,
                width=int(stream.get('width') or 0) or None,
                height=int(stream.get('height') or 0) or nominal_h or None,
                bitrate=int(stream.get('bandwidth') or 0) or None,
                quality=quality_key,
                audio_url=audio_url,
                backup_urls=backups,
                audio_backup_urls=list(audio_backups),
                codec=_CODEC_NAMES.get(codecid),
                qn=qn,
            ))
        return variants, audio_url, audio_backups

    durl = playurl_data.get('durl') or []
    if durl:
        first = durl[0]
        url, backups = _extract_urls(first)
        if url:
            qn = int(playurl_data.get('quality') or 0)
            label, quality_key, nominal_h = _QN_META.get(qn, ('默认', 'default', 0))
            return [VideoVariant(
                label=label,
                url=url,
                height=nominal_h or None,
                quality=quality_key,
                size=int(first.get('size') or 0) or None,
                backup_urls=backups,
                qn=qn or None,
            )], None, []

    return [], None, []
