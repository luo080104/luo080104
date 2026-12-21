"""Offline cases for the public profile. Run python -m unittest discover -s scripts."""

import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import generate_stats as stats


class ProfileChecks(unittest.TestCase):
    def test_public_pagination_and_stars(self):
        profile = {
            "name": stats.USER,
            "private": False,
            "fork": False,
            "stargazers_count": 1,
        }
        repo = dict(profile, name="sample", stargazers_count=5)
        fork = dict(repo, name="forked", fork=True, stargazers_count=80)
        hidden = dict(repo, name="internal", private=True, stargazers_count=320)
        first = [dict(fork, name=f"fork-{i}") for i in range(98)] + [hidden, profile]
        replies = [
            {"public_repos": 100, "followers": 6},
            first,
            [repo],
            {"Python": 21, "HTML": 1_800_000},
        ]
        with (
            patch.object(stats, "gh_get", side_effect=replies) as get,
            patch.object(stats, "year_commits", return_value=0),
        ):
            metrics = stats.collect_metrics()
        self.assertIn("page=2", get.call_args_list[2].args[0])
        self.assertEqual(get.call_args.args[0], f"/repos/{stats.USER}/sample/languages")
        self.assertEqual(metrics["stars"], 6)
        self.assertEqual(metrics["original_repos"], 2)
        self.assertEqual(metrics["public_repos"], 100)
        self.assertEqual(metrics["languages"], [("HTML", 1_800_000), ("Python", 21)])

    def test_only_explicit_commit_contributions(self):
        counts = {"totalCommitContributions": 13, "restrictedContributionsCount": 50}
        data = {"data": {"user": {"contributionsCollection": counts}}}
        with patch.object(stats, "gh_graphql", return_value=data):
            self.assertEqual(stats.year_commits(), 13)

    def test_unavailable_is_different_from_zero(self):
        for result in [
            None,
            {"errors": ["unavailable"]},
            {"data": {"user": None}},
            OSError(),
        ]:
            with (
                self.subTest(result=result),
                patch.object(stats, "gh_graphql", side_effect=[result]),
            ):
                self.assertIsNone(stats.year_commits())

    def test_long_tail_is_counted(self):
        all_languages = [(f"L{i}", i) for i in range(9, 0, -1)]
        rows = stats.language_rows(all_languages)
        self.assertEqual(rows[-1], ("Other", 10))
        self.assertEqual(sum(size for _, size in rows), 45)
        self.assertEqual(len(rows), 6)

    def test_empty_and_escaped_cards(self):
        for dark in (True, False):
            empty = stats.render_langs_svg({"languages": []}, dark)
            self.assertIn("No language data", empty)
            self.assertNotIn("Python", empty)
            sample = stats.render_langs_svg(
                {"languages": [("A&B", 5000), ("C<>", 1)]}, dark
            )
            tree = ET.fromstring(sample)
            labels = "".join(tree.itertext())
            self.assertIn("A&B", labels)
            self.assertIn("C<>", labels)
            self.assertIn("<0.1%", labels)
            self.assertGreater(len(ET.fromstring(empty)), 1)

    def test_commit_card_zero_and_unavailable(self):
        for value, expected in [(None, "—"), (0, "0"), (1002, "1,002")]:
            metrics = {
                "public_repos": 4,
                "original_repos": 2,
                "stars": 5,
                "followers": 3,
                "commits": value,
            }
            tree = ET.fromstring(stats.render_stats_svg(metrics, dark=True))
            self.assertIn(expected, list(tree.itertext()))


if __name__ == "__main__":
    unittest.main()
