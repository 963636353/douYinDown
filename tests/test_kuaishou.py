"""Unit and GUI smoke tests for Kuaishou platform support."""

import os
import threading
import unittest
from unittest.mock import MagicMock, patch

from core.error_diagnosis import ACTION_SWITCH_KUAISHOU, diagnose_unrecognized_url
from core.parse_service import run_batch_parse
from platforms.kuaishou.api import KuaishouApiError
from platforms.kuaishou.photo_parser import (
    parse_apollo_video_info,
    parse_photo_to_video_info,
)
from platforms.kuaishou.platform import KuaishouPlatform
from platforms.kuaishou.url_parser import (
    extract_collection_id,
    extract_profile_id,
    extract_video_id,
    is_short_url,
    resolve_short_url,
    sanitize_filename,
)


class KuaishouUrlParserTests(unittest.TestCase):
    def test_extracts_video_ids_from_supported_formats(self):
        cases = {
            'https://www.kuaishou.com/short-video/3xabc123def': '3xabc123def',
            'https://www.kuaishou.com/fw/photo/3xphoto999?fid=1': '3xphoto999',
            'https://m.gifshow.com/fw/photo/3xgif001': '3xgif001',
            'https://www.kuaishou.com/photo/3xuser1/3xphoto777': '3xphoto777',
            'https://www.kuaishou.com/profile/3xuser1?photoId=3xqparam88': '3xqparam88',
        }
        for url, expected in cases.items():
            self.assertEqual(extract_video_id(url), expected, url)

    def test_extracts_profile_and_collection_ids(self):
        self.assertEqual(
            extract_profile_id('https://www.kuaishou.com/profile/3xcreator99'),
            '3xcreator99',
        )
        self.assertEqual(
            extract_profile_id('https://www.kuaishou.com/fw/user/3xcreator88'),
            '3xcreator88',
        )
        self.assertIsNone(
            extract_profile_id('https://www.kuaishou.com/profile/3xcreator99?photoId=3xvid1')
        )
        self.assertEqual(
            extract_collection_id('https://www.kuaishou.com/collection/col_12345'),
            'col_12345',
        )
        self.assertEqual(
            extract_collection_id('https://www.kuaishou.com/profile/3xu?collectionId=col_678'),
            'col_678',
        )
        self.assertIsNone(
            extract_profile_id('https://www.kuaishou.com/profile/3xu?collectionId=col_678')
        )

    def test_short_url_detection_and_resolution(self):
        self.assertTrue(is_short_url('https://v.kuaishou.com/AbCdEf'))
        self.assertTrue(is_short_url('https://www.kuaishou.com/f/X-123456'))
        self.assertFalse(is_short_url('https://www.kuaishou.com/short-video/3xabc'))

        fake_resp = MagicMock()
        fake_resp.url = 'https://www.kuaishou.com/short-video/3xresolved99'
        with patch('platforms.kuaishou.url_parser.requests.get', return_value=fake_resp):
            self.assertEqual(
                resolve_short_url('https://v.kuaishou.com/AbCdEf', raise_on_error=True),
                'https://www.kuaishou.com/short-video/3xresolved99',
            )

    def test_sanitize_filename(self):
        self.assertEqual(sanitize_filename('测试/快手:视频*1?'), '测试_快手_视频_1')
        self.assertEqual(sanitize_filename('   '), 'kuaishou_work')


class KuaishouPhotoParserTests(unittest.TestCase):
    def test_parses_manifest_variants_preferring_avc_and_collection_meta(self):
        photo = {
            'id': '3xvid100',
            'caption': '快手高清视频测试',
            'timestamp': 1734500000000,
            'duration': 25000,
            'manifest': {
                'adaptationSet': [
                    {
                        'representation': [
                            {
                                'url': 'https://cdn.example/hevc1080.mp4',
                                'width': 1080,
                                'height': 1920,
                                'maxBitrate': 4000,
                                'codecs': 'hev1.1.6.L120',
                                'qualityLabel': '1080p',
                            },
                            {
                                'url': 'https://cdn.example/avc720.mp4',
                                'backupUrl': ['https://cdn2.example/avc720.mp4'],
                                'width': 720,
                                'height': 1280,
                                'maxBitrate': 2000,
                                'codecs': 'avc1.64001f',
                                'qualityLabel': '720p',
                            },
                            {
                                'url': 'https://cdn.example/avc1080.mp4',
                                'backupUrl': ['https://cdn2.example/avc1080.mp4'],
                                'width': 1080,
                                'height': 1920,
                                'maxBitrate': 3500,
                                'codecs': 'avc1.640028',
                                'qualityLabel': '1080p',
                            },
                        ]
                    }
                ]
            },
        }
        detail = {'collection': {'id': 'col_01', 'name': '合集测试'}}
        info = parse_photo_to_video_info(photo, author={'name': '作者A'}, detail=detail)
        self.assertIsNotNone(info)
        self.assertEqual(info.video_url, 'https://cdn.example/avc1080.mp4')
        self.assertEqual(info.video_variants[0].backup_urls, ['https://cdn2.example/avc1080.mp4'])
        self.assertEqual(info.publish_time, 1734500000)
        self.assertEqual(info.duration, 25)
        self.assertEqual(info.extra['collection_id'], 'col_01')
        self.assertEqual(info.extra['collection_title'], '合集测试')

    def test_parses_atlas_original_images_preserving_ext(self):
        photo = {
            'id': '3ximg200',
            'caption': '图文原图集',
            'ext_params': {
                'atlas': {
                    'cdn': ['tx2.a.kwimgs.com', 'ali2.a.kwimgs.com'],
                    'list': ['/ufile/a/1.webp', '/ufile/a/2.jpg'],
                }
            },
        }
        info = parse_photo_to_video_info(photo)
        self.assertIsNotNone(info)
        self.assertEqual(len(info.images), 2)
        self.assertEqual(info.images[0].url, 'https://tx2.a.kwimgs.com/ufile/a/1.webp')
        self.assertEqual(info.images[0].backup_urls, ['https://ali2.a.kwimgs.com/ufile/a/1.webp'])
        self.assertEqual(info.images[0].ext, '.webp')
        self.assertEqual(info.images[1].ext, '.jpg')
        self.assertIsNone(info.images[0].live_video_url)

    def test_parses_ssr_apollo_state_fallback(self):
        html = (
            '<script>window.__APOLLO_STATE__={"defaultClient":{'
            '"VisionVideoDetailPhoto:3xssr1":{"id":"3xssr1","caption":"SSR标题",'
            '"photoUrl":"https://cdn.example/ssr.mp4","timestamp":1734000000000}'
            '}};(function(){})();</script>'
        )
        info = parse_apollo_video_info(html, '3xssr1')
        self.assertIsNotNone(info)
        self.assertEqual(info.title, 'SSR标题')
        self.assertEqual(info.video_url, 'https://cdn.example/ssr.mp4')


class KuaishouPlatformFlowTests(unittest.TestCase):
    def test_is_browser_logged_in_ignores_guest_cookies(self):
        platform = KuaishouPlatform()
        guest = [{'name': 'did', 'value': 'web_123'}, {'name': 'didv', 'value': '170000'}]
        self.assertFalse(platform.is_browser_logged_in(None, guest, {'did': 'web_123'}))

        authed = guest + [
            {'name': 'kuaishou.server.web_st', 'value': 'token_abc'},
            {'name': 'userId', 'value': '123456'},
        ]
        self.assertTrue(platform.is_browser_logged_in(None, authed, {'did': 'web_123'}))

    def test_get_video_info_falls_back_to_ssr(self):
        platform = KuaishouPlatform()
        ssr_html = (
            '<script>window.__APOLLO_STATE__={"defaultClient":{'
            '"VisionVideoDetailPhoto:3x99":{"id":"3x99","caption":"回退视频",'
            '"photoUrl":"https://cdn.example/fb.mp4"}}};</script>'
        )
        with patch('platforms.kuaishou.platform.fetch_video_detail', side_effect=KuaishouApiError('limit')), \
             patch('platforms.kuaishou.platform.fetch_page_html', return_value=ssr_html):
            info = platform.get_video_info('3x99', {'kuaishou.server.web_st': 'ok'})
        self.assertEqual(info.video_id, '3x99')
        self.assertEqual(info.video_url, 'https://cdn.example/fb.mp4')

    def test_profile_pagination_respects_date_filter_pinned_and_cancel(self):
        platform = KuaishouPlatform()
        base = 1730000000
        page1 = {
            'pcursor': 'p2',
            'feeds': [
                {'photo': {'id': 'p_top', 'caption': '旧置顶', 'photoUrl': 'https://c/top.mp4', 'timestamp': (base + 1000) * 1000, 'isTop': True}},
                {'photo': {'id': 'p_new', 'caption': '范围内', 'photoUrl': 'https://c/1.mp4', 'timestamp': (base + 2500) * 1000}},
            ],
        }
        page2 = {
            'pcursor': 'p3',
            'feeds': [
                {'photo': {'id': 'p_old', 'caption': '早于起点', 'photoUrl': 'https://c/2.mp4', 'timestamp': (base + 1500) * 1000}},
            ],
        }
        with patch('platforms.kuaishou.platform.fetch_profile_photos', side_effect=[page1, page2]) as mock_fetch:
            items = platform.get_profile_videos('u1', {}, start_time=base + 2000, end_time=base + 3000)
        self.assertEqual([i.video_id for i in items], ['p_new'])
        self.assertEqual(mock_fetch.call_count, 2)

        cancel_ev = threading.Event()
        def _progress(found, page, has_more):
            if page == 1:
                cancel_ev.set()

        with patch('platforms.kuaishou.platform.fetch_profile_photos', side_effect=[page1, page2]) as mock_fetch2:
            partial = platform.get_profile_videos('u1', {}, _progress, cancel_event=cancel_ev)
        self.assertEqual([i.video_id for i in partial], ['p_top', 'p_new'])
        self.assertEqual(mock_fetch2.call_count, 1)

    def test_expand_video_collection_and_cross_platform_diagnosis(self):
        platform = KuaishouPlatform()
        detail = {
            'photo': {'id': '3xv1', 'caption': '第1集', 'photoUrl': 'https://c/v1.mp4'},
            'collection': {'id': 'col88', 'name': '精品合集'},
        }
        col_page = {
            'pcursor': 'no_more',
            'collection': {'id': 'col88', 'name': '精品合集', 'totalCount': 2},
            'feeds': [
                {'photo': {'id': '3xv1', 'caption': '第1集', 'photoUrl': 'https://c/v1.mp4'}},
                {'photo': {'id': '3xv2', 'caption': '第2集', 'photoUrl': 'https://c/v2.mp4'}},
            ],
        }
        collected = []
        with patch('platforms.kuaishou.platform.fetch_video_detail', return_value=detail), \
             patch('platforms.kuaishou.platform.fetch_collection_photos', return_value=col_page):
            res = run_batch_parse(
                platform,
                ['https://www.kuaishou.com/short-video/3xv1'],
                cookies_loader=lambda _n: {'kuaishou.server.web_st': 'ok'},
                on_status=lambda _m: None,
                on_item=lambda _i, _p: None,
                on_collection=lambda c, _p: collected.append(c),
                expand_video_collection=True,
            )
        self.assertEqual(res.collection_count, 1)
        self.assertEqual(len(collected[0].videos), 2)

        diag = diagnose_unrecognized_url('https://v.kuaishou.com/abc', '', platform_display='抖音')
        self.assertEqual(diag.action_type, ACTION_SWITCH_KUAISHOU)
        self.assertEqual(diag.action_label, '转到快手下载')


class KuaishouGuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt5.QtWidgets import QApplication
        cls._app = QApplication.instance() or QApplication([])

    def test_kuaishou_tab_minimal_layout_and_mainwindow_wiring(self):
        from gui.app import MainWindow
        from gui.platform_icons import KUAISHOU_ICON
        from platforms.bilibili.platform import BilibiliPlatform
        from platforms.douyin.platform import DouyinPlatform
        from platforms.xiaohongshu.platform import XiaohongshuPlatform

        pm = KUAISHOU_ICON.icon().pixmap(24, 24)
        self.assertFalse(pm.isNull())

        with patch.object(MainWindow, '_start_update_check', lambda self: None):
            win = MainWindow([
                DouyinPlatform(),
                BilibiliPlatform(),
                XiaohongshuPlatform(),
                KuaishouPlatform(),
            ])
        try:
            ks_tab = win.kuaishou_download_tab
            self.assertIsNotNone(ks_tab)
            self.assertLessEqual(ks_tab.minimumSizeHint().width(), 720)
            self.assertFalse(hasattr(ks_tab, 'save_caption_check'))
            self.assertFalse(hasattr(ks_tab, 'convert_webp_check'))
            self.assertFalse(ks_tab._save_caption_enabled())
            self.assertFalse(ks_tab._convert_webp_enabled())
            self.assertTrue(ks_tab.video_radio.isHidden())
            self.assertTrue(ks_tab.audio_radio.isHidden())
            self.assertIsNotNone(ks_tab.date_filter_check)
            self.assertIsNotNone(ks_tab.expand_collection_check)

            win._switch_platform_with_urls('kuaishou', ['https://v.kuaishou.com/test1'])
            self.assertEqual(ks_tab.url_text.toPlainText().strip(), 'https://v.kuaishou.com/test1')
        finally:
            win.close()
            win.deleteLater()


if __name__ == '__main__':
    unittest.main()
