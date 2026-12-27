import json
import tempfile
import unittest
from pathlib import Path
import prepare_site
from editorial_guides import add_guides, PATH, IDS

class EditorialGuideTests(unittest.TestCase):
    def test_guide_has_sources_and_round_trip_links_without_invented_reservations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            targets = ['tokyo/museum/free/index.html'] + [f'facility/{key}/index.html' for key in IDS]
            for relative in targets:
                p = root / relative
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('<html><main>Existing page</main></html>')
            urls = add_guides(root, 'https://example.test/', prepare_site.facility_data())
            page = (root / PATH / 'index.html').read_text()
            self.assertEqual(urls, ['https://example.test/' + PATH])
            for ident in IDS:
                self.assertIn(f'facility/{ident}/', page)
            self.assertIn('通常入館の予約要否は公式利用案内に明記なし', page)
            self.assertIn('日曜日は通常休館', page)
            self.assertIn('実地訪問に基づくレビューや人気順のランキングではありません', page)
            self.assertIn('https://www.admt.jp/guide/visit/', page)
            self.assertNotIn('noindex', page)
            for relative in targets:
                self.assertIn(PATH, (root / relative).read_text())

if __name__ == '__main__':
    unittest.main()
