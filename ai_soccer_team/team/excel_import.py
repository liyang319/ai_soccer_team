import re

from django.db import transaction
from openpyxl import load_workbook

from .models import Player
from .services import normalize_player_name, scrub_player

SHEET_NAME = "在册球员"
HEADER_ROW = 6
FIRST_DATA_ROW = 7
LAST_DATA_ROW = 74
IMPORT_MODES = ("append", "overwrite")

REQUIRED_HEADER_LABELS = {
    "name": "姓名",
    "number": "号码",
    "goals": "进球",
    "assists": "助攻",
    "appearances": "出场（场）",
}

_HEADER_MAP = {
    "姓名": "name",
    "号码": "number",
    "进球": "goals",
    "助攻": "assists",
    "出场(场)": "appearances",
    "出场": "appearances",
    "其他号码": "note",
    "备注": "note",
}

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


def _parse_integer(
    value, label, row_number, errors, *, min_value=0, max_value=None, required=False
):
    if _is_blank(value):
        if required:
            errors.append(f"第 {row_number} 行「{label}」不能为空。")
            return None
        return 0

    if isinstance(value, bool):
        errors.append(f"第 {row_number} 行「{label}」必须为整数。")
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not value.is_integer():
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
            errors.append(f"第 {row_number} 行「{label}」必须是不小于 {min_value} 的整数。")
        return None
    return number


def parse_roster_excel(file_obj):
    try:
        workbook = load_workbook(file_obj, data_only=True)
    except Exception as exc:
        raise RosterImportError(
            "无法读取 Excel 文件，请确认上传的是有效的 .xlsx 文件。"
        ) from exc

    try:
        worksheet = (
            workbook[SHEET_NAME] if SHEET_NAME in workbook.sheetnames else workbook.active
        )
        if worksheet is None:
            raise RosterImportError("Excel 文件中没有可读取的工作表。")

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

        note_index = header_columns.get("note")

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
            raw_name = cell(row, "name")
            raw_number = cell(row, "number")
            raw_goals = cell(row, "goals")
            raw_assists = cell(row, "assists")
            raw_appearances = cell(row, "appearances")
            raw_note = cell(row, "note") if note_index is not None else None

            name = normalize_player_name(_cell_text(raw_name))
            if name in ("合计", "总计"):
                break
            if all(
                _is_blank(value)
                for value in (
                    raw_name,
                    raw_number,
                    raw_goals,
                    raw_assists,
                    raw_appearances,
                    raw_note,
                )
            ):
                continue

            row_errors = []
            if not name:
                row_errors.append(f"第 {row_number} 行「姓名」不能为空。")
            elif len(name) > 50:
                row_errors.append(f"第 {row_number} 行「姓名」不能超过 50 个字符。")
            elif name in seen_names:
                row_errors.append(
                    f"第 {row_number} 行球员「{name}」在文件中重复"
                    f"（首次出现在第 {seen_names[name]} 行）。"
                )
            else:
                seen_names[name] = row_number

            number = _parse_integer(
                raw_number,
                "号码",
                row_number,
                row_errors,
                min_value=1,
                max_value=99,
                required=True,
            )
            goals = _parse_integer(raw_goals, "进球", row_number, row_errors)
            assists = _parse_integer(raw_assists, "助攻", row_number, row_errors)
            appearances = _parse_integer(
                raw_appearances, "出场（场）", row_number, row_errors
            )

            note = None
            if note_index is not None:
                note = _cell_text(raw_note)
                if len(note) > 100:
                    row_errors.append(
                        f"第 {row_number} 行「其他号码」不能超过 100 个字符。"
                    )

            if row_errors:
                errors.extend(row_errors)
                continue

            records.append(
                {
                    "name": name,
                    "number": number,
                    "goals": goals,
                    "assists": assists,
                    "appearances": appearances,
                    "note": note,
                }
            )

        if errors:
            raise RosterImportError(errors)
        if not records:
            raise RosterImportError("第 7–74 行没有找到可导入的球员数据。")
        return records
    finally:
        workbook.close()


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
        player = existing.get(name)
        if player is None:
            player = Player.objects.create(
                name=name,
                number=record["number"],
                goals=record["goals"],
                assists=record["assists"],
                appearances=record["appearances"],
                note=record.get("note") or "",
            )
            existing[name] = player
            created += 1
        else:
            player.number = record["number"]
            player.goals = record["goals"]
            player.assists = record["assists"]
            player.appearances = record["appearances"]
            if record.get("note") is not None:
                player.note = record["note"]
            player.save(
                update_fields=[
                    "number",
                    "goals",
                    "assists",
                    "appearances",
                    "note",
                    "updated_at",
                ]
            )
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
