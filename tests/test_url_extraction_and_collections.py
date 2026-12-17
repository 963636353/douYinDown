"""Tests for share-text URL extraction, Douyin collection parsing, and episode selection."""

import os
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication, QWidget

from core.base_platform import CollectionInfo, VideoInfo
from core.url_extractor import extract_urls, parse_episode_selection
from gui.collection_dialog import CollectionSelectDialog
from gui.download_tab import DownloadTab
from platforms.douyin.platform import DouyinPlatform


REAL_SHARE_TEXT = (
    '1.20 :1pm t@R.xf BGV:/ 06/02 别再叫AI改高级了！5.2k星苹果规范按字号对比度直接改 '
    '# 开源项目 # GitHub # AI编程 # UI设计 # appledesign  '
    'https://v.douyin.com/XXpbtS07vHw/ 复制此链接，打开Dou音搜索，直接观看视频！'
)


def _mock_response(data=None, url=''):
    resp = Mock()
    resp.status_code = 200
    resp.url = url
    resp.text = ''
    resp.json.return_value = data
    return resp


class UrlExtractorTests(unittest.TestCase):
    def test_extracts_real_douyin_share_copy(self):
        self.assertEqual(extract_urls(REAL_SHARE_TEXT), ['https://v.douyin.com/XXpbtS07vHw/'])

    def test_extracts_multiline_mixed_urls_and_deduplicates_in_order(self):
        raw = (
            '先看第一个（https://v.douyin.com/aaa/），还有第二个：\n'
            '纯文字说明行，不包含链接\n'
            '重复的 https://v.douyin.com/aaa/ 和合集 https://www.douyin.com/collection/7123456789。'
        )
        self.assertEqual(
            extract_urls(raw),
            [
                'https://v.douyin.com/aaa/',
                'https://www.douyin.com/collection/7123456789',
            ],
        )

    def test_returns_empty_for_plain_text_without_urls(self):
        self.assertEqual(extract_urls('这里只有文案没有链接'), [])

    def test_parse_episode_selection_supports_ranges_and_rejects_invalid(self):
        self.assertEqual(parse_episode_selection('1-3, 5，8~10', 12), [1, 2, 3, 5, 8, 9, 10])
        self.assertEqual(parse_episode_selection('7-5', 10), [5, 6, 7])
        with self.assertRaises(ValueError):
            parse_episode_selection('0-3', 10)
        with self.assertRaises(ValueError):
            parse_episode_selection('1-15', 10)
        with self.assertRaises(ValueError):
            parse_episode_selection('abc', 10)


class DouyinCollectionTests(unittest.TestCase):
    def setUp(self):
        self.platform = DouyinPlatform()

    def test_extracts_collection_id_from_web_and_share_urls(self):
        self.assertEqual(
            self.platform.extract_collection_id('https://www.douyin.com/collection/7123456789012345678'),
            '7123456789012345678',
        )
        self.assertEqual(
            self.platform.extract_collection_id('https://www.iesdouyin.com/share/mix/detail/7123456789012345678/?foo=1'),
            '7123456789012345678',
        )
        # 手机端新版合集分享短链重定向到 /share/playlet/detail/<id>/
        playlet_url = 'https://www.iesdouyin.com/share/playlet/detail/7682264858696124457/?schema_type=43'
        self.assertEqual(self.platform.extract_collection_id(playlet_url), '7682264858696124457')
        self.assertIsNone(self.platform.extract_video_id(playlet_url))
        # 合集链接带 modal_id 时不能被误判为单视频
        col_with_modal = 'https://www.douyin.com/collection/7123456789012345678?modal_id=999999'
        self.assertEqual(self.platform.extract_collection_id(col_with_modal), '7123456789012345678')
        self.assertIsNone(self.platform.extract_video_id(col_with_modal))

        # 电脑端 /user/self 或主页弹窗带 modal_id 时应识别为对应作品，纯主页仍识别为主页
        self_modal = (
            'https://www.douyin.com/user/self?from_tab_name=main'
            '&modal_id=7618403259375603688&showTab=favorite_collection'
        )
        self.assertEqual(self.platform.extract_video_id(self_modal), '7618403259375603688')
        self.assertIsNone(self.platform.extract_profile_id(self_modal))
        pure_profile = 'https://www.douyin.com/user/MS4wLjABAAAA_test_uid'
        self.assertIsNone(self.platform.extract_video_id(pure_profile))
        self.assertEqual(self.platform.extract_profile_id(pure_profile), 'MS4wLjABAAAA_test_uid')

        redirected = _mock_response(url='https://www.iesdouyin.com/share/mix/detail/7555666777/')
        with patch('platforms.douyin.url_parser.requests.get', return_value=redirected):
            self.assertEqual(
                self.platform.extract_collection_id('分享合集 https://v.douyin.com/mixShort/ 打开看'),
                '7555666777',
            )

    def test_extracts_aweme_id_from_iesdouyin_share_and_slides_urls(self):
        cases = [
            ('https://www.iesdouyin.com/share/video/7151957748056476965/?from_ssr=1', '7151957748056476965'),
            ('https://www.iesdouyin.com/share/note/7565318000207858944/?region=CN', '7565318000207858944'),
            ('https://www.iesdouyin.com/share/slides/7341613326910115122/', '7341613326910115122'),
            ('https://www.douyin.com/share/video/7714632154180816182/', '7714632154180816182'),
            ('https://www.douyin.com/slides/7341613326910115122', '7341613326910115122'),
        ]
        for url, expected in cases:
            self.assertEqual(self.platform.extract_video_id(url), expected)
            self.assertIsNone(self.platform.extract_collection_id(url))
            self.assertIsNone(self.platform.extract_profile_id(url))

        single_hop = _mock_response(
            url='https://www.iesdouyin.com/share/video/7151957748056476965/?from_ssr=1'
        )
        with patch('platforms.douyin.url_parser.requests.get', return_value=single_hop):
            self.assertEqual(
                self.platform.extract_video_id('https://v.douyin.com/54JuM8TDh4Q/'),
                '7151957748056476965',
            )

    def test_get_collection_videos_paginates_and_preserves_episode_numbers(self):
        def aweme(aid, title, episode):
            return {
                'aweme_id': aid,
                'desc': title,
                'mix_info': {
                    'mix_name': 'Python 实战合集:入门',
                    'statis': {'current_episode': episode},
                },
                'video': {'play_addr': {'url_list': [f'https://cdn.example/{aid}.mp4']}},
            }

        page1 = _mock_response({
            'status_code': 0,
            'has_more': 1,
            'cursor': 20,
            'aweme_list': [aweme('101', '第一讲', 1), aweme('102', '第五讲', 5)],
        })
        page2 = _mock_response({
            'status_code': 0,
            'has_more': 0,
            'cursor': 20,
            'aweme_list': [aweme('103', '第十讲', 10)],
        })

        progress = []
        with patch('platforms.douyin.platform.requests.get', side_effect=[page1, page2]), \
                patch('platforms.douyin.api.generate_abogus', return_value='signed=1'), \
                patch('platforms.douyin.platform.time.sleep'):
            col = self.platform.get_collection_videos(
                '7555666777',
                {'sessionid': 's'},
                progress_callback=lambda found, p, more: progress.append((found, p, more)),
            )

        self.assertEqual(col.title, 'Python 实战合集:入门')
        self.assertEqual(len(col.videos), 3)
        self.assertEqual(progress, [(2, 1, True), (3, 2, False)])
        self.assertEqual(col.videos[0].extra['subdir'], 'Python 实战合集_入门')
        self.assertEqual(col.videos[1].extra['episode'], 5)
        self.assertTrue(col.videos[1].extra['filename'].startswith('05_'))
        self.assertTrue(col.videos[1].extra['preserve_filename'])

    def test_video_info_exposes_belonging_collection_metadata(self):
        detail = {
            'aweme_id': '7533521773900418338',
            'desc': '马东锡剪辑',
            'mix_info': {'mix_id': '7682264858696124457', 'mix_name': '马东锡'},
            'video': {'play_addr': {'url_list': ['https://cdn.example/v.mp4']}},
        }
        info = self.platform._video_info_from_aweme(detail)
        self.assertEqual(info.extra.get('collection_id'), '7682264858696124457')
        self.assertEqual(info.extra.get('collection_title'), '马东锡')


class CollectionDialogAndDownloadTabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _make_collection(self, count=10):
        videos = []
        for ep in range(1, count + 1):
            videos.append(VideoInfo(
                video_id=f'v{ep}',
                title=f'第{ep}讲标题',
                video_url=f'https://cdn.example/v{ep}.mp4',
                audio_url=f'https://cdn.example/a{ep}.mp3',
                extra={
                    'subdir': '示例合集',
                    'episode': ep,
                    'filename': f'{ep:02d}_第{ep}讲标题_v{ep}.mp4',
                    'preserve_filename': True,
                },
            ))
        return CollectionInfo(collection_id='9001', title='示例合集', videos=videos, total_count=count)

    def test_dialog_supports_select_all_clear_invert_and_range(self):
        parent = QWidget()
        dialog = CollectionSelectDialog(self._make_collection(10), parent)
        try:
            self.assertEqual(len(dialog.selected_videos()), 10)
            dialog.clear_selection()
            self.assertEqual(len(dialog.selected_videos()), 0)
            self.assertFalse(dialog.yesButton.isEnabled())

            dialog.apply_range('5-7')
            chosen = dialog.selected_videos()
            self.assertEqual([v.extra['episode'] for v in chosen], [5, 6, 7])
            self.assertTrue(dialog.yesButton.isEnabled())
            self.assertTrue(dialog.error_label.isHidden())

            dialog.invert_selection()
            self.assertEqual(len(dialog.selected_videos()), 7)

            dialog.apply_range('1-99')
            self.assertFalse(dialog.error_label.isHidden())
        finally:
            dialog.deleteLater()
            parent.deleteLater()

    def test_download_tab_preserves_collection_subdir_and_episode_prefix(self):
        with tempfile.TemporaryDirectory() as dir1, tempfile.TemporaryDirectory() as dir2:
            config = {'download_dir': dir1, 'max_concurrent': 2}
            parent = QWidget()
            platform = DouyinPlatform()
            tab = DownloadTab(parent, [platform], lambda _m: None, lambda: dict(config))
            try:
                col = self._make_collection(10)
                # 只模拟加入选中的第 5~7 集
                for info in col.videos[4:7]:
                    tab._add_item(info, platform)

                iids = list(tab.download_list.item_data.keys())
                self.assertEqual(len(iids), 3)
                first_path = tab.download_list.item_data[iids[0]]['filepath']
                self.assertEqual(os.path.dirname(first_path), os.path.join(dir1, '示例合集'))
                self.assertTrue(os.path.basename(first_path).startswith('05_'))

                # 修改保存目录时仍保留合集子目录与原集数前缀
                tab.apply_settings({'download_dir': dir2})
                moved_path = tab.download_list.item_data[iids[0]]['filepath']
                self.assertEqual(os.path.dirname(moved_path), os.path.join(dir2, '示例合集'))
                self.assertTrue(os.path.basename(moved_path).startswith('05_'))

                # 允许同视频分别加入列表（如再次添加音频版）
                tab.audio_radio.setChecked(True)
                tab._add_item(col.videos[4], platform)
                self.assertEqual(len(tab.download_list.item_data), 4)
            finally:
                tab._executor.shutdown(wait=False)
                parent.deleteLater()


if __name__ == '__main__':
    unittest.main()
