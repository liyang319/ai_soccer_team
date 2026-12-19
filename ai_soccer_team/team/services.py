import math
import re

from django.db import transaction

from .formations import (
    FREE_FORMATION,
    FREE_POSITION_BOUNDS,
    TEAM_KEYS,
    TEAM_NAMES,
    default_free_coordinates,
    get_slot_count,
    is_valid_formation,
)
from .models import Match

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_player_name(value):
    return _WHITESPACE_RE.sub(" ", str(value or "").strip())


def empty_lineup():
    return {team: {} for team in TEAM_KEYS}


def empty_free_positions():
    return {team: {} for team in TEAM_KEYS}


def match_counts(match):
    return {"red": match.red_count, "green": match.green_count}


def match_formations(match):
    return {"red": match.red_formation, "green": match.green_formation}


def _parse_slot_key(key, slot_count):
    if isinstance(key, bool):
        return None
    if isinstance(key, int):
        index = key
    elif isinstance(key, str) and key.isdigit():
        index = int(key)
    else:
        return None
    return index if 0 <= index < slot_count else None


def _valid_player_id(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def sanitize_lineup(raw, counts, formations, participant_ids):
    cleaned = empty_lineup()
    if not isinstance(raw, dict):
        return cleaned

    participant_ids = set(participant_ids)
    used_players = set()

    for team in TEAM_KEYS:
        team_raw = raw.get(team)
        slot_count = get_slot_count(counts.get(team), formations.get(team))
        if not isinstance(team_raw, dict) or slot_count <= 0:
            continue

        parsed = []
        for key, player_id in team_raw.items():
            slot = _parse_slot_key(key, slot_count)
            if slot is None or not _valid_player_id(player_id):
                continue
            parsed.append((slot, player_id))

        seen_slots = set()
        for slot, player_id in sorted(parsed, key=lambda item: item[0]):
            if slot in seen_slots:
                continue
            seen_slots.add(slot)
            if player_id in participant_ids and player_id not in used_players:
                cleaned[team][str(slot)] = player_id
                used_players.add(player_id)

    return cleaned


def sanitize_match_lineup(match, raw=None, participant_ids=None):
    if raw is None:
        raw = match.lineup
    if participant_ids is None:
        participant_ids = set(match.participants.values_list("id", flat=True))
    return sanitize_lineup(
        raw, match_counts(match), match_formations(match), participant_ids
    )


def validate_lineup(raw, counts, formations, participant_ids):
    errors = []
    cleaned = empty_lineup()

    if not isinstance(raw, dict):
        return cleaned, ["阵容数据格式不正确"]

    if any(key not in TEAM_KEYS for key in raw):
        errors.append("阵容包含未知队伍")

    participant_ids = set(participant_ids)
    used_players = set()

    for team in TEAM_KEYS:
        team_name = TEAM_NAMES[team]
        count = counts.get(team)
        formation = formations.get(team)
        if not is_valid_formation(count, formation):
            errors.append(f"{team_name}的阵型或人数配置无效")
            continue

        slot_count = get_slot_count(count, formation)
        team_raw = raw.get(team, {})
        if not isinstance(team_raw, dict):
            errors.append(f"{team_name}的阵容格式不正确")
            continue

        parsed = []
        seen_slots = set()
        for key, player_id in team_raw.items():
            slot = _parse_slot_key(key, slot_count)
            if slot is None:
                errors.append(f"{team_name}包含无效的位置编号")
                continue
            if slot in seen_slots:
                errors.append(f"{team_name}包含重复的位置编号")
                continue
            seen_slots.add(slot)
            if not _valid_player_id(player_id):
                errors.append(f"{team_name}的球员编号格式不正确")
                continue
            parsed.append((slot, player_id))

        team_players = set()
        for slot, player_id in sorted(parsed, key=lambda item: item[0]):
            if player_id in team_players:
                errors.append(f"{team_name}中有球员被重复安排")
                continue
            if player_id in used_players:
                errors.append(f"球员 {player_id} 不能同时出现在两队")
                continue
            if player_id not in participant_ids:
                errors.append(f"球员 {player_id} 不在本场参赛名单中")
                continue
            team_players.add(player_id)
            used_players.add(player_id)
            cleaned[team][str(slot)] = player_id

    return cleaned, errors


def validate_match_lineup(match, raw, formations=None):
    participant_ids = set(match.participants.values_list("id", flat=True))
    effective_formations = (
        match_formations(match) if formations is None else formations
    )
    return validate_lineup(
        raw, match_counts(match), effective_formations, participant_ids
    )


def _parse_coordinate(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def sanitize_free_positions(raw, lineup, counts, formations, fill_defaults=True):
    cleaned = empty_free_positions()
    raw = raw if isinstance(raw, dict) else {}

    for team in TEAM_KEYS:
        if formations.get(team) != FREE_FORMATION:
            continue
        try:
            count = int(counts.get(team))
        except (TypeError, ValueError):
            continue
        bounds = FREE_POSITION_BOUNDS[team]
        team_raw = raw.get(team)
        if not isinstance(team_raw, dict):
            team_raw = {}
        defaults = {}
        if fill_defaults:
            defaults = {
                str(slot["index"]): {"x": slot["x"], "y": slot["y"]}
                for slot in default_free_coordinates(count, team)
            }

        for slot_key in lineup.get(team, {}):
            slot_index = _parse_slot_key(slot_key, count)
            if slot_index is None:
                continue
            value = team_raw.get(str(slot_index), team_raw.get(slot_index))
            x = _parse_coordinate(value.get("x")) if isinstance(value, dict) else None
            y = _parse_coordinate(value.get("y")) if isinstance(value, dict) else None
            key = str(slot_index)
            if x is None or y is None:
                if key in defaults:
                    cleaned[team][key] = dict(defaults[key])
                continue
            x = min(max(x, bounds["x_min"]), bounds["x_max"])
            y = min(max(y, bounds["y_min"]), bounds["y_max"])
            cleaned[team][key] = {"x": round(x, 2), "y": round(y, 2)}

    return cleaned


def validate_free_positions(raw_positions, lineup, counts, formations):
    cleaned = empty_free_positions()
    errors = []
    free_teams = [team for team in TEAM_KEYS if formations.get(team) == FREE_FORMATION]
    if not free_teams:
        return cleaned, errors

    if raw_positions is None:
        raw_positions = {}
    if not isinstance(raw_positions, dict):
        return cleaned, ["自由站位数据格式不正确。"]
    if any(team not in TEAM_KEYS for team in raw_positions):
        errors.append("自由站位数据包含未知队伍。")

    for team in TEAM_KEYS:
        if formations.get(team) != FREE_FORMATION:
            continue
        occupied = sorted(int(key) for key in lineup.get(team, {}))
        if not occupied:
            continue
        team_name = TEAM_NAMES[team]
        bounds = FREE_POSITION_BOUNDS[team]
        team_raw = raw_positions.get(team, {})
        if not isinstance(team_raw, dict):
            errors.append(f"{team_name}的自由站位数据格式不正确。")
            continue

        missing = False
        invalid = False
        out_of_range = False
        for slot_index in occupied:
            value = team_raw.get(str(slot_index), team_raw.get(slot_index))
            if value is None:
                missing = True
                continue
            if not isinstance(value, dict):
                invalid = True
                continue
            x = _parse_coordinate(value.get("x"))
            y = _parse_coordinate(value.get("y"))
            if x is None or y is None:
                invalid = True
                continue
            if not (
                bounds["x_min"] <= x <= bounds["x_max"]
                and bounds["y_min"] <= y <= bounds["y_max"]
            ):
                out_of_range = True
                continue
            cleaned[team][str(slot_index)] = {"x": round(x, 2), "y": round(y, 2)}

        if missing:
            errors.append(f"{team_name}有球员缺少自由站位坐标。")
        if invalid:
            errors.append(f"{team_name}的自由站位坐标格式不正确。")
        if out_of_range:
            errors.append(f"{team_name}的自由站位坐标超出允许范围。")

    return cleaned, errors


def preserve_free_positions(
    old_positions,
    old_counts,
    old_formations,
    new_counts,
    new_formations,
    preserved_lineup,
):
    base = sanitize_free_positions(
        old_positions,
        preserved_lineup,
        old_counts,
        old_formations,
        fill_defaults=False,
    )
    preserved = empty_free_positions()
    for team in TEAM_KEYS:
        try:
            same_count = int(old_counts.get(team)) == int(new_counts.get(team))
        except (TypeError, ValueError):
            same_count = False
        same_formation = old_formations.get(team) == new_formations.get(team)
        if (
            same_count
            and same_formation
            and new_formations.get(team) == FREE_FORMATION
        ):
            preserved[team] = base[team]
    return preserved


def preserve_lineup(
    old_lineup,
    old_counts,
    old_formations,
    new_counts,
    new_formations,
    participant_ids,
):
    old_safe = sanitize_lineup(
        old_lineup, old_counts, old_formations, participant_ids
    )
    preserved = empty_lineup()
    for team in TEAM_KEYS:
        try:
            same_count = int(old_counts.get(team)) == int(new_counts.get(team))
        except (TypeError, ValueError):
            same_count = False
        same_formation = old_formations.get(team) == new_formations.get(team)
        if same_count and same_formation:
            preserved[team] = old_safe[team]
    return preserved


def lineup_references_player(raw, player_id):
    if not isinstance(raw, dict):
        return False
    for team in TEAM_KEYS:
        team_raw = raw.get(team)
        if not isinstance(team_raw, dict):
            continue
        for value in team_raw.values():
            if _valid_player_id(value) and value == player_id:
                return True
    return False


@transaction.atomic
def scrub_player(player):
    related_matches = list(Match.objects.filter(participants=player))
    related_ids = {match.pk for match in related_matches}
    for match in related_matches:
        match.participants.remove(player)

    for match in Match.objects.all():
        if match.pk not in related_ids and not lineup_references_player(
            match.lineup, player.pk
        ):
            continue
        participant_ids = set(match.participants.values_list("id", flat=True))
        cleaned = sanitize_match_lineup(match, participant_ids=participant_ids)
        cleaned_free = sanitize_free_positions(
            match.free_positions,
            cleaned,
            match_counts(match),
            match_formations(match),
            fill_defaults=False,
        )
        if cleaned != match.lineup or cleaned_free != match.free_positions:
            match.lineup = cleaned
            match.free_positions = cleaned_free
            match.save(update_fields=["lineup", "free_positions", "updated_at"])

    player.delete()
