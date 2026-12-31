"""Calendar regressions for the newly verified Tokyo museums."""
import unittest
from datetime import date
import prepare_site

class MuseumCalendarTests(unittest.TestCase):
    def test_january_seiko_and_yokosuka_schedule(self):
        rows = {f["facility_id"]: f for f in prepare_site.facility_data()}
        for ident, day, expected in [('seiko-museum-ginza', '2027-01-04', False), ('seiko-museum-ginza', '2027-01-05', True), ('seiko-museum-ginza', '2027-01-11', False), ('seiko-museum-ginza', '2027-01-19', True), ('yokosuka-natural-cultural-museum', '2027-01-03', False), ('yokosuka-natural-cultural-museum', '2027-01-04', False), ('yokosuka-natural-cultural-museum', '2027-01-05', True), ('yokosuka-natural-cultural-museum', '2027-01-11', True), ('yokosuka-natural-cultural-museum', '2027-01-12', False), ('yokosuka-natural-cultural-museum', '2027-01-18', False), ('yokosuka-natural-cultural-museum', '2027-01-25', False)]:
            self.assertEqual(prepare_site.open_on(rows[ident], date.fromisoformat(day)), expected, ident + day)
        self.assertFalse(prepare_site.open_on(rows["seiko-museum-ginza"], date(2027,2,2)))

    def test_gas_year_end_closure_and_confirmed_reopening(self):
        facility = next(f for f in prepare_site.facility_data() if f['facility_id'] == 'kodaira-gas-museum')
        for day, expected in [('2026-12-25', True), ('2026-12-26', False), ('2027-01-04', False), ('2027-01-05', True), ('2027-01-06', False)]:
            self.assertEqual(prepare_site.open_on(facility, date.fromisoformat(day)), expected, day)

    @classmethod
    def setUpClass(cls):
        cls.facilities = {f['facility_id']: f for f in prepare_site.facility_data()}

    def test_monday_holiday_and_next_weekday(self):
        for ident in ['tokyo-fire-museum', 'banknote-postage-museum']:
            f = self.facilities[ident]
            for day, expected in [('2026-10-12', True), ('2026-10-13', False), ('2026-10-14', True), ('2026-10-19', False), ('2026-05-04', True), ('2026-05-05', True), ('2026-05-06', True), ('2026-05-07', False), ('2026-12-29', False), ('2027-01-03', False)]:
                with self.subTest(facility=ident, day=day):
                    self.assertEqual(prepare_site.open_on(f, date.fromisoformat(day)), expected)

    def test_police_museum_closes_next_day_even_during_holidays(self):
        f = self.facilities['police-museum']
        self.assertTrue(prepare_site.open_on(f, date(2026, 5, 4)))
        self.assertFalse(prepare_site.open_on(f, date(2026, 5, 5)))
        self.assertTrue(prepare_site.open_on(f, date(2026, 5, 6)))
        self.assertIn('西五反田', f['address'])
        self.assertFalse(prepare_site.open_on(f, date(2027, 1, 4)))

    def test_fire_museum_commemorative_monday_is_open(self):
        self.assertTrue(prepare_site.open_on(self.facilities['tokyo-fire-museum'], date(2029, 10, 1)))

    def test_hasseiden_full_year_end_closure(self):
        f = self.facilities['yokohama-hasseiden-museum']
        for day, expected in [('2026-12-27', True), ('2026-12-28', False), ('2027-01-04', False), ('2027-01-05', True), ('2026-10-21', False), ('2026-10-24', True)]:
            with self.subTest(day=day):
                self.assertEqual(prepare_site.open_on(f, date.fromisoformat(day)), expected)

    def test_december_new_museums_respect_special_openings_and_closures(self):
        cases = {
            'ad-museum-tokyo': [('2026-12-08', True), ('2026-12-13', False), ('2026-12-25', True), ('2026-12-26', False)],
            'seiko-museum-ginza': [('2026-12-07', False), ('2026-12-27', True), ('2026-12-28', False)],
            'intermediatheque': [('2026-12-14', False), ('2026-12-21', True), ('2026-12-28', True), ('2026-12-29', True), ('2026-12-30', False)],
            'yokosuka-natural-cultural-museum': [('2026-12-07', False), ('2026-12-08', True), ('2026-12-29', False)],
            'nodai-food-agriculture-museum': [('2026-12-20', True), ('2026-12-21', False), ('2026-12-26', False)],
        }
        for ident, days in cases.items():
            f = self.facilities[ident]
            for day, expected in days:
                with self.subTest(facility=ident, day=day):
                    self.assertEqual(prepare_site.open_on(f, date.fromisoformat(day)), expected)
            self.assertEqual(prepare_site.open_on(f, date(2027, 1, 5)), ident in {"seiko-museum-ginza", "yokosuka-natural-cultural-museum"})
            self.assertTrue(prepare_site.approved(f))

if __name__ == '__main__':
    unittest.main()
