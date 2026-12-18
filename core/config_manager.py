"""Centralized config.json persistence and default settings management."""

import json
from typing import Optional

from core.paths import runtime_path

CONFIG_PATH = runtime_path('config.json')

DEFAULT_CONFIG = {
    'download_dir': '',
    'proxy_enabled': False,
    'proxy_url': '',
    'max_concurrent': 2,
    'open_folder_after': False,
}


def load_config(path: Optional[str] = None) -> dict:
    """Load user config from disk, merging only known keys over DEFAULT_CONFIG."""
    config = dict(DEFAULT_CONFIG)
    target = path or CONFIG_PATH
    try:
        with open(target, encoding='utf-8') as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            config.update({k: v for k, v in loaded.items() if k in DEFAULT_CONFIG})
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return config


def save_config(config: dict, path: Optional[str] = None) -> dict:
    """Persist known configuration keys to disk and return the normalized dict."""
    normalized = dict(DEFAULT_CONFIG)
    if isinstance(config, dict):
        normalized.update({k: v for k, v in config.items() if k in DEFAULT_CONFIG})
    target = path or CONFIG_PATH
    with open(target, 'w', encoding='utf-8') as handle:
        json.dump(normalized, handle, ensure_ascii=False, indent=2)
    return normalized
