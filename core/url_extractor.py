"""Platform-agnostic URL extraction and episode range parsing helpers."""

import re
from typing import List


# Stop at whitespace, angle brackets, quotes, CJK characters, or CJK punctuation.
_URL_PATTERN = re.compile(
    r'https?://[^\s<>"\'\u3000-\u303f\uff00-\uffef\u4e00-\u9fff]+',
    re.IGNORECASE,
)
_TRAILING_PUNCT = '.,;:!?'
_BRACKET_PAIRS = (('(', ')'), ('[', ']'), ('{', '}'))


def _clean_url_tail(url: str) -> str:
    while url:
        if url[-1] in _TRAILING_PUNCT:
            url = url[:-1]
            continue
        stripped = False
        for opener, closer in _BRACKET_PAIRS:
            if url.endswith(closer) and url.count(closer) > url.count(opener):
                url = url[:-1]
                stripped = True
                break
        if not stripped:
            break
    return url


def extract_urls(text: str) -> List[str]:
    """Extract all HTTP(S) URLs from arbitrary share text in order, deduplicated."""
    if not text:
        return []
    urls: List[str] = []
    seen = set()
    for match in _URL_PATTERN.finditer(text):
        cleaned = _clean_url_tail(match.group(0))
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        urls.append(cleaned)
    return urls


def parse_episode_selection(expr: str, total: int) -> List[int]:
    """Parse 1-based episode ranges like '1-5, 8, 10~12' against [1, total]."""
    if total <= 0:
        return []
    cleaned = (expr or '').strip()
    if not cleaned:
        raise ValueError('请输入集数或范围，例如：1-5, 8, 10-12')

    tokens = [t for t in re.split(r'[\s,，、;；]+', cleaned) if t]
    selected = set()
    for token in tokens:
        range_match = re.fullmatch(r'(\d+)\s*[-~至到]\s*(\d+)', token)
        if range_match:
            start, end = int(range_match.group(1)), int(range_match.group(2))
            if start > end:
                start, end = end, start
            if start < 1 or end > total:
                raise ValueError(f'集数范围 {start}-{end} 超出有效范围（1-{total}）')
            selected.update(range(start, end + 1))
            continue
        if token.isdigit():
            value = int(token)
            if value < 1 or value > total:
                raise ValueError(f'集数 {value} 超出有效范围（1-{total}）')
            selected.add(value)
            continue
        raise ValueError(f'无法识别的范围片段：{token}（示例：1-5, 8, 10-12）')

    return sorted(selected)
