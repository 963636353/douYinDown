import io
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

from core.base_platform import ImageItem
from core.download_runner import execute_media_download
from core.downloader import download_images, save_caption_file
from core.error_diagnosis import (
    ACTION_SWITCH_XIAOHONGSHU,
    diagnose_parse_error,
    diagnose_unrecognized_url,
)
from platforms.xiaohongshu.note_parser import (
    build_caption_text,
    extract_initial_state,
    extract_note_dict,
    extract_profile_ssr_data,
    parse_note_to_video_info,
    parse_profile_card_to_video_info,
)
from platforms.xiaohongshu.platform import XiaohongshuPlatform
from platforms.xiaohongshu.url_parser import (
    decode_ref,
    extract_note_ref,
    extract_profile_ref,
)


class XiaohongshuCoreTests(unittest.TestCase):
    def test_url_parser_extracts_note_and_profile_with_xsec_token(self):
        note_id = '66a1b2c3d4e5f60718293a4b'
        uid = '5f1234567890abcdef123456'

        ref1 = extract_note_ref(
            f'https://www.xiaohongshu.com/explore/{note_id}?xsec_token=ABcd123%3D&xsec_source=pc_feed'
        )
        self.assertEqual(decode_ref(ref1), (note_id, 'ABcd123=', 'pc_feed'))

        ref2 = extract_note_ref(f'https://www.xiaohongshu.com/discovery/item/{note_id}')
        self.assertEqual(decode_ref(ref2), (note_id, '', ''))

        ref3 = extract_note_ref(f'https://www.xiaohongshu.com/user/profile/{uid}/{note_id}?xsec_token=tok9')
        self.assertEqual(decode_ref(ref3), (note_id, 'tok9', ''))
        self.assertIsNone(extract_profile_ref(f'https://www.xiaohongshu.com/user/profile/{uid}/{note_id}'))

        pref = extract_profile_ref(f'https://www.xiaohongshu.com/user/profile/{uid}?xsec_token=ptok')
        self.assertEqual(decode_ref(pref), (uid, 'ptok', ''))

    def test_initial_state_handles_js_undefined_and_parses_video_and_images(self):
        html = (
            '<html><script>window.__INITIAL_STATE__='
            '{"note":{"noteDetailMap":{"66a1b2c3d4e5f60718293a4b":{"note":{'
            '"noteId":"66a1b2c3d4e5f60718293a4b","type":"video","title":"测试视频标题",'
            '"desc":"正文内容 包含 undefined 字样","time":1700000000000,"extra":undefined,'
            '"user":{"nickname":"测试博主","userId":"u123"},'
            '"tagList":[{"name":"教程"},{"name":"摄影"}],'
            '"video":{"media":{"stream":{'
            '"h264":[{"masterUrl":"http://v.xhscdn.com/1080.mp4","backupUrls":["https://b.xhscdn.com/1080.mp4"],"width":1080,"height":1920,"videoBitrate":3000000}],'
            '"h265":[{"masterUrl":"https://v.xhscdn.com/h265.mp4","width":1080,"height":1920}]'
            '}},"consumer":{"originVideoKey":"origin/key.mp4"}}'
            '}}}}};</script></html>'
        )
        state = extract_initial_state(html)
        note = extract_note_dict(state, '66a1b2c3d4e5f60718293a4b')
        self.assertIsNotNone(note)
        self.assertIn('undefined 字样', note['desc'])

        info = parse_note_to_video_info(note)
        self.assertEqual(info.video_id, '66a1b2c3d4e5f60718293a4b')
        self.assertEqual(info.video_url, 'https://v.xhscdn.com/1080.mp4')
        self.assertEqual(len(info.video_variants), 3)
        self.assertIn('#教程 #摄影', info.extra['caption_text'])
        self.assertIn('测试博主', info.extra['caption_text'])

    def test_initial_state_handles_js_constructors_and_ef4_video_streams(self):
        html = (
            '<script>window.__INITIAL_STATE__={'
            '"AiNoteDetailStore":{"noteDetailMap":new Map([]),"seen":new Set(["a"]),"at":new Date(0)},'
            '"note":{"noteDetailMap":{"6b0410ab000000001802eb18":{"note":{'
            '"noteId":"6b0410ab000000001802eb18","type":"video","title":"EF4视频",'
            '"video":{"media":{"stream":{'
            '"EF4":[{"masterUrl":"http://sns-video-v2.xhscdn.com/1080.mp4","width":1080,"height":1920,"videoBitrate":2000000}],'
            '"EF5":[{"masterUrl":"http://sns-video-v2.xhscdn.com/hevc.mp4","width":1080,"height":1920,"videoBitrate":1500000}]'
            '}}}}}}}}; </script>'
        )
        state = extract_initial_state(html)
        note = extract_note_dict(state, '6b0410ab000000001802eb18')
        self.assertIsNotNone(note)
        info = parse_note_to_video_info(note)
        self.assertEqual(len(info.video_variants), 2)
        self.assertEqual(info.video_variants[0].label, '1080P (H.264)')
        self.assertEqual(info.video_variants[1].label, '1080P (H.265)')

    def test_image_and_live_photo_note_parsing(self):
        note = {
            'noteId': '66a1b2c3d4e5f60718293a4c',
            'type': 'normal',
            'title': '实况图文笔记',
            'desc': '多图分享',
            'imageList': [
                {
                    'urlDefault': 'http://sns-webpic-qc.xhscdn.com/pic1!nd_dft_wlteh_webp_3',
                    'urlPre': 'http://sns-webpic-qc.xhscdn.com/pic1!nd_prv',
                    'livePhoto': True,
                    'stream': {
                        'h264': [{'masterUrl': 'http://sns-video-bd.xhscdn.com/live1.mp4'}]
                    },
                },
                {
                    'infoList': [
                        {'imageScene': 'WB_PRV', 'url': 'https://sns-webpic-qc.xhscdn.com/pic2_prv'},
                        {'imageScene': 'WB_DFT', 'url': 'https://sns-webpic-qc.xhscdn.com/pic2_dft'},
                    ],
                    'livePhoto': False,
                },
            ],
        }
        info = parse_note_to_video_info(note)
        self.assertEqual(len(info.images), 2)
        self.assertEqual(info.images[0].live_video_url, 'https://sns-video-bd.xhscdn.com/live1.mp4')
        self.assertEqual(info.images[1].url, 'https://sns-webpic-qc.xhscdn.com/pic2_dft')
        self.assertIn('实况图文笔记', build_caption_text(note))

    def test_webp_converts_to_jpg_and_png_kept_lossless_with_caption(self):
        webp_buf = io.BytesIO()
        Image.new('RGBA', (16, 16), (255, 36, 66, 200)).save(webp_buf, format='WEBP')
        webp_bytes = webp_buf.getvalue()

        png_buf = io.BytesIO()
        Image.new('RGB', (16, 16), (0, 120, 212)).save(png_buf, format='PNG')
        png_bytes = png_buf.getvalue()

        def fake_get(url, headers=None, stream=True, timeout=30):
            resp = MagicMock()
            resp.__enter__.return_value = resp
            resp.status_code = 200
            if url.endswith('.webp'):
                resp.headers = {'Content-Type': 'image/webp'}
                resp.iter_content.return_value = [webp_bytes]
            else:
                resp.headers = {'Content-Type': 'image/png'}
                resp.iter_content.return_value = [png_bytes]
            return resp

        with tempfile.TemporaryDirectory() as tmpdir, patch('core.downloader.requests.get', side_effect=fake_get):
            items = [
                ImageItem(url='https://cdn.example/1.webp'),
                ImageItem(url='https://cdn.example/2.png'),
            ]
            saved = download_images(items, tmpdir, headers={}, convert_non_standard=True)
            self.assertTrue(saved[0].endswith('.jpg'))
            self.assertTrue(saved[1].endswith('.png'))
            self.assertFalse(os.path.exists(os.path.join(tmpdir, '01.webp')))
            with Image.open(saved[0]) as converted:
                self.assertEqual(converted.format, 'JPEG')
            with open(saved[1], 'rb') as f:
                self.assertEqual(f.read(), png_bytes)

            txt = save_caption_file('标题：测试\n正文：你好', tmpdir, is_folder=True)
            self.assertTrue(txt and os.path.isfile(txt))
            with open(txt, encoding='utf-8') as f:
                self.assertIn('标题：测试', f.read())

    def test_lazy_profile_card_download_and_caption_save(self):
        card = {
            'note_id': '66a1b2c3d4e5f60718293a4d',
            'display_title': '博主视频',
            'type': 'video',
            'xsec_token': 'tok_profile',
        }
        info = parse_profile_card_to_video_info(card, author_name='博主A')
        self.assertTrue(info.extra['lazy_resolve'])
        self.assertEqual(info.extra['subdir'], '博主A')

        fake_platform = MagicMock()
        fake_platform.resolve_download_media.return_value = {
            'media_type': 'video',
            'video_urls': ['https://v.xhscdn.com/demo.mp4'],
            'audio_urls': [],
            'images': [],
            'caption_text': '标题：博主视频\n正文：文案内容',
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            mp4_path = os.path.join(tmpdir, '01_博主视频.mp4')
            data = {
                'platform': 'xiaohongshu',
                'media_type': 'video',
                'filepath': mp4_path,
                'lazy_resolve': True,
                'xhs_note_ref': info.extra['xhs_note_ref'],
                'save_caption': True,
                'convert_webp': True,
            }

            def fake_dl(url, filepath, headers, cb):
                with open(filepath, 'wb') as f:
                    f.write(b'mp4')

            execute_media_download(data, fake_platform, {}, {}, None, download_video_fn=fake_dl)
            self.assertTrue(os.path.isfile(mp4_path))
            txt_path = os.path.join(tmpdir, '01_博主视频.txt')
            self.assertTrue(os.path.isfile(txt_path))
            with open(txt_path, encoding='utf-8') as f:
                self.assertIn('文案内容', f.read())

    def test_browser_login_ignores_guest_web_session(self):
        fake_page = MagicMock()
        fake_page.evaluate.return_value = False
        guest = [{'name': 'web_session', 'value': 'guest_sess_1'}]
        self.assertFalse(
            XiaohongshuPlatform.is_browser_logged_in(fake_page, guest, {'web_session': 'guest_sess_1'})
        )
        self.assertFalse(
            XiaohongshuPlatform.is_browser_logged_in(fake_page, guest, {})
        )

        # Real login issuing id_token must pass immediately even if initial_cookies raced.
        with_token = [{'name': 'web_session', 'value': 'real_sess'}, {'name': 'id_token', 'value': 'tok_real'}]
        self.assertTrue(
            XiaohongshuPlatform.is_browser_logged_in(fake_page, with_token, {'web_session': 'real_sess', 'id_token': 'tok_real'})
        )

        # Upgraded web_session with hidden/gone login modal passes even without id_token.
        upgraded = [{'name': 'web_session', 'value': 'real_user_sess_2'}]
        fake_page.evaluate.side_effect = [False, False]
        self.assertTrue(
            XiaohongshuPlatform.is_browser_logged_in(fake_page, upgraded, {'web_session': 'guest_sess_1'})
        )

        # Upgraded web_session while login modal is still visible must wait.
        fake_page.evaluate.side_effect = [False, True]
        self.assertFalse(
            XiaohongshuPlatform.is_browser_logged_in(fake_page, upgraded, {'web_session': 'guest_sess_1'})
        )

        # DOM confirmed logged in passes cleanly.
        fake_page.evaluate.side_effect = None
        fake_page.evaluate.return_value = True
        self.assertTrue(
            XiaohongshuPlatform.is_browser_logged_in(fake_page, upgraded, {'web_session': 'guest_sess_1'})
        )

    def test_ssr_profile_extraction_and_error_diagnosis(self):
        state = {
            'user': {
                'userPageData': {'basicInfo': {'nickname': '小红书创作者'}},
                'notes': [[{'id': '66a1b2c3d4e5f60718293a4e', 'xsecToken': 'tk1', 'noteCard': {'displayTitle': '作品1', 'type': 'normal'}}]],
                'tabMeta': {'hasMore': False},
            }
        }
        nick, cards, has_more = extract_profile_ssr_data(state)
        self.assertEqual(nick, '小红书创作者')
        self.assertEqual(len(cards), 1)
        self.assertFalse(has_more)

        diag = diagnose_unrecognized_url('https://xhslink.com/a/abc123', platform_display='抖音')
        self.assertEqual(diag.action_type, ACTION_SWITCH_XIAOHONGSHU)

        diag_xsec = diagnose_parse_error(
            RuntimeError('作品不可访问：当前链接缺少 xsec_token 访问凭证'),
            platform_display='小红书',
        )
        self.assertEqual(diag_xsec.category, 'video_unavailable')
        self.assertIn('xsec_token', diag_xsec.suggestion)


class XiaohongshuGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt5.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_xiaohongshu_tab_icon_and_cross_platform_switch(self):
        from gui.app import MainWindow
        from gui.platform_icons import XIAOHONGSHU_ICON
        from platforms.bilibili.platform import BilibiliPlatform
        from platforms.douyin.platform import DouyinPlatform

        pm = XIAOHONGSHU_ICON.icon().pixmap(24, 24)
        self.assertFalse(pm.isNull())

        win = MainWindow([DouyinPlatform(), BilibiliPlatform(), XiaohongshuPlatform()])
        win._start_update_check = lambda: None
        try:
            self.assertIsNotNone(win.xiaohongshu_download_tab)
            self.assertFalse(win.xiaohongshu_download_tab._preview_mode)
            self.assertTrue(win.xiaohongshu_download_tab.save_caption_enabled())
            self.assertTrue(win.xiaohongshu_download_tab.convert_webp_enabled())
            self.assertLessEqual(win.xiaohongshu_download_tab.minimumSizeHint().width(), 720)

            win._switch_platform_with_urls('xiaohongshu', ['https://xhslink.com/a/demo'])
            self.assertIn('xhslink.com/a/demo', win.xiaohongshu_download_tab.url_text.toPlainText())

            for tab in (win.download_tab, win.bilibili_download_tab, win.xiaohongshu_download_tab):
                banner = tab.parse_progress_banner
                self.assertTrue(banner.isHidden())
                banner.start('[*] 正在解析主页作品...')
                self.assertFalse(banner.isHidden())
                self.assertEqual(banner.status_label.text(), '正在解析主页作品...')
                banner.update_status('[*] (1/1) 主页第 2 页，已找到 40 个作品，继续翻页')
                self.assertIn('主页第 2 页', banner.status_label.text())
                banner.mark_stopping()
                self.assertFalse(banner.stop_btn.isEnabled())
                banner.finish()
                self.assertTrue(banner.isHidden())
        finally:
            win.close()

    def test_run_batch_parse_cancel_event_stops_and_preserves_partial_items(self):
        import threading
        from core.base_platform import VideoInfo
        from core.parse_service import run_batch_parse

        cancel_event = threading.Event()
        added = []
        statuses = []

        class FakeProfilePlatform:
            name = 'xiaohongshu'
            display_name = '小红书'
            session_cookie_names = ['web_session']

            def resolve_short_url(self, url, raise_on_error=False):
                return url

            def extract_collection_id(self, url):
                return None

            def extract_video_id(self, url):
                return None

            def extract_profile_id(self, url):
                return 'uid123'

            def get_profile_videos(self, profile_id, cookies, progress_callback=None, *, cancel_event=None):
                items = [VideoInfo(video_id='n1', title='作品1', video_url='https://v/1.mp4')]
                if progress_callback:
                    progress_callback(1, 1, True)
                cancel_event.set()
                if cancel_event.is_set():
                    return items
                items.append(VideoInfo(video_id='n2', title='作品2', video_url='https://v/2.mp4'))
                return items

        res = run_batch_parse(
            FakeProfilePlatform(),
            ['https://www.xiaohongshu.com/user/profile/uid123', 'https://www.xiaohongshu.com/user/profile/uid456'],
            cookies_loader=lambda _name: {'web_session': 'ok'},
            on_status=statuses.append,
            on_item=lambda info, _p: added.append(info.video_id),
            on_collection=lambda _c, _p: None,
            cancel_event=cancel_event,
        )
        self.assertTrue(res.cancelled)
        self.assertEqual(added, ['n1'])
        self.assertEqual(res.failures, [])
        self.assertTrue(any('已停止解析' in s for s in statuses))


if __name__ == '__main__':
    unittest.main()
