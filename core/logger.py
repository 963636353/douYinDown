"""Application-wide logging, rotation, startup snapshot, and crash hooks."""

import logging
import os
import platform as sys_platform
import sys
import threading
from logging.handlers import RotatingFileHandler
from typing import Iterable, Optional

from core.cookie_manager import load_cookies
from core.ffmpeg_util import find_ffmpeg
from core.paths import app_dir, ensure_runtime_dirs, runtime_path
from core.update_checker import APP_VERSION

LOG_MAX_BYTES = 2 * 1024 * 1024
LOG_BACKUP_COUNT = 3
LOG_FORMAT = '[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

_HANDLER_TAG = '_qingning_app_file_handler'
_HOOKS_INSTALLED = False
_ORIG_SYS_EXCEPTHOOK = None
_ORIG_THREAD_EXCEPTHOOK = None
_NOISY_LOGGERS = ('urllib3', 'requests', 'PIL', 'asyncio')


def get_log_path() -> str:
    return runtime_path('logs', 'app.log')


def setup_logging(
    log_path: Optional[str] = None,
    max_bytes: int = LOG_MAX_BYTES,
    backup_count: int = LOG_BACKUP_COUNT,
) -> logging.Logger:
    """Configure root logging with a thread-safe RotatingFileHandler (idempotent)."""
    target_path = os.path.abspath(log_path or get_log_path())
    log_dir = os.path.dirname(target_path)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
    else:
        ensure_runtime_dirs()

    root = logging.getLogger()
    root.setLevel(logging.INFO)

    for existing in list(root.handlers):
        if getattr(existing, _HANDLER_TAG, False):
            existing_path = os.path.abspath(getattr(existing, 'baseFilename', ''))
            if existing_path == target_path:
                return root
            root.removeHandler(existing)
            try:
                existing.close()
            except Exception:
                pass

    handler = RotatingFileHandler(
        target_path,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8',
        delay=True,
    )
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT))
    setattr(handler, _HANDLER_TAG, True)
    root.addHandler(handler)

    for noisy in _NOISY_LOGGERS:
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return root


def log_status_message(message: str) -> None:
    """Write a GUI status bar message into the unified rotating application log."""
    cleaned = str(message).replace('\r', '').rstrip()
    if not cleaned:
        return
    status_logger = logging.getLogger('app.status')
    if cleaned.startswith('[ERROR]'):
        status_logger.error(cleaned)
    elif cleaned.startswith('[!]'):
        status_logger.warning(cleaned)
    else:
        status_logger.info(cleaned)


def install_exception_hooks() -> None:
    """Capture uncaught main-thread and worker-thread exceptions into the log."""
    global _HOOKS_INSTALLED, _ORIG_SYS_EXCEPTHOOK, _ORIG_THREAD_EXCEPTHOOK
    if _HOOKS_INSTALLED:
        return

    _ORIG_SYS_EXCEPTHOOK = sys.excepthook

    def _handle_sys_exception(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            if _ORIG_SYS_EXCEPTHOOK is not None:
                _ORIG_SYS_EXCEPTHOOK(exc_type, exc_value, exc_tb)
            return
        logging.getLogger('app.crash').critical(
            '未捕获的主线程异常: %s: %s',
            getattr(exc_type, '__name__', str(exc_type)),
            exc_value,
            exc_info=(exc_type, exc_value, exc_tb),
        )
        if _ORIG_SYS_EXCEPTHOOK is not None:
            _ORIG_SYS_EXCEPTHOOK(exc_type, exc_value, exc_tb)

    sys.excepthook = _handle_sys_exception

    if hasattr(threading, 'excepthook'):
        _ORIG_THREAD_EXCEPTHOOK = threading.excepthook

        def _handle_thread_exception(args):
            if issubclass(args.exc_type, SystemExit):
                return
            thread_name = getattr(args.thread, 'name', 'unknown')
            logging.getLogger('app.crash').critical(
                '未捕获的子线程异常 [thread=%s]: %s: %s',
                thread_name,
                getattr(args.exc_type, '__name__', str(args.exc_type)),
                args.exc_value,
                exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
            )
            if _ORIG_THREAD_EXCEPTHOOK is not None:
                _ORIG_THREAD_EXCEPTHOOK(args)

        threading.excepthook = _handle_thread_exception

    _HOOKS_INSTALLED = True


def _describe_platform_cookie(platform_obj) -> str:
    name = getattr(platform_obj, 'name', '')
    if not name:
        return 'unknown'
    try:
        cookies = load_cookies(name)
    except Exception as exc:
        return f'{name}=error({type(exc).__name__})'
    if cookies is None:
        return f'{name}=missing'
    if not cookies:
        return f'{name}=empty'
    session_names = list(getattr(platform_obj, 'session_cookie_names', []) or [])
    matched = [key for key in session_names if cookies.get(key)]
    session_flag = f'session={",".join(matched)}' if matched else 'session=none'
    return f'{name}=ok(keys={len(cookies)},{session_flag})'


def log_startup_summary(
    platforms: Optional[Iterable] = None,
    config: Optional[dict] = None,
) -> dict:
    """Log an environment and configuration snapshot once at startup."""
    mode = 'frozen' if getattr(sys, 'frozen', False) else 'source'
    try:
        ffmpeg_path = find_ffmpeg() or 'missing'
    except Exception as exc:
        ffmpeg_path = f'error({type(exc).__name__})'

    cfg = config or {}
    cookie_states = [_describe_platform_cookie(p) for p in (platforms or [])]

    snapshot = {
        'version': APP_VERSION,
        'mode': mode,
        'os': sys_platform.platform(),
        'python': sys_platform.python_version(),
        'app_dir': app_dir(),
        'ffmpeg': ffmpeg_path,
        'proxy_enabled': bool(cfg.get('proxy_enabled', False)),
        'proxy_url': str(cfg.get('proxy_url', '') or ''),
        'max_concurrent': cfg.get('max_concurrent', 2),
        'download_dir': str(cfg.get('download_dir', '') or '(default)'),
        'cookies': cookie_states,
    }

    startup_logger = logging.getLogger('app.startup')
    startup_logger.info(
        '=== 应用启动 | version=%s | mode=%s | os=%s | python=%s | app_dir=%s ===',
        snapshot['version'],
        snapshot['mode'],
        snapshot['os'],
        snapshot['python'],
        snapshot['app_dir'],
    )
    startup_logger.info(
        '启动环境 | ffmpeg=%s | proxy=%s(%s) | max_concurrent=%s | download_dir=%s | cookies=[%s]',
        snapshot['ffmpeg'],
        'on' if snapshot['proxy_enabled'] else 'off',
        snapshot['proxy_url'] or '-',
        snapshot['max_concurrent'],
        snapshot['download_dir'],
        '; '.join(cookie_states) if cookie_states else 'none',
    )
    return snapshot


def log_device_identity(computer_uuid: str, source: str = 'startup') -> None:
    """Record the resolved machine UUID for cross-referencing server records."""
    if not computer_uuid:
        return
    logging.getLogger('app.startup').info(
        '设备身份标识 [%s] | computer_uuid=%s',
        source,
        computer_uuid,
    )
