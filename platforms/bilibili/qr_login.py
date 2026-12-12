"""In-app Bilibili QR-code login protocol (generate, poll, and cookie persistence)."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import requests

from core.cookie_manager import save_cookies

_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
)
_QR_GENERATE_URL = 'https://passport.bilibili.com/x/passport-login/web/qrcode/generate'
_QR_POLL_URL = 'https://passport.bilibili.com/x/passport-login/web/qrcode/poll'
_SPI_URL = 'https://api.bilibili.com/x/frontend/finger/spi'


@dataclass
class QrPollResult:
    """Normalized state of one Bilibili QR poll request."""

    state: str  # 'waiting' | 'scanned' | 'expired' | 'success' | 'error'
    message: str
    cookies: Optional[Dict[str, str]] = None


def create_login_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({
        'User-Agent': _USER_AGENT,
        'Referer': 'https://www.bilibili.com/',
        'Origin': 'https://www.bilibili.com',
    })
    return session


def generate_qrcode(session: Optional[requests.Session] = None) -> Tuple[str, str]:
    """Request a fresh Bilibili QR login session and return (qrcode_key, qr_url)."""
    sess = session or create_login_session()
    resp = sess.get(_QR_GENERATE_URL, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get('code') != 0:
        raise RuntimeError(f"生成二维码失败: {payload.get('message') or payload.get('code')}")
    data = payload.get('data') or {}
    qrcode_key = data.get('qrcode_key') or ''
    qr_url = data.get('url') or ''
    if not qrcode_key or not qr_url:
        raise RuntimeError('B站接口未返回有效二维码内容')
    return qrcode_key, qr_url


def _export_session_cookies(session: requests.Session) -> List[dict]:
    items = []
    for cookie in session.cookies:
        domain = cookie.domain or '.bilibili.com'
        if 'bilibili.com' not in domain:
            continue
        items.append({
            'domain': domain,
            'path': cookie.path or '/',
            'secure': bool(cookie.secure),
            'expires': int(cookie.expires or 0),
            'name': cookie.name,
            'value': cookie.value,
        })
    return items


def ensure_buvid_cookies(session: requests.Session) -> None:
    """Populate buvid3/buvid4 anti-risk cookies after QR login succeeds."""
    try:
        resp = session.get(_SPI_URL, timeout=10)
        if resp.status_code == 200:
            data = (resp.json() or {}).get('data') or {}
            b3 = data.get('b_3')
            b4 = data.get('b_4')
            if b3:
                session.cookies.set('buvid3', b3, domain='.bilibili.com', path='/')
            if b4:
                session.cookies.set('buvid4', b4, domain='.bilibili.com', path='/')
    except Exception:
        pass

    if not session.cookies.get('buvid3'):
        try:
            session.get('https://www.bilibili.com/', timeout=10)
        except Exception:
            pass


def poll_qrcode(
    qrcode_key: str,
    session: requests.Session,
    *,
    save: bool = True,
) -> QrPollResult:
    """Poll Bilibili QR login state and persist cookies on success."""
    resp = session.get(_QR_POLL_URL, params={'qrcode_key': qrcode_key}, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get('code') != 0:
        return QrPollResult('error', payload.get('message') or '查询扫码状态失败')

    data = payload.get('data') or {}
    code = data.get('code')
    if code == 86101:
        return QrPollResult('waiting', '请使用手机「哔哩哔哩」App 扫码')
    if code == 86090:
        return QrPollResult('scanned', '已扫码，请在手机上点击“确认登录”')
    if code == 86038:
        return QrPollResult('expired', '二维码已过期，请点击“刷新二维码”')
    if code == 0:
        ensure_buvid_cookies(session)
        cookie_items = _export_session_cookies(session)
        if save and cookie_items:
            save_cookies(cookie_items, 'bilibili')
        cookie_map = {item['name']: item['value'] for item in cookie_items}
        return QrPollResult('success', '登录成功，Cookie 已保存', cookies=cookie_map)

    return QrPollResult('error', data.get('message') or f'未知扫码状态 ({code})')
