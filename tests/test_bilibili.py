"""Unit and integration tests for Bilibili platform, FFmpeg, QR login, and GUI."""

import os
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication

from core.error_diagnosis import (
    ACTION_SWITCH_BILIBILI,
    ACTION_SWITCH_DOUYIN,
    diagnose_unrecognized_url,
)
from core.ffmpeg_util import convert_audio_to_mp3, find_ffmpeg, merge_audio_video
from core.parse_service import run_batch_parse
from core.quality import build_video_quality_options, select_quality_option
from gui.app import MainWindow
from gui.bilibili_download_tab import BilibiliDownloadTab
from gui.bilibili_qr_dialog import BilibiliQrLoginDialog
from gui.platform_icons import BILIBILI_ICON, DOUYIN_ICON
from platforms.bilibili import qr_login, stream_parser, url_parser, wbi
from platforms.bilibili.platform import BilibiliPlatform
from platforms.douyin.platform import DouyinPlatform


class BilibiliCoreTests(unittest.TestCase):
    def test_wbi_signing_filters_chars_and_is_deterministic(self):
        img_key = '7cd084941338484aae1ad9425b84077c'
        sub_key = '4932caff0ff746eab6f01bf08b70ac45'
        self.assertEqual(
            wbi.extract_key_from_url(f'https://i0.hdslb.com/bfs/wbi/{img_key}.png'),
            img_key,
        )
        signed = wbi.sign_wbi_params({'foo': "114!514'()", 'bar': 'abc'}, img_key, sub_key, wts=1702204169)
        self.assertEqual(signed['foo'], '114514')
        self.assertEqual(signed['wts'], '1702204169')
        self.assertEqual(len(signed['w_rid']), 32)
        again = wbi.sign_wbi_params({'bar': 'abc', 'foo': '114514'}, img_key, sub_key, wts=1702204169)
        self.assertEqual(signed['w_rid'], again['w_rid'])

    def test_url_parser_supports_video_multip_bangumi_collections_and_space(self):
        self.assertEqual(
            url_parser.extract_video_id('https://www.bilibili.com/video/BV1xx411c7mD/'),
            'BV1xx411c7mD',
        )
        self.assertEqual(
            url_parser.extract_video_id('https://www.bilibili.com/video/BV1xx411c7mD?p=3'),
            'BV1xx411c7mD#p=3',
        )
        self.assertEqual(url_parser.extract_video_id('av170001'), 'av170001')
        self.assertEqual(
            url_parser.extract_video_id('https://www.bilibili.com/bangumi/play/ep12345'),
            'ep12345',
        )
        self.assertEqual(
            url_parser.extract_collection_id('https://www.bilibili.com/bangumi/play/ss67890'),
            'bangumi:ss67890',
        )
        self.assertEqual(
            url_parser.extract_collection_id('https://space.bilibili.com/99/channel/collectiondetail?sid=88'),
            'season:99:88',
        )
        self.assertEqual(
            url_parser.extract_collection_id('https://space.bilibili.com/99/lists/77?type=series'),
            'series:99:77',
        )
        self.assertEqual(
            url_parser.extract_collection_id('https://space.bilibili.com/99/favlist?fid=555'),
            'favlist:555',
        )
        self.assertEqual(
            url_parser.extract_profile_id('https://space.bilibili.com/123456/video'),
            '123456',
        )
        self.assertIsNone(
            url_parser.extract_profile_id('https://space.bilibili.com/123456/favlist?fid=555')
        )

    def test_stream_parser_prefers_avc_over_hevc_and_picks_best_audio(self):
        payload = {
            'dash': {
                'video': [
                    {'id': 80, 'codecid': 12, 'bandwidth': 3000000, 'width': 1920, 'height': 1080, 'baseUrl': 'https://cdn/1080_hevc.m4s'},
                    {'id': 80, 'codecid': 7, 'bandwidth': 2500000, 'width': 1920, 'height': 1080, 'baseUrl': 'https://cdn/1080_avc.m4s', 'backupUrl': ['https://cdn2/1080_avc.m4s']},
                    {'id': 120, 'codecid': 12, 'bandwidth': 8000000, 'width': 3840, 'height': 2160, 'baseUrl': 'https://cdn/4k_hevc.m4s'},
                ],
                'audio': [
                    {'id': 30216, 'bandwidth': 64000, 'baseUrl': 'https://cdn/a64.m4s'},
                    {'id': 30280, 'bandwidth': 192000, 'baseUrl': 'https://cdn/a192.m4s', 'backupUrl': ['https://cdn2/a192.m4s']},
                ],
            }
        }
        variants, audio_url, audio_backups = stream_parser.parse_playurl_streams(payload)
        self.assertEqual(len(variants), 2)
        self.assertEqual(variants[0].qn, 120)
        self.assertEqual(variants[1].url, 'https://cdn/1080_avc.m4s')
        self.assertEqual(variants[1].codec, 'avc')
        self.assertEqual(audio_url, 'https://cdn/a192.m4s')
        self.assertEqual(audio_backups, ['https://cdn2/a192.m4s'])

        dummy = MagicMock(video_variants=variants, video_url=variants[0].url, extra={})
        options = build_video_quality_options(dummy)
        self.assertEqual(select_quality_option(options, '1080')['url'], 'https://cdn/1080_avc.m4s')
        self.assertEqual(select_quality_option(options, '2160')['url'], 'https://cdn/4k_hevc.m4s')

    def test_multip_auto_expand_and_lazy_resolve(self):
        platform = BilibiliPlatform()
        view_data = {
            'bvid': 'BV1xx411c7mD',
            'title': 'Python 教程',
            'pages': [
                {'cid': 101, 'part': '第一集', 'duration': 60},
                {'cid': 102, 'part': '第二集', 'duration': 90},
            ],
        }
        with patch('platforms.bilibili.api.fetch_video_view', return_value=view_data):
            info = platform.get_video_info('BV1xx411c7mD', {'SESSDATA': 'ok'})
            self.assertTrue(info.extra.get('auto_expand_collection'))
            self.assertEqual(info.extra.get('collection_id'), 'multip:BV1xx411c7mD')

            col = platform.get_collection_videos('multip:BV1xx411c7mD', {'SESSDATA': 'ok'})
            self.assertEqual(len(col.videos), 2)
            self.assertTrue(col.videos[0].extra.get('lazy_resolve'))
            self.assertEqual(col.videos[1].extra.get('cid'), 102)

    def test_qr_login_poll_states(self):
        sess = qr_login.create_login_session()
        sess.cookies.set('SESSDATA', 'demo_sess', domain='.bilibili.com', path='/')

        def _fake_get(url, params=None, timeout=15):
            resp = MagicMock(status_code=200)
            if 'spi' in url:
                resp.json.return_value = {'code': 0, 'data': {'b_3': 'B3', 'b_4': 'B4'}}
            else:
                resp.json.return_value = {'code': 0, 'data': {'code': 0, 'message': ''}}
            return resp

        with patch.object(sess, 'get', side_effect=_fake_get), \
                patch('platforms.bilibili.qr_login.save_cookies') as save_mock:
            res = qr_login.poll_qrcode('k1', sess, save=True)
        self.assertEqual(res.state, 'success')
        self.assertEqual(res.cookies.get('SESSDATA'), 'demo_sess')
        self.assertEqual(res.cookies.get('buvid3'), 'B3')
        save_mock.assert_called_once()

    def test_ffmpeg_real_mux_and_mp3_conversion_when_available(self):
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.skipTest('ffmpeg not installed in test environment')
        with tempfile.TemporaryDirectory() as tmpdir:
            v_in = os.path.join(tmpdir, 'v.mp4')
            a_in = os.path.join(tmpdir, 'a.m4a')
            out_mp4 = os.path.join(tmpdir, 'merged.mp4')
            out_mp3 = os.path.join(tmpdir, 'audio.mp3')
            subprocess.run([ffmpeg, '-y', '-f', 'lavfi', '-i', 'color=c=black:s=64x64:d=0.3', '-c:v', 'libx264', v_in], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run([ffmpeg, '-y', '-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=mono', '-t', '0.3', '-c:a', 'aac', a_in], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            merge_audio_video(v_in, a_in, out_mp4)
            convert_audio_to_mp3(a_in, out_mp3)
            self.assertGreater(os.path.getsize(out_mp4), 0)
            self.assertGreater(os.path.getsize(out_mp3), 0)

    def test_single_video_expands_ugc_season_and_bangumi_when_checked(self):
        platform = BilibiliPlatform()
        fake_view = {
            'bvid': 'BV1xx411c7mD',
            'title': '合集第2集',
            'cid': 2002,
            'owner': {'mid': 888},
            'pages': [{'cid': 2002, 'part': 'P1', 'duration': 60}],
            'ugc_season': {'id': 999, 'mid': 888, 'title': 'Python实战合集'},
        }
        fake_play = {
            'dash': {
                'video': [{'id': 80, 'codecid': 7, 'width': 1920, 'height': 1080, 'baseUrl': 'https://v/1080'}],
                'audio': [{'id': 30280, 'bandwidth': 192000, 'baseUrl': 'https://a/192'}],
            }
        }
        fake_season = {
            'meta': {'name': 'Python实战合集', 'total': 2},
            'page': {'total': 2},
            'archives': [
                {'bvid': 'BV1aa411c7mD', 'title': '第1集'},
                {'bvid': 'BV1xx411c7mD', 'title': '第2集'},
            ],
        }
        items, collections, statuses = [], [], []
        with patch('platforms.bilibili.api.fetch_video_view', return_value=fake_view), \
                patch('platforms.bilibili.api.fetch_video_playurl', return_value=fake_play), \
                patch('platforms.bilibili.api.fetch_season_archives', return_value=fake_season):
            run_batch_parse(
                platform,
                ['https://www.bilibili.com/video/BV1xx411c7mD'],
                cookies_loader=lambda _: {'SESSDATA': 'ok'},
                on_status=statuses.append,
                on_item=lambda info, _p: items.append(info),
                on_collection=lambda col, _p: collections.append(col),
                expand_video_collection=False,
            )
            self.assertEqual(len(items), 1)
            self.assertEqual(len(collections), 0)
            self.assertTrue(any('解析视频所属合集' in s for s in statuses))

            items.clear()
            collections.clear()
            run_batch_parse(
                platform,
                ['https://www.bilibili.com/video/BV1xx411c7mD'],
                cookies_loader=lambda _: {'SESSDATA': 'ok'},
                on_status=lambda _: None,
                on_item=lambda info, _p: items.append(info),
                on_collection=lambda col, _p: collections.append(col),
                expand_video_collection=True,
            )
            self.assertEqual(len(items), 0)
            self.assertEqual(len(collections), 1)
            self.assertEqual(collections[0].title, 'Python实战合集')
            self.assertEqual(len(collections[0].videos), 2)

        fake_bgm_season = {
            'season_id': 4321,
            'season_title': '测试番剧',
            'episodes': [
                {'id': 1001, 'cid': 11, 'title': '1', 'long_title': '开始', 'duration': 60000},
                {'id': 1002, 'cid': 12, 'title': '2', 'long_title': '继续', 'duration': 60000},
            ],
        }
        bgm_collections = []
        with patch('platforms.bilibili.api.fetch_bangumi_season', return_value=fake_bgm_season), \
                patch('platforms.bilibili.api.fetch_bangumi_playurl', return_value=fake_play):
            run_batch_parse(
                platform,
                ['https://www.bilibili.com/bangumi/play/ep1001'],
                cookies_loader=lambda _: {'SESSDATA': 'ok'},
                on_status=lambda _: None,
                on_item=lambda _i, _p: None,
                on_collection=lambda col, _p: bgm_collections.append(col),
                expand_video_collection=True,
            )
        self.assertEqual(len(bgm_collections), 1)
        self.assertEqual(bgm_collections[0].collection_id, 'bangumi:ss4321')
        self.assertEqual(len(bgm_collections[0].videos), 2)


class BilibiliGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_cross_platform_diagnosis_and_switch(self):
        bili_on_dy = diagnose_unrecognized_url('https://www.bilibili.com/video/BV1xx411c7mD', platform_display='抖音')
        self.assertEqual(bili_on_dy.action_type, ACTION_SWITCH_BILIBILI)

        dy_on_bili = diagnose_unrecognized_url('https://www.douyin.com/video/123456', platform_display='B站')
        self.assertEqual(dy_on_bili.action_type, ACTION_SWITCH_DOUYIN)

        with patch.object(MainWindow, '_start_update_check'), \
                patch('gui.app.AuthorizationTab.refresh_license'):
            win = MainWindow([DouyinPlatform(), BilibiliPlatform()])
            try:
                win._switch_platform_with_urls('bilibili', ['https://b23.tv/abc'])
                self.assertEqual(win.stackedWidget.currentWidget(), win.bilibili_download_tab)
                self.assertEqual(win.bilibili_download_tab.url_text.toPlainText(), 'https://b23.tv/abc')

                win._switch_platform_with_urls('douyin', ['https://v.douyin.com/xyz/'])
                self.assertEqual(win.stackedWidget.currentWidget(), win.download_tab)
                self.assertEqual(win.download_tab.url_text.toPlainText(), 'https://v.douyin.com/xyz/')
            finally:
                win.download_tab._executor.shutdown(wait=False)
                if win.bilibili_download_tab:
                    win.bilibili_download_tab._executor.shutdown(wait=False)
                win.close()
                win.deleteLater()
                self.app.processEvents()

    def test_bilibili_tab_audio_format_and_bare_bv_extraction(self):
        tab = BilibiliDownloadTab(
            None,
            BilibiliPlatform(),
            lambda _m: None,
            lambda: {'download_dir': 'downloads'},
            preview_mode=False,
        )
        try:
            self.assertFalse(tab.expand_collection_check.isHidden())
            self.assertEqual(tab.expand_collection_check.text(), '解析视频所属合集')
            self.assertFalse(tab.expand_collection_check.isChecked())
            self.assertLessEqual(tab.minimumSizeHint().width(), 780)
            self.assertFalse(tab.audio_format_combo.isEnabled())
            tab.audio_radio.setChecked(True)
            self.assertTrue(tab.audio_format_combo.isEnabled())
            self.assertEqual(tab.selected_audio_format(), 'm4a')
            tab.audio_format_combo.setCurrentIndex(1)
            self.assertEqual(tab.selected_audio_format(), 'mp3')

            extracted = tab._extract_bilibili_inputs('推荐视频 BV1xx411c7mD 和 https://b23.tv/demo123')
            self.assertEqual(
                extracted,
                ['https://b23.tv/demo123', 'https://www.bilibili.com/video/BV1xx411c7mD'],
            )
        finally:
            tab._executor.shutdown(wait=False)
            tab.close()
            tab.deleteLater()
            self.app.processEvents()

    def test_qr_dialog_renders_real_qrcode_pixmap(self):
        pixmap = BilibiliQrLoginDialog._render_qr_pixmap('https://passport.bilibili.com/h5-app/passport/login/scan?navhide=1&qrcode_key=test')
        self.assertFalse(pixmap.isNull())
        self.assertGreater(pixmap.width(), 50)

    def test_platform_badge_icons_render_non_empty_pixmaps(self):
        for badge_icon in (DOUYIN_ICON, BILIBILI_ICON):
            pm = badge_icon.icon().pixmap(24, 24)
            self.assertFalse(pm.isNull())
            self.assertEqual(pm.width(), 24)
            self.assertEqual(pm.height(), 24)
