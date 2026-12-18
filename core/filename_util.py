"""Shared filesystem-safe filename sanitization utilities."""

import re

_UNSAFE_FILENAME_RE = re.compile(r'[\\/:*?"<>|\r\n\t]+')
_WHITESPACE_RE = re.compile(r'\s+')


def sanitize_filename(
    title: str,
    *,
    max_len: int = 80,
    replace_with: str = '_',
    strip_chars: str = ' ._',
    default: str = 'untitled',
    trim_truncated: bool = True,
) -> str:
    """Strip filesystem-unsafe characters, normalize whitespace, and truncate safely."""
    raw = str(title or '').strip()
    cleaned = _UNSAFE_FILENAME_RE.sub(replace_with, raw)
    cleaned = _WHITESPACE_RE.sub(' ', cleaned)
    cleaned = cleaned.strip(strip_chars) if strip_chars else cleaned.strip()
    if max_len > 0 and len(cleaned) > max_len:
        cleaned = cleaned[:max_len]
        if trim_truncated and strip_chars:
            cleaned = cleaned.rstrip(strip_chars)
    return cleaned or default
