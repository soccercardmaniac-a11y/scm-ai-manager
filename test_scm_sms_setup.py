from unittest import TestCase
from scm_sms_setup import policy_pages

class Setup(TestCase):
    def test_only_published_matching_urls(self):
        self.assertEqual(policy_pages([
            dict(alias='trang-1',title='Điều khoản sử dụng',published_on='2026-12-01'),
            dict(alias='chinh-sach-bao-mat',published_on='2026-12-01'),
            dict(alias='bao-mat',published_on=None),
            dict(alias='bao-mat?token=ignore',published_on=True),
            dict(alias='dau-gia',title='Đấu giá',published_on=True),
        ]),['chinh-sach-bao-mat','trang-1'])
