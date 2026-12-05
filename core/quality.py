"""Video quality normalization and preference matching helpers."""

QUALITY_PREFERENCES = (
    ('highest', '\u6700\u9ad8\u53ef\u7528'),
    ('1080', '1080p'),
    ('720', '720p'),
    ('540', '540p'),
    ('480', '480p'),
    ('lowest', '\u6700\u4f4e\u53ef\u7528'),
    ('default', '\u9ed8\u8ba4\u6e90'),
)


def safe_int(value):
    try:
        if value is None or value == '':
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def build_video_quality_options(info):
    variants = getattr(info, 'video_variants', None) or (info.extra or {}).get('video_variants') or []
    options = []
    seen_urls = set()

    for variant in variants:
        if isinstance(variant, dict):
            label = variant.get('label') or '\u9ed8\u8ba4'
            url = variant.get('url')
            height = safe_int(variant.get('height'))
            bitrate = safe_int(variant.get('bitrate'))
            quality = variant.get('quality')
        else:
            label = getattr(variant, 'label', None) or '\u9ed8\u8ba4'
            url = getattr(variant, 'url', None)
            height = safe_int(getattr(variant, 'height', None))
            bitrate = safe_int(getattr(variant, 'bitrate', None))
            quality = getattr(variant, 'quality', None)

        if not url or url in seen_urls:
            continue
        options.append({
            'label': label,
            'url': url,
            'height': height,
            'bitrate': bitrate,
            'quality': quality,
        })
        seen_urls.add(url)

    if info.video_url and info.video_url not in seen_urls:
        options.append({
            'label': '\u9ed8\u8ba4',
            'url': info.video_url,
            'height': None,
            'bitrate': None,
            'quality': 'default',
        })

    options.sort(
        key=lambda item: (
            item.get('height') or 0,
            item.get('bitrate') or 0,
        ),
        reverse=True,
    )
    return options or [{
        'label': '\u9ed8\u8ba4',
        'url': info.video_url,
        'height': None,
        'bitrate': None,
        'quality': 'default',
    }]


def select_quality_option(quality_options, preference='highest'):
    quality_options = quality_options or []
    if not quality_options:
        return {'label': '\u9ed8\u8ba4', 'url': ''}

    known_resolution_options = [
        option for option in quality_options if option.get('height')
    ]

    if preference == 'highest':
        return quality_options[0]

    if preference == 'lowest':
        return known_resolution_options[-1] if known_resolution_options else quality_options[-1]

    if preference == 'default':
        return next(
            (
                option for option in quality_options
                if option.get('quality') == 'default'
                or option.get('label') in ('default', '\u9ed8\u8ba4', '\u9ed8\u8ba4\u6e90')
            ),
            quality_options[0],
        )

    target_height = safe_int(preference)
    if not target_height:
        return quality_options[0]

    exact_options = [
        option for option in known_resolution_options
        if option.get('height') == target_height
    ]
    if exact_options:
        return exact_options[0]

    lower_or_equal_options = [
        option for option in known_resolution_options
        if option.get('height') <= target_height
    ]
    if lower_or_equal_options:
        return lower_or_equal_options[0]

    return known_resolution_options[-1] if known_resolution_options else quality_options[0]
