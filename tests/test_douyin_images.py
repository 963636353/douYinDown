"""Tests for Douyin image/note and Live Photo parsing and downloading."""

import os
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication, QWidget

from core.base_platform import ImageItem, VideoInfo
from core.downloader import download_images
from gui.download_tab import DownloadTab
from platforms.douyin.platform import DouyinPlatform


def _stream_resp(status=200, content_type='image/jpeg', chunks=(b'\xff\xd8\xffdemo',)):
    resp = Mock()
    resp.status_code = status
    resp.headers = {'Content-Type': content_type}
    resp.iter_content.return_value = list(chunks)
    resp.__enter__ = Mock(return_value=resp)
    resp.__exit__ = Mock(return_value=False)
    return resp


class DouyinImageAndLivePhotoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_extracts_watermark_free_jpeg_first_and_live_photo_video(self):
        platform = DouyinPlatform()
        detail = {
            'aweme_id': '7618403259375603688',
            'desc': '红发舞娘 #妮露',
            'images': [
                {
                    'width': 1730,
                    'height': 2306,
                    'url_list': [
                        'https://p3.example/img1.webp?sig=1',
                        'https://p9.example/img1.webp?sig=2',
                        'https://p3.example/img1.jpeg?sig=3',
                    ],
                    'download_url_list': ['https://p3.example/water_img1.jpeg?sig=w'],
                },
                {
                    'width': 1080,
                    'height': 1920,
                    'url_list': ['https://p3.example/live2.jpeg?sig=4'],
                    'video': {
                        'play_addr': {'url_list': ['https://v.example/live2.mp4']},
                    },
                },
            ],
            'video': {},
            'music': {'play_url': {'url_list': ['https://m.example/bgm.mp3']}},
        }

        info = platform._video_info_from_aweme(detail)
        self.assertEqual(len(info.images), 2)
        self.assertEqual(info.images[0].url, 'https://p3.example/img1.jpeg?sig=3')
        self.assertEqual(info.images[0].ext, '.jpg')
        self.assertIsNone(info.images[0].live_video_url)
        self.assertEqual(info.images[1].live_video_url, 'https://v.example/live2.mp4')
        self.assertEqual(info.extra['media_type'], 'image')
        self.assertEqual(info.extra['image_count'], 2)
        self.assertEqual(info.extra['live_photo_count'], 1)
        self.assertEqual(info.extra['image_folder'], '红发舞娘 #妮露_7618403259375603688')

    def test_download_images_falls_back_on_error_and_saves_numbered_files_and_live_mp4(self):
        items = [
            ImageItem(
                url='https://bad.example/1.jpeg',
                backup_urls=['https://good.example/1.webp'],
                ext='.jpg',
            ),
            ImageItem(
                url='https://good.example/2.jpeg',
                live_video_url='https://good.example/2_live.mp4',
                ext='.jpg',
            ),
        ]
        progress = []
        side_effects = [
            ConnectionError('ssl eof'),
            _stream_resp(200, 'image/webp', (b'RIFFwebp',)),
            _stream_resp(200, 'image/jpeg', (b'\xff\xd8\xffjpg',)),
            _stream_resp(200, 'video/mp4', (b'ftypmp4',)),
        ]
        with tempfile.TemporaryDirectory() as tmpdir, \
                patch('core.downloader.requests.get', side_effect=side_effects):
            target = os.path.join(tmpdir, '红发舞娘_7618403259375603688')
            saved = download_images(items, target, {}, lambda d, t: progress.append((d, t)))

            self.assertEqual(
                [os.path.basename(p) for p in saved],
                ['01.webp', '02.jpg', '02_live.mp4'],
            )
            self.assertEqual(progress, [(1, 3), (2, 3), (3, 3)])
            for path in saved:
                self.assertTrue(os.path.isfile(path))

    def test_download_tab_queues_image_subdir_and_preserves_audio_option(self):
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            parent = QWidget()
            platform = DouyinPlatform()
            tab = DownloadTab(parent, [platform], lambda _m: None, lambda: {'download_dir': d1})
            try:
                info = VideoInfo(
                    video_id='7618403259375603688',
                    title='红发舞娘',
                    video_url='',
                    audio_url='https://m.example/bgm.mp3',
                    images=[
                        ImageItem(url='https://p.example/1.jpeg', ext='.jpg'),
                        ImageItem(url='https://p.example/2.jpeg', live_video_url='https://v.example/2.mp4', ext='.jpg'),
                    ],
                    extra={'media_type': 'image', 'image_folder': '红发舞娘_7618403259375603688'},
                )
                tab._add_item(info, platform)
                iid = next(iter(tab.download_list.item_data))
                data = tab.download_list.item_data[iid]
                self.assertEqual(data['media_type'], 'image')
                self.assertEqual(data['filepath'], os.path.join(d1, '红发舞娘_7618403259375603688'))
                self.assertEqual(len(data['images']), 2)
                self.assertTrue(data['preserve_filename'])

                # 修改保存目录时保持图文子文件夹名
                tab.apply_settings({'download_dir': d2})
                self.assertEqual(data['filepath'], os.path.join(d2, '红发舞娘_7618403259375603688'))

                # 切换音频模式仍可单独提取图文背景音
                tab.audio_radio.setChecked(True)
                tab._add_item(info, platform)
                audio_iid = list(tab.download_list.item_data.keys())[1]
                self.assertEqual(tab.download_list.item_data[audio_iid]['media_type'], 'audio')
                self.assertTrue(tab.download_list.item_data[audio_iid]['filepath'].endswith('.mp3'))
            finally:
                tab._executor.shutdown(wait=False)
                parent.deleteLater()


if __name__ == '__main__':
    unittest.main()
