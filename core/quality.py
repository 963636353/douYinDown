"""Video quality normalization and preference matching helpers."""

QUALITY_PREFERENCES = (
    ('highest', '最高可用'),
    ('1080', '1080p'),
    ('720', '720p'),
    ('540', '540p'),
    ('480', '480p'),
    ('lowest', '最低可用'),
    ('default', '默认源'),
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
            label = variant.get('label') or '默认'
            url = variant.get('url')
            height = safe_int(variant.get('height'))
            bitrate = safe_int(variant.get('bitrate'))
            quality = variant.get('quality')
            audio_url = variant.get('audio_url')
            backup_urls = list(variant.get('backup_urls') or [])
            audio_backup_urls = list(variant.get('audio_backup_urls') or [])
            codec = variant.get('codec')
            qn = safe_int(variant.get('qn'))
        else:
            label = getattr(variant, 'label', None) or '默认'
            url = getattr(variant, 'url', None)
            height = safe_int(getattr(variant, 'height', None))
            bitrate = safe_int(getattr(variant, 'bitrate', None))
            quality = getattr(variant, 'quality', None)
            audio_url = getattr(variant, 'audio_url', None)
            backup_urls = list(getattr(variant, 'backup_urls', None) or [])
            audio_backup_urls = list(getattr(variant, 'audio_backup_urls', None) or [])
            codec = getattr(variant, 'codec', None)
            qn = safe_int(getattr(variant, 'qn', None))

        if not url or url in seen_urls:
            continue
        option = {
            'label': label,
            'url': url,
            'height': height,
            'bitrate': bitrate,
            'quality': quality,
        }
        if audio_url:
            option['audio_url'] = audio_url
        if backup_urls:
            option['backup_urls'] = backup_urls
        if audio_backup_urls:
            option['audio_backup_urls'] = audio_backup_urls
        if codec:
            option['codec'] = codec
        if qn is not None:
            option['qn'] = qn
        options.append(option)
        seen_urls.add(url)

    if info.video_url and info.video_url not in seen_urls:
        options.append({
            'label': '默认',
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
        'label': '默认',
        'url': info.video_url,
        'height': None,
        'bitrate': None,
        'quality': 'default',
    }]


def select_quality_option(quality_options, preference='highest'):
    quality_options = quality_options or []
    if not quality_options:
        return {'label': '默认', 'url': ''}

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
                or option.get('label') in ('default', '默认', '默认源')
            ),
            quality_options[0],
        )

    exact_key_options = [
        option for option in quality_options
        if option.get('quality') and str(option.get('quality')).lower() == str(preference).lower()
    ]
    if exact_key_options:
        return exact_key_options[0]

    pref_text = str(preference or '').lower()
    target_height = safe_int(preference)
    if not target_height and pref_text.startswith('1080'):
        target_height = 1080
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
