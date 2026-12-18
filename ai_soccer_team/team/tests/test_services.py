from django.test import TestCase

from team.models import Match, Player
from team.services import (
    empty_lineup,
    lineup_references_player,
    preserve_lineup,
    sanitize_lineup,
    sanitize_match_lineup,
    scrub_player,
    validate_lineup,
)


def make_players(count):
    return [
        Player.objects.create(name=f"球员{i:02d}", number=i)
        for i in range(1, count + 1)
    ]


def make_match(players, red_count=9, red_formation="3-3-2", green_count=9, green_formation="2-3-3"):
    match = Match.objects.create(
        title="测试比赛",
        red_count=red_count,
        red_formation=red_formation,
        green_count=green_count,
        green_formation=green_formation,
    )
    match.participants.set(players)
    return match


class SanitizeLineupTests(TestCase):
    def setUp(self):
        self.players = make_players(18)
        self.counts = {"red": 9, "green": 9}
        self.formations = {"red": "3-3-2", "green": "2-3-3"}
        self.participant_ids = {player.pk for player in self.players[:17]}

    def test_removes_invalid_entries_and_deduplicates(self):
        p = self.players
        raw = {
            "red": {
                "0": p[0].pk,
                "00": p[3].pk,
                "1": p[0].pk,
                "2": 999999,
                "3": "bad",
                "4": p[17].pk,
                "9": p[1].pk,
                "x": p[1].pk,
            },
            "green": {
                "0": p[0].pk,
                "1": p[2].pk,
            },
            "blue": {"0": p[3].pk},
        }
        cleaned = sanitize_lineup(raw, self.counts, self.formations, self.participant_ids)
        self.assertEqual(cleaned["red"], {"0": p[0].pk})
        self.assertEqual(cleaned["green"], {"1": p[2].pk})
        self.assertNotIn("blue", cleaned)

    def test_non_dict_or_bad_team_values_produce_empty_lineup(self):
        self.assertEqual(
            sanitize_lineup([], self.counts, self.formations, self.participant_ids),
            empty_lineup(),
        )
        cleaned = sanitize_lineup(
            {"red": ["not-a-dict"], "green": "nope"},
            self.counts,
            self.formations,
            self.participant_ids,
        )
        self.assertEqual(cleaned, empty_lineup())

    def test_invalid_formation_drops_that_team(self):
        raw = {
            "red": {"0": self.players[0].pk},
            "green": {"0": self.players[1].pk},
        }
        cleaned = sanitize_lineup(
            raw,
            self.counts,
            {"red": "4-4-2", "green": "2-3-3"},
            self.participant_ids,
        )
        self.assertEqual(cleaned["red"], {})
        self.assertEqual(cleaned["green"], {"0": self.players[1].pk})

    def test_sanitize_match_lineup_uses_match_participants(self):
        match = make_match(self.players[:17])
        match.lineup = {
            "red": {"0": self.players[0].pk, "1": self.players[17].pk},
            "green": {"0": self.players[1].pk},
        }
        cleaned = sanitize_match_lineup(match)
        self.assertEqual(cleaned["red"], {"0": self.players[0].pk})
        self.assertEqual(cleaned["green"], {"0": self.players[1].pk})


class ValidateLineupTests(TestCase):
    def setUp(self):
        self.players = make_players(18)
        self.counts = {"red": 9, "green": 9}
        self.formations = {"red": "3-3-2", "green": "2-3-3"}
        self.participant_ids = {player.pk for player in self.players[:17]}

    def validate(self, raw):
        return validate_lineup(
            raw, self.counts, self.formations, self.participant_ids
        )

    def test_accepts_valid_lineup_and_normalizes_keys(self):
        p = self.players
        raw = {"red": {1: p[1].pk, "0": p[0].pk}, "green": {"8": p[2].pk}}
        cleaned, errors = self.validate(raw)
        self.assertEqual(errors, [])
        self.assertEqual(list(cleaned["red"].keys()), ["0", "1"])
        self.assertEqual(cleaned["red"], {"0": p[0].pk, "1": p[1].pk})
        self.assertEqual(cleaned["green"], {"8": p[2].pk})

    def test_missing_team_is_treated_as_empty(self):
        cleaned, errors = self.validate({"red": {"0": self.players[0].pk}})
        self.assertEqual(errors, [])
        self.assertEqual(cleaned["green"], {})

    def test_rejects_non_dict_and_unknown_team(self):
        _, errors = self.validate([])
        self.assertIn("阵容数据格式不正确", errors)

        _, errors = self.validate({"blue": {}})
        self.assertIn("阵容包含未知队伍", errors)

        _, errors = self.validate({"red": ["bad"], "green": {}})
        self.assertTrue(any("阵容格式不正确" in error for error in errors))

    def test_rejects_invalid_slots(self):
        p = self.players
        for raw in (
            {"red": {"9": p[0].pk}},
            {"red": {"-1": p[0].pk}},
            {"red": {"x": p[0].pk}},
            {"red": {True: p[0].pk}},
        ):
            with self.subTest(raw=raw):
                _, errors = self.validate(raw)
                self.assertTrue(any("无效的位置编号" in error for error in errors))

    def test_rejects_duplicate_slot_keys_after_normalization(self):
        p = self.players
        _, errors = self.validate({"red": {"1": p[0].pk, "01": p[1].pk}})
        self.assertTrue(any("重复的位置编号" in error for error in errors))

    def test_rejects_invalid_player_ids(self):
        for bad_id in ("3", True, 0, -1, 1.5, None):
            with self.subTest(bad_id=bad_id):
                _, errors = self.validate({"red": {"0": bad_id}})
                self.assertTrue(any("球员编号格式不正确" in error for error in errors))

    def test_rejects_duplicate_player_within_team(self):
        p = self.players
        _, errors = self.validate({"red": {"0": p[0].pk, "1": p[0].pk}})
        self.assertTrue(any("重复安排" in error for error in errors))

    def test_rejects_duplicate_player_across_teams(self):
        p = self.players
        _, errors = self.validate(
            {"red": {"0": p[0].pk}, "green": {"0": p[0].pk}}
        )
        self.assertTrue(any("不能同时出现在两队" in error for error in errors))

    def test_rejects_non_participant(self):
        _, errors = self.validate({"red": {"0": self.players[17].pk}})
        self.assertTrue(any("不在本场参赛名单中" in error for error in errors))

    def test_rejects_invalid_setup(self):
        cleaned, errors = validate_lineup(
            {"red": {"0": self.players[0].pk}},
            self.counts,
            {"red": "4-4-2", "green": "2-3-3"},
            self.participant_ids,
        )
        self.assertTrue(any("阵型或人数配置无效" in error for error in errors))
        self.assertEqual(cleaned["red"], {})


class PreserveAndScrubTests(TestCase):
    def setUp(self):
        self.players = make_players(20)

    def test_preserve_keeps_unchanged_team_and_clears_changed_team(self):
        p = self.players
        old_lineup = {
            "red": {"0": p[0].pk, "1": p[1].pk},
            "green": {"0": p[2].pk, "1": p[3].pk},
        }
        old_counts = {"red": 9, "green": 9}
        old_formations = {"red": "3-3-2", "green": "2-3-3"}
        participant_ids = {player.pk for player in self.players[:18]}

        preserved = preserve_lineup(
            old_lineup,
            old_counts,
            old_formations,
            {"red": 10, "green": 9},
            {"red": "3-4-2", "green": "2-3-3"},
            participant_ids,
        )
        self.assertEqual(preserved["red"], {})
        self.assertEqual(
            preserved["green"], {"0": p[2].pk, "1": p[3].pk}
        )

    def test_preserve_filters_removed_participants(self):
        p = self.players
        old_lineup = {
            "red": {"0": p[0].pk, "1": p[1].pk},
            "green": {"0": p[2].pk},
        }
        participant_ids = {player.pk for player in self.players if player.pk != p[1].pk}
        preserved = preserve_lineup(
            old_lineup,
            {"red": 9, "green": 9},
            {"red": "3-3-2", "green": "2-3-3"},
            {"red": 9, "green": 9},
            {"red": "3-3-2", "green": "2-3-3"},
            participant_ids,
        )
        self.assertEqual(preserved["red"], {"0": p[0].pk})
        self.assertEqual(preserved["green"], {"0": p[2].pk})

    def test_scrub_player_removes_from_participants_and_lineups(self):
        p = self.players
        first = make_match(p[:10])
        first.lineup = {
            "red": {"0": p[0].pk, "1": p[1].pk},
            "green": {"0": p[2].pk},
        }
        first.save()

        second = make_match(p[:10])
        second.lineup = {"red": {"0": p[0].pk, "1": p[4].pk}, "green": {}}
        second.save()

        stale = make_match([player for player in p[:10] if player.pk != p[0].pk])
        stale.lineup = {"red": {"0": p[0].pk, "1": p[5].pk}, "green": {}}
        stale.save()

        scrub_player(p[0])

        self.assertFalse(Player.objects.filter(pk=p[0].pk).exists())

        first.refresh_from_db()
        self.assertNotIn(p[0], first.participants.all())
        self.assertEqual(first.lineup["red"], {"1": p[1].pk})
        self.assertEqual(first.lineup["green"], {"0": p[2].pk})

        second.refresh_from_db()
        self.assertNotIn(p[0], second.participants.all())
        self.assertEqual(second.lineup["red"], {"1": p[4].pk})

        stale.refresh_from_db()
        self.assertEqual(stale.lineup["red"], {"1": p[5].pk})
        self.assertFalse(lineup_references_player(stale.lineup, p[0].pk))


class LineupReferenceTests(TestCase):
    def test_lineup_references_player_handles_bad_data(self):
        self.assertFalse(lineup_references_player(None, 1))
        self.assertFalse(lineup_references_player({"red": "bad"}, 1))
        self.assertTrue(lineup_references_player({"red": {"0": 7}}, 7))
        self.assertFalse(lineup_references_player({"red": {"0": True}}, 1))
