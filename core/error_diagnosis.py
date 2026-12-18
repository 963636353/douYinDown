"""Unified, platform-agnostic error diagnosis for parse and download failures."""

from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Tuple
from urllib.parse import urlparse

import requests

# Action types consumed by the UI layer.
ACTION_NONE = 'none'
ACTION_GO_LOGIN = 'go_login'
ACTION_GO_SETTINGS = 'go_settings'
ACTION_RETRY_PARSE = 'retry_parse'
ACTION_RETRY_DOWNLOAD = 'retry_download'
ACTION_SWITCH_BILIBILI = 'switch_bilibili'
ACTION_SWITCH_DOUYIN = 'switch_douyin'
ACTION_SWITCH_XIAOHONGSHU = 'switch_xiaohongshu'
ACTION_SWITCH_KUAISHOU = 'switch_kuaishou'

_SWITCH_PLATFORM_ACTIONS = {
    'B站': ACTION_SWITCH_BILIBILI,
    '抖音': ACTION_SWITCH_DOUYIN,
    '小红书': ACTION_SWITCH_XIAOHONGSHU,
    '快手': ACTION_SWITCH_KUAISHOU,
}

SWITCH_ACTION_TO_PLATFORM = {
    ACTION_SWITCH_BILIBILI: 'bilibili',
    ACTION_SWITCH_DOUYIN: 'douyin',
    ACTION_SWITCH_XIAOHONGSHU: 'xiaohongshu',
    ACTION_SWITCH_KUAISHOU: 'kuaishou',
}

_SHORT_LINK_DOMAINS = (
    'v.douyin.com',
    'b23.tv',
    'bili2233.cn',
    'xhslink.com',
    'v.kuaishou.com',
)

_PLATFORM_FORMAT_HINTS = {
    '抖音': '建议使用抖音 App「分享 → 复制链接」，或粘贴包含 /video/、/note/、/collection/ 的网页地址。',
    'B站': '建议使用 B 站「分享 → 复制链接」，或粘贴包含 BV/av 号、b23.tv、合集或 UP 主空间的完整网址。',
    '小红书': '建议使用小红书 App「分享 → 复制链接」，或粘贴包含 /explore/、/discovery/item/、/user/profile/ 的完整网址。',
    '快手': '建议使用快手 App「分享 → 复制链接」，或粘贴包含 /short-video/、/profile/、/collection/ 的完整网址。',
}

_PLATFORM_UNAVAILABLE_HINTS = {
    '小红书': '请从小红书 App「分享 → 复制链接」复制包含 xsec_token 的完整链接，并确认笔记未被删除或设为私密。',
    'B站': '请先在 B 站确认该视频/番剧仍可正常播放；若需登录或大会员权限，请使用对应账号扫码登录。',
    '快手': '请先在快手 App 中确认该作品仍可正常打开；若为私密作品，请确认登录账号具有访问权限。',
}


def platform_for_switch_action(action_type: str) -> Optional[str]:
    """Return target platform key for a cross-platform switch action, or None."""
    return SWITCH_ACTION_TO_PLATFORM.get(action_type)


def is_switch_platform_action(action_type: str) -> bool:
    """Return True if action_type navigates to another supported platform tab."""
    return action_type in SWITCH_ACTION_TO_PLATFORM

_OTHER_PLATFORMS = (
    ('douyin.com', '抖音'),
    ('iesdouyin.com', '抖音'),
    ('bilibili.com', 'B站'),
    ('b23.tv', 'B站'),
    ('bili2233.cn', 'B站'),
    ('xiaohongshu.com', '小红书'),
    ('xhslink.com', '小红书'),
    ('kuaishou.com', '快手'),
    ('chenzhongtech.com', '快手'),
    ('kuaishouapp.com', '快手'),
    ('gifshow.com', '快手'),
    ('weibo.com', '微博'),
    ('weibo.cn', '微博'),
    ('youtu.be', 'YouTube'),
    ('youtube.com', 'YouTube'),
    ('tiktok.com', 'TikTok（海外版）'),
    ('ixigua.com', '西瓜视频'),
    ('weixin.qq.com', '微信'),
)


@dataclass
class ErrorDiagnosis:
    """User-friendly diagnosis with actionable recovery guidance."""

    category: str
    title: str
    reason: str
    suggestion: str
    action_type: str = ACTION_NONE
    action_label: str = ''
    raw_detail: str = ''
    severity: str = 'error'

    def one_line_summary(self) -> str:
        parts = [self.reason]
        if self.suggestion:
            parts.append(self.suggestion)
        return ' '.join(p.strip() for p in parts if p and p.strip())


@dataclass
class ParseFailureItem:
    """Single URL parse failure record."""

    index: int
    url: str
    diagnosis: ErrorDiagnosis
    resolved_url: str = ''


@dataclass
class ParseBatchResult:
    """Aggregated outcome of one parse batch."""

    total_urls: int = 0
    success_items: int = 0
    collection_count: int = 0
    failures: List[ParseFailureItem] = field(default_factory=list)
    auth_blocked: bool = False
    cancelled: bool = False
    hints: List[str] = field(default_factory=list)

    @property
    def failed_count(self) -> int:
        return len(self.failures)

    @property
    def failed_urls(self) -> List[str]:
        return [item.url for item in self.failures if item.url]


def _detect_other_platform(url: str) -> Optional[str]:
    host = (urlparse(url or '').netloc or '').lower()
    for domain, label in _OTHER_PLATFORMS:
        if domain in host:
            return label
    return None


def _is_network_exception(exc: Optional[BaseException], msg_lower: str) -> bool:
    if isinstance(exc, (
        requests.exceptions.Timeout,
        requests.exceptions.ConnectionError,
        requests.exceptions.ProxyError,
        requests.exceptions.SSLError,
        TimeoutError,
        ConnectionError,
    )):
        return True
    keywords = (
        'timed out', 'timeout', 'proxyerror', 'sslerror', 'connectionerror',
        'connection aborted', 'connection reset', 'failed to establish',
        'max retries exceeded', 'name or service not known', 'getaddrinfo',
        '短链展开失败', 'eof occurred in violation of protocol',
    )
    return any(k in msg_lower for k in keywords)


def diagnose_auth_missing(platform_display: str = '抖音') -> ErrorDiagnosis:
    return ErrorDiagnosis(
        category='auth_missing',
        title=f'请先登录{platform_display}账号',
        reason=f'当前未保存有效的{platform_display}登录凭据（Cookie），接口无法获取作品详情。',
        suggestion='请先点击右侧“去登录”完成扫码，登录成功后即可重新解析。',
        action_type=ACTION_GO_LOGIN,
        action_label='去登录',
        severity='warning',
    )


def diagnose_unrecognized_url(
    url: str,
    resolved_url: str = '',
    platform_display: str = '抖音',
) -> ErrorDiagnosis:
    target = resolved_url or url or ''
    lower = target.lower()

    other = _detect_other_platform(target)
    if other and other != platform_display:
        switch_action = _SWITCH_PLATFORM_ACTIONS.get(other)
        if switch_action:
            return ErrorDiagnosis(
                category='unsupported_platform',
                title=f'当前页面不支持{other}链接',
                reason=f'检测到这是{other}链接，当前处于「{platform_display}下载」页面。',
                suggestion=f'请点击右侧「转到{other}下载」，将自动切换页面并带入链接。',
                action_type=switch_action,
                action_label=f'转到{other}下载',
                raw_detail=target,
                severity='warning',
            )
        return ErrorDiagnosis(
            category='unsupported_platform',
            title=f'暂不支持{other}链接',
            reason=f'检测到这是{other}链接，当前版本暂不支持该平台。',
            suggestion=f'请粘贴{platform_display}的有效链接后再试。',
            raw_detail=target,
            severity='warning',
        )

    if 'live.douyin.com' in lower or 'live.bilibili.com' in lower or '/webcast/' in lower:
        return ErrorDiagnosis(
            category='unsupported_live',
            title='暂不支持直播间链接',
            reason=f'检测到这是一个{platform_display}直播间链接，目前仅支持点播视频与合集。',
            suggestion='请复制具体视频、多P、合集或番剧链接后再试。',
            raw_detail=target,
            severity='warning',
        )

    if 'douyin.com/user/self' in lower and 'modal_id=' not in lower:
        return ErrorDiagnosis(
            category='invalid_url_format',
            title='未选中具体作品',
            reason='当前链接是“我的主页/收藏列表”页面，不包含具体作品编号。',
            suggestion='请在浏览器中点开某个具体作品，或使用手机抖音“分享 → 复制链接”后再粘贴。',
            raw_detail=target,
            severity='warning',
        )

    format_suggestion = _PLATFORM_FORMAT_HINTS.get(
        platform_display,
        f'请使用{platform_display}官方「分享 → 复制链接」获取完整作品、合集或主页地址后再试。',
    )
    return ErrorDiagnosis(
        category='invalid_url_format',
        title='链接格式暂不支持或不够完整',
        reason='未能从该链接中识别出作品、合集或作者主页编号。',
        suggestion=format_suggestion,
        raw_detail=target,
        severity='warning',
    )


def diagnose_empty_result(
    kind: str,
    date_range_label: str = '',
    raw_detail: str = '',
) -> ErrorDiagnosis:
    if kind == 'profile_date_filtered':
        return ErrorDiagnosis(
            category='empty_result',
            title='所选日期范围内没有作品',
            reason=f'该作者在 {date_range_label or "所选时间段"} 内没有可下载的公开作品。',
            suggestion='可取消勾选“主页按发布日期筛选”或扩大日期范围后重试。',
            action_type=ACTION_RETRY_PARSE,
            action_label='重新解析',
            raw_detail=raw_detail,
            severity='warning',
        )
    if kind == 'collection':
        return ErrorDiagnosis(
            category='empty_result',
            title='合集内暂无可下载作品',
            reason='合集接口未返回可下载内容，可能合集为空、已下架或需要重新登录。',
            suggestion='可确认合集在原平台中能否正常播放，或重新登录后再试。',
            action_type=ACTION_GO_LOGIN,
            action_label='去登录',
            raw_detail=raw_detail,
            severity='warning',
        )
    return ErrorDiagnosis(
        category='empty_result',
        title='该主页暂无可下载作品',
        reason='作者主页未返回公开作品，可能账号为私密账号或尚未发布作品。',
        suggestion='若对方仅好友可见，请确认已用有权限的账号扫码登录。',
        action_type=ACTION_GO_LOGIN,
        action_label='去登录',
        raw_detail=raw_detail,
        severity='warning',
    )


def diagnose_parse_error(
    exc: BaseException,
    url: str = '',
    resolved_url: str = '',
    platform_display: str = '抖音',
) -> ErrorDiagnosis:
    raw = str(exc or '').strip() or exc.__class__.__name__
    lower = raw.lower()

    if _is_network_exception(exc, lower):
        url_l = (url or '').lower()
        is_short = '短链展开失败' in raw or any(domain in url_l for domain in _SHORT_LINK_DOMAINS)
        title = '短链展开失败，网络似乎不通' if is_short else '网络连接异常，接口请求失败'
        return ErrorDiagnosis(
            category='network',
            title=title,
            reason='访问平台接口超时或被本地网络/代理拦截，并非软件故障。',
            suggestion='请检查网络连接，如开启了系统代理/VPN 可前往“设置”核对代理配置后重试。',
            action_type=ACTION_GO_SETTINGS,
            action_label='检查设置',
            raw_detail=raw,
        )

    if (
        'argussecurityplugin' in lower
        or '403' in lower
        or 'forbidden' in lower
        or '拒绝了视频详情请求' in raw
        or '412' in lower
        or '461' in lower
        or '471' in lower
        or '-352' in lower
        or '风控' in raw
    ):
        return ErrorDiagnosis(
            category='rate_limited',
            title=f'{platform_display}安全校验拦截（403）',
            reason='接口触发了平台风控校验或当前登录凭据已失效。',
            suggestion='请先点击“去登录”重新扫码刷新 Cookie；若刚频繁解析，请等待片刻再试。',
            action_type=ACTION_GO_LOGIN,
            action_label='去登录',
            raw_detail=raw,
        )

    if (
        '登录可能已失效' in raw
        or '返回为空' in raw
        or '非 json' in lower
        or 'expecting value' in lower
        or isinstance(exc, ValueError) and 'json' in lower
        or 'status_code=2154' in lower
        or 'status_code=2053' in lower
    ):
        return ErrorDiagnosis(
            category='auth_expired',
            title='登录状态可能已失效',
            reason='平台接口返回了空白或受限响应，通常是因为本地 Cookie 过期或触发了验证。',
            suggestion='请前往“登录”页面重新扫码登录，刷新 Cookie 后再重新解析。',
            action_type=ACTION_GO_LOGIN,
            action_label='去登录',
            raw_detail=raw,
        )

    if (
        'video unavailable' in lower
        or 'no video download url' in lower
        or 'private' in lower
        or 'delete' in lower
        or 'status_self_see' in lower
        or '作品不可访问' in raw
    ):
        unavail_suggestion = _PLATFORM_UNAVAILABLE_HINTS.get(
            platform_display,
            f'请先在{platform_display}中确认该作品仍可正常打开；若是好友可见作品，请用对应账号登录。',
        )
        return ErrorDiagnosis(
            category='video_unavailable',
            title='该作品已删除或设为私密',
            reason='平台接口提示作品不可访问，可能已被作者删除、设为仅自己/好友可见或正在审核。',
            suggestion=unavail_suggestion,
            action_type=ACTION_RETRY_PARSE,
            action_label='重新解析',
            raw_detail=raw,
            severity='warning',
        )

    return ErrorDiagnosis(
        category='unknown',
        title='解析遇到平台接口异常',
        reason='接口返回了未预期的错误，可能是平台临时波动或登录凭据过期。',
        suggestion='建议先点击“重新解析”重试一次；若持续失败，可重新扫码登录或查看技术详情。',
        action_type=ACTION_RETRY_PARSE,
        action_label='重新解析',
        raw_detail=raw,
    )


def diagnose_download_error(exc_or_msg, title: str = '') -> ErrorDiagnosis:
    exc = exc_or_msg if isinstance(exc_or_msg, BaseException) else None
    raw = str(exc_or_msg or '').strip()
    lower = raw.lower()

    if isinstance(exc, PermissionError) or 'permission denied' in lower or 'errno 13' in lower:
        return ErrorDiagnosis(
            category='disk_or_permission',
            title='保存目录无写入权限或文件被占用',
            reason='软件无法写入目标文件，可能是目录受系统保护或文件正被播放器占用。',
            suggestion='请关闭占用该文件的程序，或在“设置”中更换一个保存目录后重试。',
            action_type=ACTION_GO_SETTINGS,
            action_label='检查设置',
            raw_detail=raw,
        )

    if isinstance(exc, OSError) and any(k in lower for k in ('no space left', 'errno 28', 'disk full')):
        return ErrorDiagnosis(
            category='disk_or_permission',
            title='磁盘空间不足',
            reason='目标保存目录所在磁盘可用空间不足，文件未能写完。',
            suggestion='请清理磁盘空间，或在“设置”中将下载目录切换到空间充足的磁盘。',
            action_type=ACTION_GO_SETTINGS,
            action_label='检查设置',
            raw_detail=raw,
        )

    if any(code in lower for code in ('http 403', 'http 410', 'http 404', '403 forbidden')):
        return ErrorDiagnosis(
            category='link_expired',
            title='文件直链已失效或拒绝访问',
            reason='视频/图片下载地址存在时效限制，放置过久后链接会失效。',
            suggestion='请重新粘贴原链接并点击“解析”获取新地址后再下载。',
            action_type=ACTION_RETRY_DOWNLOAD,
            action_label='重试下载',
            raw_detail=raw,
        )

    if _is_network_exception(exc, lower):
        return ErrorDiagnosis(
            category='network',
            title='下载过程中网络中断或超时',
            reason='连接资源服务器超时或被中断，常见于网络波动或代理异常。',
            suggestion='可直接点击“失败重试”；若反复超时，请检查网络或代理设置。',
            action_type=ACTION_RETRY_DOWNLOAD,
            action_label='失败重试',
            raw_detail=raw,
        )

    if 'ffmpeg' in lower:
        return ErrorDiagnosis(
            category='ffmpeg_error',
            title='音视频合并或转码失败（FFmpeg）',
            reason=raw or '缺少 FFmpeg 组件或合并过程中出现异常。',
            suggestion='请确认使用完整发布包（含 bin/ffmpeg.exe），或检查目标磁盘空间后重试。',
            action_type=ACTION_RETRY_DOWNLOAD,
            action_label='失败重试',
            raw_detail=raw,
        )

    return ErrorDiagnosis(
        category='unknown',
        title='文件下载失败',
        reason='下载请求未成功完成，可能是资源服务器临时波动。',
        suggestion='可点击“失败重试”；若多次失败，请重新解析链接后再试。',
        action_type=ACTION_RETRY_DOWNLOAD,
        action_label='失败重试',
        raw_detail=raw,
    )


def summarize_failures(
    diagnoses: Iterable[ErrorDiagnosis],
) -> Tuple[str, str, str, str]:
    """Summarize multiple diagnoses into (headline, detail, action_type, action_label)."""
    items = list(diagnoses)
    if not items:
        return '', '', ACTION_NONE, ''

    counts = {}
    first_by_cat = {}
    for diag in items:
        counts[diag.category] = counts.get(diag.category, 0) + 1
        first_by_cat.setdefault(diag.category, diag)

    # 优先引导最能解决全局阻塞的动作（未登录/失效/风控 > 网络 > 其余）
    priority_order = ('auth_missing', 'auth_expired', 'rate_limited', 'network')
    dominant = None
    for cat in priority_order:
        if cat in first_by_cat:
            dominant = first_by_cat[cat]
            break
    if dominant is None:
        top_cat = max(counts, key=lambda c: counts[c])
        dominant = first_by_cat[top_cat]

    if len(items) == 1:
        d = items[0]
        return d.title, d.one_line_summary(), d.action_type, d.action_label

    breakdown = '、'.join(
        f'{first_by_cat[cat].title}({cnt}条)'
        for cat, cnt in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:3]
    )
    return (
        dominant.title,
        f'主要原因：{breakdown}。{dominant.suggestion}',
        dominant.action_type,
        dominant.action_label,
    )
