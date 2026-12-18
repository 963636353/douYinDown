from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, List, Optional


@dataclass
class VideoVariant:
    """A downloadable video stream candidate."""
    label: str
    url: str
    width: Optional[int] = None
    height: Optional[int] = None
    bitrate: Optional[int] = None
    quality: Optional[str] = None
    size: Optional[int] = None
    audio_url: Optional[str] = None
    backup_urls: List[str] = field(default_factory=list)
    audio_backup_urls: List[str] = field(default_factory=list)
    codec: Optional[str] = None
    qn: Optional[int] = None


@dataclass
class ImageItem:
    """A downloadable image item with optional Live Photo video stream."""
    url: str
    backup_urls: List[str] = field(default_factory=list)
    live_video_url: Optional[str] = None
    live_video_backup_urls: List[str] = field(default_factory=list)
    width: Optional[int] = None
    height: Optional[int] = None
    ext: str = '.jpg'


@dataclass
class VideoInfo:
    """Platform-agnostic video/image metadata returned by get_video_info()."""
    video_id: str
    title: str
    video_url: str
    audio_url: Optional[str] = None
    cover_url: Optional[str] = None
    duration: Optional[int] = None
    video_variants: List[VideoVariant] = field(default_factory=list)
    images: List[ImageItem] = field(default_factory=list)
    extra: dict = field(default_factory=dict)
    publish_time: Optional[int] = None


@dataclass
class CollectionInfo:
    """Platform-agnostic collection/playlist metadata returned by get_collection_videos()."""
    collection_id: str
    title: str
    videos: List[VideoInfo] = field(default_factory=list)
    total_count: Optional[int] = None


class BasePlatform(ABC):
    """Interface that every platform module must implement."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique lowercase identifier, e.g. 'douyin'."""

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Human-readable name, e.g. '抖音'."""

    @property
    @abstractmethod
    def cookie_domain(self) -> str:
        """Domain for cookie scoping, e.g. '.douyin.com'."""

    @property
    @abstractmethod
    def login_url(self) -> str:
        """URL to navigate to for login."""

    @property
    @abstractmethod
    def session_cookie_names(self) -> list:
        """Cookie names that indicate a valid session, e.g. ['sessionid', 'sid_tt']."""

    @abstractmethod
    def extract_video_id(self, url: str) -> Optional[str]:
        """Parse a video/note ID from any supported URL format. Return None if invalid."""

    @abstractmethod
    def get_video_info(self, video_id: str, cookies: dict) -> VideoInfo:
        """Fetch video metadata and direct download URL.
        The platform handles its own request signing here."""

    @abstractmethod
    def sanitize_filename(self, title: str) -> str:
        """Strip filesystem-unsafe characters from a title string."""

    @abstractmethod
    def build_download_headers(self, cookies: dict) -> dict:
        """HTTP headers needed for the video download request."""

    @abstractmethod
    def resolve_short_url(self, url: str) -> Optional[str]:
        """Follow redirects to get the final canonical URL."""

    def extract_profile_id(self, url: str) -> Optional[str]:
        """Parse a creator/profile ID from a supported homepage URL."""
        return None

    def get_profile_videos(
        self,
        profile_id: str,
        cookies: dict,
        progress_callback: Optional[Callable[[int, int, bool], None]] = None,
        *,
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
    ) -> List[VideoInfo]:
        """Fetch all downloadable videos for a creator/profile."""
        raise NotImplementedError(f'{self.display_name} does not support profile parsing')

    def extract_collection_id(self, url: str) -> Optional[str]:
        """Parse a collection/mix/playlist ID from a supported collection URL."""
        return None

    def get_collection_videos(
        self,
        collection_id: str,
        cookies: dict,
        progress_callback: Optional[Callable[[int, int, bool], None]] = None,
    ) -> CollectionInfo:
        """Fetch all downloadable videos in a collection/playlist in order."""
        raise NotImplementedError(f'{self.display_name} does not support collection parsing')

    @property
    def prefer_audio_stream_downloader(self) -> bool:
        """Whether audio-mode downloads should use download_audio_stream by default."""
        return False

    @property
    def queue_item_extra_keys(self) -> tuple:
        """Extra metadata keys propagated from VideoInfo.extra into download queue items."""
        return ('lazy_resolve', 'caption_text')

    def extract_inputs(self, raw_text: str) -> List[str]:
        """Extract deduplicated parseable URLs/tokens from user input text."""
        from core.url_extractor import extract_urls

        return extract_urls(raw_text)

    def normalize_login_page_url(self, url: str) -> str:
        """Optionally normalize a login page URL during browser QR login."""
        return url

    def inspect_login_recovery(self, url: str, page_text: str) -> Optional[str]:
        """Return 'ticket_wait', 'reopen', or None for platform-specific login callbacks."""
        return None

    @property
    def auto_shows_login_prompt(self) -> bool:
        """Whether the login page auto-displays a QR/login dialog without clicking a button."""
        return False

    def has_login_prompt(self, page) -> bool:
        """Return True if the page already displays a visible login/QR prompt."""
        return False
