import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
import prepare_site as site

IDS=['boj-currency-museum','setagaya-local-history-museum','toshima-local-history-museum','omori-nori-museum','suzuki-shintaro-memorial-museum']
CASES=[('boj-currency-museum','2027-01-04',False),('boj-currency-museum','2027-01-05',True),('boj-currency-museum','2027-01-11',True),('boj-currency-museum','2027-01-12',True),('setagaya-local-history-museum','2027-01-04',False),('setagaya-local-history-museum','2027-01-05',True),('setagaya-local-history-museum','2027-01-11',False),('setagaya-local-history-museum','2027-01-12',False),('toshima-local-history-museum','2027-01-22',False),('toshima-local-history-museum','2027-01-23',True),('omori-nori-museum','2027-01-03',False),('omori-nori-museum','2027-01-04',True),('omori-nori-museum','2027-01-18',False),('omori-nori-museum','2027-01-19',True),('suzuki-shintaro-memorial-museum','2027-01-04',False),('suzuki-shintaro-memorial-museum','2027-01-05',True),('suzuki-shintaro-memorial-museum','2027-01-11',True),('suzuki-shintaro-memorial-museum','2027-01-12',False)]
class JanuaryAdditionsTests(unittest.TestCase):
    def test_verified_scope_and_noninvented_reservations(self):
        rows=site.facility_data(); indexed={f['facility_id']:f for f in rows}
        self.assertEqual(len(rows),len(indexed))
        for ident in IDS:
            f=indexed[ident]
            self.assertTrue(site.approved(f));self.assertEqual(f['last_checked'],'2027-01-01')
            self.assertFalse(site.open_on(f,date(2027,2,2)))
            self.assertGreaterEqual(len(f['verification_sources']),2)
            self.assertNotIn('photo',f)
            self.assertNotIn('予約不要',f['visit_info']['reservation'])
        for ident,day,expected in CASES:
            self.assertEqual(site.open_on(indexed[ident],date.fromisoformat(day)),expected,ident+day)
    def test_details_listing_and_sitemap_expose_verified_conditions(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch('sys.argv',['prepare_site.py','--site-url','https://example.test/','--output',directory,'--today','2027-01-01']),redirect_stdout(StringIO()):site.main()
            out=Path(directory);listing=(out/'tokyo/museum/free/index.html').read_text();sitemap=(out/'sitemap.xml').read_text()
            for ident in IDS:
                url='https://example.test/facility/'+ident+'/'
                detail=(out/'facility'/ident/'index.html').read_text()
                self.assertIn(url,listing);self.assertIn(url,sitemap);self.assertIn('rel="canonical" href="'+url+'"',detail)
                self.assertIn('2027-01-01',detail);self.assertIn('運営情報',detail)
            toshima=(out/'facility/toshima-local-history-museum/index.html').read_text()
            self.assertIn('2027年1月22日',toshima)
            self.assertIn('事前申込み',toshima)
if __name__=='__main__':unittest.main()
