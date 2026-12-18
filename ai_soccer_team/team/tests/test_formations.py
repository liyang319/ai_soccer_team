from django.test import SimpleTestCase

from team.formations import (
    FORMATIONS,
    PLAYER_COUNTS,
    formations_for_count,
    get_slot_count,
    get_slots,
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
