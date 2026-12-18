"""Platform-agnostic batch URL parsing service."""

import inspect
import logging
import time

from core.error_diagnosis import (
    ParseBatchResult,
    ParseFailureItem,
    diagnose_auth_missing,
    diagnose_empty_result,
    diagnose_parse_error,
    diagnose_unrecognized_url,
    summarize_failures,
)

logger = logging.getLogger(__name__)


def _is_cancelled(cancel_event) -> bool:
    return bool(cancel_event is not None and cancel_event.is_set())


def _call_with_optional_cancel(fn, *args, cancel_event=None, **kwargs):
    if cancel_event is not None:
        try:
            params = inspect.signature(fn).parameters
            if 'cancel_event' in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
                kwargs['cancel_event'] = cancel_event
        except (TypeError, ValueError):
            pass
    return fn(*args, **kwargs)


def resolve_url_strict(platform, url: str) -> str:
    try:
        return platform.resolve_short_url(url, raise_on_error=True) or url
    except TypeError:
        return platform.resolve_short_url(url) or url


def _parse_collection(
    platform,
    collection_id: str,
    cookies: dict,
    idx: int,
    total: int,
    source_url: str,
    resolved_url: str,
    seen_collection_ids: set,
    failures: list,
    on_status,
    on_collection,
    cancel_event=None,
) -> bool:
    if collection_id in seen_collection_ids:
        on_status(f'[*] ({idx + 1}/{total}) 该合集已在本次解析队列中，跳过重复解析')
        return False
    seen_collection_ids.add(collection_id)
    on_status(f'[*] ({idx + 1}/{total}) 正在解析合集作品...')

    def _collection_progress(found, page, has_more, link_index=idx):
        suffix = '，继续翻页' if has_more else ''
        on_status(
            f'[*] ({link_index + 1}/{total}) 合集第 {page} 页，已找到 {found} 个视频{suffix}'
        )

    collection = _call_with_optional_cancel(
        platform.get_collection_videos,
        collection_id,
        cookies,
        _collection_progress,
        cancel_event=cancel_event,
    )
    if not collection.videos:
        if _is_cancelled(cancel_event):
            return False
        logger.warning(
            '合集解析返回空结果: platform=%s, collection_id=%s, url=%s, resolved=%s',
            platform.name,
            collection_id,
            source_url,
            resolved_url,
        )
        diag = diagnose_empty_result('collection', raw_detail=f'collection_id={collection_id}')
        failures.append(ParseFailureItem(idx, source_url, diag, resolved_url))
        on_status(f'[!] ({idx + 1}/{total}) {diag.title}')
        return False
    on_collection(collection, platform)
    on_status(
        f'[OK] ({idx + 1}/{total}) 合集「{collection.title}」共解析 {len(collection.videos)} 集，等待选集'
    )
    return True


def _format_video_ok_status(index: int, total: int, info, belong_cid) -> str:
    kind = ''
    if getattr(info, 'images', None):
        live_n = sum(1 for item in info.images if getattr(item, 'live_video_url', None))
        kind = f'[实况图 {len(info.images)}张/{live_n}动图] ' if live_n else f'[图文 {len(info.images)}张] '
    hint = ''
    if belong_cid:
        cname = (info.extra or {}).get('collection_title') or '合集'
        hint = f'（属于合集「{cname}」，勾选“解析视频所属合集”可下全集）'
    return f'[OK] ({index + 1}/{total}) {kind}{info.title[:30]}{hint}'


def _parse_profile(
    platform,
    profile_id: str,
    cookies: dict,
    index: int,
    total: int,
    source_url: str,
    resolved_url: str,
    failures: list,
    on_status,
    on_item,
    *,
    start_time=None,
    end_time=None,
    date_range_label: str = '',
    cancel_event=None,
) -> int:
    date_filter_enabled = bool(date_range_label)
    if date_filter_enabled:
        on_status(
            f'[*] ({index + 1}/{total}) 正在解析主页作品，'
            f'仅保留 {date_range_label} 的作品...'
        )
    else:
        on_status(f'[*] ({index + 1}/{total}) 正在解析主页作品...')

    def _profile_progress(found, page, has_more, link_index=index):
        suffix = '，继续翻页' if has_more else ''
        item_label = '符合日期范围的作品' if date_filter_enabled else '视频'
        on_status(
            f'[*] ({link_index + 1}/{total}) 主页第 {page} 页，'
            f'已找到 {found} 个{item_label}{suffix}'
        )

    if date_filter_enabled:
        infos = _call_with_optional_cancel(
            platform.get_profile_videos,
            profile_id,
            cookies,
            _profile_progress,
            cancel_event=cancel_event,
            start_time=start_time,
            end_time=end_time,
        )
    else:
        infos = _call_with_optional_cancel(
            platform.get_profile_videos,
            profile_id,
            cookies,
            _profile_progress,
            cancel_event=cancel_event,
        )

    if not infos:
        if _is_cancelled(cancel_event):
            return 0
        logger.warning(
            '主页解析返回空结果: platform=%s, profile_id=%s, date_range=%s, url=%s, resolved=%s',
            platform.name,
            profile_id,
            date_range_label or '-',
            source_url,
            resolved_url,
        )
        kind = 'profile_date_filtered' if date_filter_enabled else 'profile'
        diag = diagnose_empty_result(
            kind,
            date_range_label=date_range_label,
            raw_detail=f'profile_id={profile_id}',
        )
        failures.append(ParseFailureItem(index, source_url, diag, resolved_url))
        on_status(f'[!] ({index + 1}/{total}) {diag.title}')
        return 0

    for info in infos:
        on_item(info, platform)
    if date_filter_enabled:
        on_status(
            f'[OK] ({index + 1}/{total}) 主页解析完成，'
            f'新增 {len(infos)} 个符合日期范围的视频'
        )
    else:
        on_status(f'[OK] ({index + 1}/{total}) 主页解析完成，新增 {len(infos)} 个视频')
    return len(infos)


def _check_session_auth(platform, urls: list, cookies_loader, on_status):
    """Validate required session cookies before batch parsing; return (cookies, blocked_result)."""
    cookies = cookies_loader(platform.name)
    cookie_keys = sorted(cookies.keys()) if isinstance(cookies, dict) else []
    if not cookies or not any(cookies.get(name) for name in platform.session_cookie_names):
        logger.warning(
            '解析被登录检查拦截: platform=%s, urls=%d, loaded_cookie_keys=%s, required=%s',
            platform.name,
            len(urls),
            cookie_keys,
            list(platform.session_cookie_names),
        )
        diag = diagnose_auth_missing(platform.display_name)
        on_status(f'[!] {diag.title}：{diag.reason}')
        blocked = ParseBatchResult(
            total_urls=len(urls),
            failures=[ParseFailureItem(index=0, url=urls[0], diagnosis=diag)],
            auth_blocked=True,
        )
        return None, blocked
    return cookies, None


def _emit_batch_summary(result: ParseBatchResult, on_status) -> None:
    """Emit the final status line summarizing a completed/cancelled parse batch."""
    if result.cancelled:
        if result.success_items > 0 or result.collection_count > 0:
            parts = []
            if result.success_items:
                parts.append(f'{result.success_items} 个作品')
            if result.collection_count:
                parts.append(f'{result.collection_count} 个合集')
            on_status(f'[OK] 已停止解析，已保留 {"、".join(parts)}')
        else:
            on_status('[*] 已停止解析')
        return
    if not result.failures:
        if result.collection_count:
            on_status(f'[OK] 解析完成（新增 {result.success_items} 个作品，{result.collection_count} 个合集待选集）')
        else:
            on_status(f'[OK] 全部解析成功，新增 {result.success_items} 个作品')
        return
    headline, _detail, _act, _lbl = summarize_failures([item.diagnosis for item in result.failures])
    if result.success_items > 0 or result.collection_count > 0:
        on_status(
            f'[!] 部分解析失败: 新增 {result.success_items} 个作品, {result.collection_count} 个合集, '
            f'{len(result.failures)} 条失败（{headline}）'
        )
    else:
        on_status(f'[!] 解析失败 ({len(result.failures)}/{result.total_urls}): {headline}')


def _parse_single_url(
    platform, url: str, index: int, total: int, cookies: dict,
    seen_collection_ids: set, failures: list, on_status, on_item, on_collection,
    *, start_time=None, end_time=None, date_range_label: str = '',
    expand_video_collection: bool = False, cancel_event=None,
) -> tuple:
    """Resolve and parse one URL, returning (added_items, added_collections)."""
    resolved = url
    t0 = time.monotonic()
    try:
        resolved = resolve_url_strict(platform, url)
        if resolved != url:
            logger.info(
                '短链展开 (%d/%d): platform=%s, raw=%s -> resolved=%s (%.2fs)',
                index + 1, total, platform.name, url, resolved, time.monotonic() - t0,
            )
        if _is_cancelled(cancel_event):
            return 0, 0
        collection_id = platform.extract_collection_id(resolved)
        if collection_id:
            ok = _parse_collection(
                platform, collection_id, cookies, index, total, url, resolved,
                seen_collection_ids, failures, on_status, on_collection, cancel_event=cancel_event,
            )
            return 0, (1 if ok else 0)
        video_id = platform.extract_video_id(resolved)
        if video_id:
            info = platform.get_video_info(video_id, cookies)
            if _is_cancelled(cancel_event):
                return 0, 0
            belong_cid = (info.extra or {}).get('collection_id')
            auto_expand = bool((info.extra or {}).get('auto_expand_collection'))
            if (expand_video_collection or auto_expand) and belong_cid:
                ok = _parse_collection(
                    platform, belong_cid, cookies, index, total, url, resolved,
                    seen_collection_ids, failures, on_status, on_collection, cancel_event=cancel_event,
                )
                return 0, (1 if ok else 0)
            on_item(info, platform)
            on_status(_format_video_ok_status(index, total, info, belong_cid))
            return 1, 0
        profile_id = platform.extract_profile_id(resolved)
        if profile_id:
            count = _parse_profile(
                platform, profile_id, cookies, index, total, url, resolved,
                failures, on_status, on_item, start_time=start_time, end_time=end_time,
                date_range_label=date_range_label, cancel_event=cancel_event,
            )
            return count, 0
        logger.warning('无法识别链接 (%d/%d): platform=%s, raw=%s, resolved=%s', index + 1, total, platform.name, url, resolved)
        diag = diagnose_unrecognized_url(url, resolved, platform.display_name)
        failures.append(ParseFailureItem(index, url, diag, resolved))
        on_status(f'[!] ({index + 1}/{total}) {diag.title}: {url[:50]}')
    except Exception as exc:
        status_code = getattr(exc, 'status_code', None)
        if status_code is None and getattr(exc, 'response', None) is not None:
            status_code = getattr(exc.response, 'status_code', None)
        logger.error(
            '解析异常 (%d/%d): platform=%s, raw=%s, resolved=%s, exc_type=%s, status_code=%s, elapsed=%.2fs, detail=%s',
            index + 1, total, platform.name, url, resolved, type(exc).__name__, status_code, time.monotonic() - t0, exc,
            exc_info=True,
        )
        diag = diagnose_parse_error(exc, url, resolved, platform.display_name)
        failures.append(ParseFailureItem(index, url, diag, resolved))
        on_status(f'[!] ({index + 1}/{total}) {diag.title}（{exc}）')
    return 0, 0


def run_batch_parse(
    platform,
    urls: list,
    *,
    cookies_loader,
    on_status,
    on_item,
    on_collection,
    start_time=None,
    end_time=None,
    date_range_label: str = '',
    expand_video_collection: bool = False,
    cancel_event=None,
) -> ParseBatchResult:
    cookies, blocked = _check_session_auth(platform, urls, cookies_loader, on_status)
    if blocked is not None:
        return blocked

    logger.info(
        '开始批量解析: platform=%s, total=%d, date_range=%s, expand_collection=%s, cookie_keys=%d',
        platform.name,
        len(urls),
        date_range_label or '-',
        expand_video_collection,
        len(cookies),
    )

    total = len(urls)
    success = 0
    collection_count = 0
    failures = []
    seen_collection_ids = set()

    for index, url in enumerate(urls):
        if _is_cancelled(cancel_event):
            break
        added_items, added_collections = _parse_single_url(
            platform, url, index, total, cookies, seen_collection_ids, failures,
            on_status, on_item, on_collection,
            start_time=start_time, end_time=end_time, date_range_label=date_range_label,
            expand_video_collection=expand_video_collection, cancel_event=cancel_event,
        )
        success += added_items
        collection_count += added_collections

    result = ParseBatchResult(
        total_urls=total,
        success_items=success,
        collection_count=collection_count,
        failures=failures,
        cancelled=_is_cancelled(cancel_event),
    )
    _emit_batch_summary(result, on_status)
    return result
