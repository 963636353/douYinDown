"""Platform-agnostic batch URL parsing service."""

import inspect

from core.error_diagnosis import (
    ParseBatchResult,
    ParseFailureItem,
    diagnose_auth_missing,
    diagnose_empty_result,
    diagnose_parse_error,
    diagnose_unrecognized_url,
    summarize_failures,
)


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
    cookies = cookies_loader(platform.name)
    if not cookies or not any(cookies.get(name) for name in platform.session_cookie_names):
        diag = diagnose_auth_missing(platform.display_name)
        on_status(f'[!] {diag.title}：{diag.reason}')
        return ParseBatchResult(
            total_urls=len(urls),
            failures=[ParseFailureItem(index=0, url=urls[0], diagnosis=diag)],
            auth_blocked=True,
        )

    total = len(urls)
    success = 0
    collection_count = 0
    failures = []
    seen_collection_ids = set()

    for index, url in enumerate(urls):
        if _is_cancelled(cancel_event):
            break
        resolved = url
        try:
            resolved = resolve_url_strict(platform, url)
            if _is_cancelled(cancel_event):
                break

            collection_id = platform.extract_collection_id(resolved)
            if collection_id:
                if _parse_collection(
                    platform, collection_id, cookies, index, total, url, resolved,
                    seen_collection_ids, failures, on_status, on_collection,
                    cancel_event=cancel_event,
                ):
                    collection_count += 1
                continue

            video_id = platform.extract_video_id(resolved)
            if video_id:
                info = platform.get_video_info(video_id, cookies)
                if _is_cancelled(cancel_event):
                    break
                belong_cid = (info.extra or {}).get('collection_id')
                auto_expand = bool((info.extra or {}).get('auto_expand_collection'))
                if (expand_video_collection or auto_expand) and belong_cid:
                    if _parse_collection(
                        platform, belong_cid, cookies, index, total, url, resolved,
                        seen_collection_ids, failures, on_status, on_collection,
                        cancel_event=cancel_event,
                    ):
                        collection_count += 1
                    continue
                on_item(info, platform)
                on_status(_format_video_ok_status(index, total, info, belong_cid))
                success += 1
                continue

            profile_id = platform.extract_profile_id(resolved)
            if profile_id:
                success += _parse_profile(
                    platform, profile_id, cookies, index, total, url, resolved,
                    failures, on_status, on_item,
                    start_time=start_time,
                    end_time=end_time,
                    date_range_label=date_range_label,
                    cancel_event=cancel_event,
                )
                continue

            diag = diagnose_unrecognized_url(url, resolved, platform.display_name)
            failures.append(ParseFailureItem(index, url, diag, resolved))
            on_status(f'[!] ({index + 1}/{total}) {diag.title}: {url[:50]}')
        except Exception as exc:
            diag = diagnose_parse_error(exc, url, resolved, platform.display_name)
            failures.append(ParseFailureItem(index, url, diag, resolved))
            on_status(f'[!] ({index + 1}/{total}) {diag.title}（{exc}）')

    cancelled = _is_cancelled(cancel_event)
    result = ParseBatchResult(
        total_urls=total,
        success_items=success,
        collection_count=collection_count,
        failures=failures,
        cancelled=cancelled,
    )
    if cancelled:
        if success > 0 or collection_count > 0:
            parts = []
            if success:
                parts.append(f'{success} 个作品')
            if collection_count:
                parts.append(f'{collection_count} 个合集')
            on_status(f'[OK] 已停止解析，已保留 {"、".join(parts)}')
        else:
            on_status('[*] 已停止解析')
    elif not failures:
        if collection_count:
            on_status(f'[OK] 解析完成（新增 {success} 个作品，{collection_count} 个合集待选集）')
        else:
            on_status(f'[OK] 全部解析成功，新增 {success} 个作品')
    else:
        headline, _detail, _act, _lbl = summarize_failures([item.diagnosis for item in failures])
        if success > 0 or collection_count > 0:
            on_status(
                f'[!] 部分解析失败: 新增 {success} 个作品, {collection_count} 个合集, '
                f'{len(failures)} 条失败（{headline}）'
            )
        else:
            on_status(f'[!] 解析失败 ({len(failures)}/{total}): {headline}')
    return result
