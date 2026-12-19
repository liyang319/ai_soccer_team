from django.test import SimpleTestCase

from team.formations import (
    FORMATIONS,
    FREE_FORMATION,
    FREE_POSITION_BOUNDS,
    FREE_SLOT_LABEL,
    PLAYER_COUNTS,
    default_free_coordinates,
    formation_label,
    formations_for_count,
    get_slot_count,
    get_slots,
    is_free_formation,
    is_valid_formation,
)


class FormationConfigTests(SimpleTestCase):
    def test_counts_cover_9_to_13(self):
        self.assertEqual(tuple(FORMATIONS.keys()), PLAYER_COUNTS)

    def test_every_formation_has_exactly_count_slots(self):
        for count, formations in FORMATIONS.items():
            for name, lines in formations.items():
                with self.subTest(count=count, formation=name):
                    self.assertEqual(1 + sum(lines), count)
                    self.assertEqual(get_slot_count(count, name), count)
                    self.assertGreaterEqual(min(lines), 1)
                    self.assertLessEqual(max(lines), 5)

                    slots = get_slots(count, name, "red")
                    self.assertEqual(len(slots), count)
                    self.assertEqual(
                        [slot["index"] for slot in slots], list(range(count))
                    )
                    self.assertEqual(slots[0]["label"], "门将")
                    self.assertEqual(slots[0]["y"], 50.0)

    def test_coordinates_stay_in_each_half_and_mirror(self):
        for count, formations in FORMATIONS.items():
            for name in formations:
                with self.subTest(count=count, formation=name):
                    red_slots = get_slots(count, name, "red")
                    green_slots = get_slots(count, name, "green")
                    self.assertEqual(len(red_slots), count)
                    for red, green in zip(red_slots, green_slots):
                        self.assertEqual(red["index"], green["index"])
                        self.assertEqual(red["y"], green["y"])
                        self.assertEqual(red["label"], green["label"])
                        self.assertGreater(red["x"], 0)
                        self.assertLess(red["x"], 50)
                        self.assertGreater(green["x"], 50)
                        self.assertLess(green["x"], 100)
                        self.assertAlmostEqual(red["x"] + green["x"], 100.0, places=1)
                        self.assertGreater(red["y"], 0)
                        self.assertLess(red["y"], 100)

    def test_line_labels_for_four_outfield_lines(self):
        slots = get_slots(11, "4-2-3-1", "red")
        counts = {}
        for slot in slots:
            counts[slot["label"]] = counts.get(slot["label"], 0) + 1
        self.assertEqual(
            counts, {"门将": 1, "后卫": 4, "后腰": 2, "前腰": 3, "前锋": 1}
        )

    def test_13_player_formations_fit_within_safe_bounds(self):
        for name in FORMATIONS[13]:
            with self.subTest(formation=name):
                red_slots = get_slots(13, name, "red")
                green_slots = get_slots(13, name, "green")
                self.assertEqual(len(red_slots), 13)
                self.assertLessEqual(max(slot["x"] for slot in red_slots), 42.0)
                self.assertGreaterEqual(min(slot["x"] for slot in green_slots), 58.0)
                self.assertGreaterEqual(min(slot["y"] for slot in red_slots[1:]), 16.6)
                self.assertLessEqual(max(slot["y"] for slot in red_slots[1:]), 83.4)

    def test_invalid_formation_inputs(self):
        self.assertTrue(is_valid_formation(11, "4-4-2"))
        self.assertFalse(is_valid_formation(9, "4-4-2"))
        self.assertFalse(is_valid_formation(8, "3-3-2"))
        self.assertFalse(is_valid_formation(None, "4-4-2"))
        self.assertFalse(is_valid_formation(True, "4-4-2"))
        self.assertFalse(is_valid_formation(11, None))
        self.assertFalse(is_valid_formation(11, ["4-4-2"]))
        self.assertEqual(get_slot_count(9, "4-4-2"), 0)
        self.assertEqual(get_slots(9, "4-4-2", "red"), [])
        self.assertEqual(get_slots(11, "4-4-2", "blue"), [])
        self.assertEqual(formations_for_count(8), [])
        self.assertEqual(formations_for_count(11), list(FORMATIONS[11]))

    def test_12_player_new_formations(self):
        expected = {
            "5-4-2": {"门将": 1, "后卫": 5, "中场": 4, "前锋": 2},
            "5-5-1": {"门将": 1, "后卫": 5, "中场": 5, "前锋": 1},
            "5-2-3-1": {"门将": 1, "后卫": 5, "后腰": 2, "前腰": 3, "前锋": 1},
        }
        for name, label_counts in expected.items():
            with self.subTest(formation=name):
                self.assertIn(name, FORMATIONS[12])
                self.assertEqual(get_slot_count(12, name), 12)
                slots = get_slots(12, name, "red")
                self.assertEqual(len(slots), 12)
                self.assertEqual([slot["index"] for slot in slots], list(range(12)))
                counts = {}
                for slot in slots:
                    counts[slot["label"]] = counts.get(slot["label"], 0) + 1
                self.assertEqual(counts, label_counts)

    def test_free_formation_helpers(self):
        for count in PLAYER_COUNTS:
            with self.subTest(count=count):
                self.assertTrue(is_valid_formation(count, FREE_FORMATION))
                self.assertEqual(get_slot_count(count, FREE_FORMATION), count)
                self.assertEqual(get_slots(count, FREE_FORMATION, "red"), [])
                self.assertIn(
                    FREE_FORMATION,
                    formations_for_count(count, include_free=True),
                )
                self.assertNotIn(FREE_FORMATION, formations_for_count(count))

        self.assertFalse(is_valid_formation(8, FREE_FORMATION))
        self.assertFalse(is_valid_formation(True, FREE_FORMATION))
        self.assertEqual(formation_label(FREE_FORMATION), "自由模式")
        self.assertEqual(formation_label("5-4-2"), "5-4-2")
        self.assertTrue(is_free_formation(FREE_FORMATION))
        self.assertFalse(is_free_formation("5-4-2"))

    def test_default_free_coordinates_stay_within_bounds(self):
        for count in PLAYER_COUNTS:
            for team in ("red", "green"):
                with self.subTest(count=count, team=team):
                    bounds = FREE_POSITION_BOUNDS[team]
                    slots = default_free_coordinates(count, team)
                    self.assertEqual(len(slots), count)
                    self.assertEqual(
                        [slot["index"] for slot in slots], list(range(count))
                    )
                    for slot in slots:
                        self.assertEqual(slot["label"], FREE_SLOT_LABEL)
                        self.assertGreaterEqual(slot["x"], bounds["x_min"])
                        self.assertLessEqual(slot["x"], bounds["x_max"])
                        self.assertGreaterEqual(slot["y"], bounds["y_min"])
                        self.assertLessEqual(slot["y"], bounds["y_max"])
        self.assertEqual(default_free_coordinates(9, "blue"), [])
        self.assertEqual(default_free_coordinates(True, "red"), [])
