TEAM_KEYS = ("red", "green")
TEAM_NAMES = {"red": "红队", "green": "绿队"}
PLAYER_COUNTS = (9, 10, 11, 12, 13)
DEFAULT_COUNTS = {"red": 11, "green": 11}
DEFAULT_FORMATIONS = {"red": "4-4-2", "green": "4-3-3"}

# 门将单独占 1 人，元组中每项是一条外场线的人数，总和应为 人数 - 1。
FORMATIONS = {
    9: {
        "3-3-2": (3, 3, 2),
        "2-3-3": (2, 3, 3),
        "4-3-1": (4, 3, 1),
        "3-2-2-1": (3, 2, 2, 1),
    },
    10: {
        "3-4-2": (3, 4, 2),
        "4-3-2": (4, 3, 2),
        "4-2-3": (4, 2, 3),
        "3-3-3": (3, 3, 3),
        "4-3-1-1": (4, 3, 1, 1),
    },
    11: {
        "4-4-2": (4, 4, 2),
        "4-3-3": (4, 3, 3),
        "3-4-3": (3, 4, 3),
        "4-2-3-1": (4, 2, 3, 1),
        "3-5-2": (3, 5, 2),
        "5-3-2": (5, 3, 2),
        "4-5-1": (4, 5, 1),
    },
    12: {
        "4-4-3": (4, 4, 3),
        "4-3-4": (4, 3, 4),
        "3-5-3": (3, 5, 3),
        "3-4-3-1": (3, 4, 3, 1),
        "4-2-3-2": (4, 2, 3, 2),
    },
    13: {
        "4-4-4": (4, 4, 4),
        "4-3-5": (4, 3, 5),
        "3-5-4": (3, 5, 4),
        "4-4-3-1": (4, 4, 3, 1),
        "4-2-4-2": (4, 2, 4, 2),
        "4-3-3-2": (4, 3, 3, 2),
    },
}

_LINE_LABELS = {
    1: ["前锋"],
    2: ["后卫", "前锋"],
    3: ["后卫", "中场", "前锋"],
    4: ["后卫", "后腰", "前腰", "前锋"],
}

_RED_GOALKEEPER_X = 7.0
_RED_FIRST_LINE_X = 16.0
_RED_LAST_LINE_X = 42.0


def is_valid_formation(count, formation):
    if isinstance(count, bool) or not isinstance(formation, str):
        return False
    try:
        count = int(count)
    except (TypeError, ValueError):
        return False
    return formation in FORMATIONS.get(count, {})


def get_slot_count(count, formation):
    if not is_valid_formation(count, formation):
        return 0
    return 1 + sum(FORMATIONS[int(count)][formation])


def formations_for_count(count):
    if isinstance(count, bool):
        return []
    try:
        return list(FORMATIONS[int(count)])
    except (KeyError, TypeError, ValueError):
        return []


def line_labels(num_lines):
    if num_lines in _LINE_LABELS:
        return _LINE_LABELS[num_lines]
    if num_lines <= 0:
        return []
    return ["后卫"] + ["中场"] * (num_lines - 2) + ["前锋"]


def _outfield_line_x(num_lines):
    if num_lines == 1:
        return [_RED_LAST_LINE_X - 13.0]
    step = (_RED_LAST_LINE_X - _RED_FIRST_LINE_X) / (num_lines - 1)
    return [round(_RED_FIRST_LINE_X + step * i, 2) for i in range(num_lines)]


def _red_slots(count, formation):
    lines = FORMATIONS[count][formation]
    labels = line_labels(len(lines))
    slots = [{"index": 0, "x": _RED_GOALKEEPER_X, "y": 50.0, "label": "门将"}]
    index = 1
    for line_index, (size, x) in enumerate(zip(lines, _outfield_line_x(len(lines)))):
        for position in range(size):
            slots.append(
                {
                    "index": index,
                    "x": round(x, 2),
                    "y": round((position + 1) / (size + 1) * 100, 2),
                    "label": labels[line_index],
                }
            )
            index += 1
    return slots


def get_slots(count, formation, team):
    if team not in TEAM_KEYS or not is_valid_formation(count, formation):
        return []
    slots = _red_slots(count, formation)
    if team == "green":
        for slot in slots:
            slot["x"] = round(100.0 - slot["x"], 2)
    return slots
