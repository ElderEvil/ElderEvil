import unittest
from datetime import date, timedelta
from xml.etree import ElementTree

from analytics import DAYS, PublicCalendar, calendar, render, streaks


class AnalyticsTest(unittest.TestCase):
    def test_public_counts(self):
        parser = PublicCalendar()
        parser.feed("""
           <td data-date="2026-01-01" id="a"></td>
           <td data-date="2026-01-02" id="b"></td>
           <td data-date="2026-01-03" id="c"></td>
           <tool-tip for="c">23 contributions on January 3rd.</tool-tip>
           <tool-tip for="b">1 contribution on January 2nd.</tool-tip>
           <tool-tip for="a">No contributions on January 1st.</tool-tip>
        """)
        self.assertEqual(
            [parser.counts[date(2026, 1, i)] for i in range(1, 4)], [0, 1, 23]
        )

    def test_streaks(self):
        self.assertEqual(streaks([2, 4, 0, 3, 0]), (1, 2))
        self.assertEqual(streaks([4, 0, 0]), (0, 1))
        self.assertEqual(streaks([1, 1, 1]), (3, 3))
        self.assertEqual(streaks([0, 0]), (0, 0))

    def test_missing_calendar_never_replaces_a_snapshot(self):
        with self.assertRaises(KeyError):
            calendar({}, date.today())

    def test_annual_window_and_all_variants(self):
        today = date(2026, 1, 1)
        days = {today - timedelta(days=i): 1 for i in range(372)}
        data = {
            "totalCommitContributions": 30,
            "totalIssueContributions": 20,
            "totalPullRequestContributions": 15,
            "totalPullRequestReviewContributions": 0,
        }
        dates, values = calendar(days, today)
        self.assertEqual(len(values), DAYS)
        self.assertEqual(dates[-1], today)
        for theme in ("lime", "violet"):
            for light in (True, False):
                for compact in (True, False):
                    svg = render(
                        dates, values, data, theme=theme, light=light, compact=compact
                    )
                    self.assertIn("365 contributions", svg)
                    self.assertTrue(ElementTree.fromstring(svg).tag.endswith("svg"))
