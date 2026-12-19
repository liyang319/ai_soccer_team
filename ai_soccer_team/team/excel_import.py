import math
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction
from openpyxl import load_workbook

from .models import Player
from .services import normalize_player_name, scrub_player

SHEET_NAME = "在册球员"
HEADER_ROW = 6
FIRST_DATA_ROW = 7
LAST_DATA_ROW = 74
IMPORT_MODES = ("append", "overwrite")
NULL_TOKENS = {"暂无", "—", "-"}

REQUIRED_HEADER_LABELS = {
    "name": "姓名",
    "number": "号码",
    "goals": "进球",
    "assists": "助攻",
    "appearances": "出场（场）",
    "note": "其他号码",
    "win_rate": "胜率",
    "wins": "胜",
    "draws": "平",
    "losses": "负",
    "points": "积分",
    "points_rank": "积分排名",
    "attendance_rate": "出勤率",
    "unbeaten_rate": "不败率",
    "goal_contributions": "参与进球",
    "goals_per_match": "场均进球",
    "assists_per_match": "场均助攻",
    "goal_contributions_per_match": "场均参与进球",
    "points_per_match": "场均积分",
    "match_points": "比赛分",
    "bonus_points": "加分",
    "friendly_points": "友谊赛分",
    "referee_count": "执裁次数",
    "yellow_cards": "黄牌",
    "red_cards": "红牌",
    "own_goals": "乌龙球",
}

PLAYER_RECORD_FIELDS = tuple(REQUIRED_HEADER_LABELS.keys())

_HEADER_MAP = {
    "姓名": "name",
    "号码": "number",
    "进球": "goals",
    "助攻": "assists",
    "出场(场)": "appearances",
    "出场": "appearances",
    "其他号码": "note",
    "备注": "note",
    "胜率": "win_rate",
    "胜": "wins",
    "平": "draws",
    "负": "losses",
    "积分": "points",
    "积分排名": "points_rank",
    "出勤率": "attendance_rate",
    "不败率": "unbeaten_rate",
    "参与进球": "goal_contributions",
    "场均进球": "goals_per_match",
    "场均助攻": "assists_per_match",
    "场均参与进球": "goal_contributions_per_match",
    "场均积分": "points_per_match",
    "比赛分": "match_points",
    "加分": "bonus_points",
    "友谊赛分": "friendly_points",
    "执裁次数": "referee_count",
    "黄牌": "yellow_cards",
    "红牌": "red_cards",
    "乌龙球": "own_goals",
}

_INTEGER_FIELDS = (
    ("number", "号码", 1, 99),
    ("goals", "进球", 0, None),
    ("assists", "助攻", 0, None),
    ("appearances", "出场（场）", 0, None),
    ("wins", "胜", 0, None),
    ("draws", "平", 0, None),
    ("losses", "负", 0, None),
    ("points", "积分", 0, None),
    ("goal_contributions", "参与进球", 0, None),
    ("match_points", "比赛分", 0, None),
    ("bonus_points", "加分", 0, None),
    ("friendly_points", "友谊赛分", 0, None),
    ("referee_count", "执裁次数", 0, None),
    ("yellow_cards", "黄牌", 0, None),
    ("red_cards", "红牌", 0, None),
    ("own_goals", "乌龙球", 0, None),
)
_RATE_FIELDS = (
    ("win_rate", "胜率"),
    ("attendance_rate", "出勤率"),
    ("unbeaten_rate", "不败率"),
)
_AVERAGE_FIELDS = (
    ("goals_per_match", "场均进球"),
    ("assists_per_match", "场均助攻"),
    ("goal_contributions_per_match", "场均参与进球"),
    ("points_per_match", "场均积分"),
)

_HEADER_SPACE_RE = re.compile(r"\s+")
_INTEGER_RE = re.compile(r"[+-]?\d+")


class RosterImportError(Exception):
    def __init__(self, errors):
        if isinstance(errors, str):
            errors = [errors]
        self.errors = list(errors)
        super().__init__("；".join(self.errors))


def _normalize_header(value):
    text = "" if value is None else str(value)
    text = _HEADER_SPACE_RE.sub("", text)
    return text.replace("（", "(").replace("）", ")")


def _cell_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _is_blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _parse_required_integer(value, label, row_number, errors, *, min_value, max_value):
    if _is_blank(value):
        errors.append(f"第 {row_number} 行「{label}」不能为空。")
        return None
    if isinstance(value, bool):
        errors.append(f"第 {row_number} 行「{label}」必须为整数。")
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            errors.append(f"第 {row_number} 行「{label}」必须为整数。")
            return None
        number = int(value)
    elif isinstance(value, str):
        text = value.strip()
        if not _INTEGER_RE.fullmatch(text):
            errors.append(f"第 {row_number} 行「{label}」必须为整数。")
            return None
        number = int(text)
    else:
        errors.append(f"第 {row_number} 行「{label}」必须为整数。")
        return None

    if number < min_value or (max_value is not None and number > max_value):
        if max_value is not None:
            errors.append(
                f"第 {row_number} 行「{label}」必须是 {min_value}–{max_value} 之间的整数。"
            )
        else:
            errors.append(
                f"第 {row_number} 行「{label}」必须是不小于 {min_value} 的整数。"
            )
        return None
    return number


def _parse_rank(value, row_number, errors):
    if _is_blank(value):
        return None
    if isinstance(value, str) and value.strip() in NULL_TOKENS:
        return None
    if isinstance(value, bool):
        errors.append(f"第 {row_number} 行「积分排名」必须为整数。")
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            errors.append(f"第 {row_number} 行「积分排名」必须为整数。")
            return None
        number = int(value)
    elif isinstance(value, str):
        text = value.strip()
        if not _INTEGER_RE.fullmatch(text):
            errors.append(f"第 {row_number} 行「积分排名」必须为整数。")
            return None
        number = int(text)
    else:
        errors.append(f"第 {row_number} 行「积分排名」必须为整数。")
        return None
    if number <= 0 or number > 9999:
        errors.append(f"第 {row_number} 行「积分排名」必须为 1–9999 之间的整数。")
        return None
    return number


def _parse_decimal(value, label, row_number, errors, *, max_value=None):
    if _is_blank(value):
        errors.append(
            f"第 {row_number} 行「{label}」不能为空（无数据请填写「暂无」）。"
        )
        return None
    if isinstance(value, bool):
        errors.append(f"第 {row_number} 行「{label}」必须为数字或「暂无」。")
        return None
    if isinstance(value, str):
        text = value.strip()
        if text in NULL_TOKENS:
            return None
        try:
            number = Decimal(text)
        except InvalidOperation:
            errors.append(f"第 {row_number} 行「{label}」必须为数字或「暂无」。")
            return None
    elif isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            errors.append(f"第 {row_number} 行「{label}」必须为有效数字。")
            return None
        number = Decimal(str(value))
    elif isinstance(value, Decimal):
        number = value
    else:
        errors.append(f"第 {row_number} 行「{label}」必须为数字或「暂无」。")
        return None

    if not number.is_finite():
        errors.append(f"第 {row_number} 行「{label}」必须为有效数字。")
        return None
    if number < 0:
        errors.append(f"第 {row_number} 行「{label}」不能为负数。")
        return None
    if max_value is not None and number > max_value:
        errors.append(f"第 {row_number} 行「{label}」必须在 0–1 之间。")
        return None
    return number.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def parse_roster_excel(file_obj):
    try:
        workbook = load_workbook(file_obj, data_only=True)
    except Exception as exc:
        raise RosterImportError(
            "无法读取 Excel 文件，请确认上传的是有效的 .xlsx 文件。"
        ) from exc

    try:
        if SHEET_NAME not in workbook.sheetnames:
            raise RosterImportError(
                f"Excel 文件中缺少「{SHEET_NAME}」工作表，请使用四表版模板。"
            )
        worksheet = workbook[SHEET_NAME]

        header_values = next(
            worksheet.iter_rows(
                min_row=HEADER_ROW, max_row=HEADER_ROW, values_only=True
            ),
            None,
        )
        if header_values is None:
            raise RosterImportError("Excel 文件缺少第 6 行表头。")

        header_columns = {}
        for column_index, raw_header in enumerate(header_values):
            field = _HEADER_MAP.get(_normalize_header(raw_header))
            if field and field not in header_columns:
                header_columns[field] = column_index

        missing = [
            label
            for field, label in REQUIRED_HEADER_LABELS.items()
            if field not in header_columns
        ]
        if missing:
            raise RosterImportError(
                f"第 6 行表头缺少必要列：{'、'.join(missing)}。"
            )

        def cell(row, field):
            index = header_columns.get(field)
            if index is None or index >= len(row):
                return None
            return row[index]

        records = []
        errors = []
        seen_names = {}

        for row_number, row in enumerate(
            worksheet.iter_rows(
                min_row=FIRST_DATA_ROW, max_row=LAST_DATA_ROW, values_only=True
            ),
            start=FIRST_DATA_ROW,
        ):
            raw_values = {
                field: cell(row, field) for field in PLAYER_RECORD_FIELDS
            }
            name = normalize_player_name(_cell_text(raw_values["name"]))
            if name in ("合计", "总计"):
                break
            if all(_is_blank(value) for value in raw_values.values()):
                continue

            row_errors = []
            if not name:
                row_errors.append(f"第 {row_number} 行「姓名」不能为空。")
            elif len(name) > 50:
                row_errors.append(
                    f"第 {row_number} 行「姓名」不能超过 50 个字符。"
                )
            elif name in seen_names:
                row_errors.append(
                    f"第 {row_number} 行球员「{name}」在文件中重复"
                    f"（首次出现在第 {seen_names[name]} 行）。"
                )
            else:
                seen_names[name] = row_number

            values = {"name": name}
            for field, label, min_value, max_value in _INTEGER_FIELDS:
                values[field] = _parse_required_integer(
                    raw_values[field],
                    label,
                    row_number,
                    row_errors,
                    min_value=min_value,
                    max_value=max_value,
                )

            values["points_rank"] = _parse_rank(
                raw_values["points_rank"], row_number, row_errors
            )

            for field, label in _RATE_FIELDS:
                values[field] = _parse_decimal(
                    raw_values[field],
                    label,
                    row_number,
                    row_errors,
                    max_value=Decimal("1"),
                )

            for field, label in _AVERAGE_FIELDS:
                values[field] = _parse_decimal(
                    raw_values[field], label, row_number, row_errors
                )

            note = _cell_text(raw_values["note"])
            if len(note) > 100:
                row_errors.append(
                    f"第 {row_number} 行「其他号码」不能超过 100 个字符。"
                )
            values["note"] = note

            if row_errors:
                errors.extend(row_errors)
                continue
            records.append(values)

        if errors:
            raise RosterImportError(errors)
        if not records:
            raise RosterImportError("第 7–74 行没有找到可导入的球员数据。")
        return records
    finally:
        workbook.close()


def _record_values(record):
    values = {"note": record.get("note") or ""}
    for field, _label, _min_value, _max_value in _INTEGER_FIELDS:
        if field == "number":
            values[field] = record.get(field)
        else:
            values[field] = record.get(field, 0)
    values["points_rank"] = record.get("points_rank")
    for field, _label in _RATE_FIELDS + _AVERAGE_FIELDS:
        values[field] = record.get(field)
    return values


@transaction.atomic
def import_roster(records, mode):
    if mode not in IMPORT_MODES:
        raise ValueError("不支持的导入方式。")

    existing = {player.name: player for player in Player.objects.all()}
    imported_names = set()
    created = 0
    updated = 0

    for record in records:
        name = normalize_player_name(record["name"])
        imported_names.add(name)
        values = _record_values(record)
        player = existing.get(name)
        if player is None:
            player = Player.objects.create(name=name, **values)
            existing[name] = player
            created += 1
        else:
            for field, value in values.items():
                setattr(player, field, value)
            player.save(update_fields=list(values.keys()) + ["updated_at"])
            updated += 1

    removed = 0
    if mode == "overwrite":
        for name, player in existing.items():
            if name not in imported_names:
                scrub_player(player)
                removed += 1

    return {
        "created": created,
        "updated": updated,
        "removed": removed,
        "processed": len(records),
    }
