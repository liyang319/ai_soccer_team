from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from openpyxl import Workbook

from team.excel_import import RosterImportError, import_roster, parse_roster_excel
from team.models import Match, Player

SAMPLE_PATH = (
    Path(settings.BASE_DIR) / "team" / "柏林FC-2026赛季球员数据（四表版）.xlsx"
)
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DEFAULT_HEADERS = {
    2: "姓名",
    3: "号码",
    4: "进球",
    5: "助攻",
    6: "出场（场）",
    7: "其他号码",
    8: "胜率",
    9: "胜",
    10: "平",
    11: "负",
    12: "积分",
    13: "积分排名",
    14: "出勤率",
    15: "不败率",
    16: "参与进球",
    17: "场均进球",
    18: "场均助攻",
    19: "场均参与进球",
    20: "场均积分",
    21: "比赛分",
    22: "加分",
    23: "友谊赛分",
    24: "执裁次数",
    25: "黄牌",
    26: "红牌",
    27: "乌龙球",
}
EXTENDED_DEFAULTS = {
    8: 0,
    9: 0,
    10: 0,
    11: 0,
    12: 0,
    13: None,
    14: 0,
    15: 0,
    16: 0,
    17: 0,
    18: 0,
    19: 0,
    20: 0,
    21: 0,
    22: 0,
    23: 0,
    24: 0,
    25: 0,
    26: 0,
    27: 0,
}


def _write_rows(worksheet, rows):
    for index, row in enumerate(rows):
        row_number = 7 + index
        written = set()
        if isinstance(row, dict):
            if not row:
                continue
            for column, value in row.items():
                worksheet.cell(row=row_number, column=column, value=value)
                written.add(column)
        else:
            for offset, value in enumerate(row):
                column = 2 + offset
                worksheet.cell(row=row_number, column=column, value=value)
                written.add(column)
        for column, default in EXTENDED_DEFAULTS.items():
            if column not in written:
                worksheet.cell(row=row_number, column=column, value=default)


def build_workbook(rows, headers=None, sheet_title=None, extra_sheets=None):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_title or "在册球员"
    header_map = DEFAULT_HEADERS if headers is None else headers
    for column, title in header_map.items():
        worksheet.cell(row=6, column=column, value=title)
    _write_rows(worksheet, rows)

    for title, sheet_rows in (extra_sheets or {}).items():
        other = workbook.create_sheet(title=title)
        for column, header_title in DEFAULT_HEADERS.items():
            other.cell(row=6, column=column, value=header_title)
        _write_rows(other, sheet_rows)

    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer


def sample_upload(name="柏林FC-2026赛季球员数据（四表版）.xlsx"):
    return SimpleUploadedFile(name, SAMPLE_PATH.read_bytes(), content_type=XLSX_CONTENT_TYPE)


def base_row(overrides=None):
    row = {2: "甲", 3: 7, 4: 0, 5: 0, 6: 0, 7: ""}
    if overrides:
        row.update(overrides)
    return row


def sample_records():
    with open(SAMPLE_PATH, "rb") as handle:
        return parse_roster_excel(handle)


def create_existing_roster():
    tianhua = Player.objects.create(
        name="天华",
        number=99,
        goals=1,
        assists=1,
        appearances=1,
        note="旧备注",
        wins=9,
        points=999,
        points_rank=99,
        win_rate=Decimal("0.9999"),
        yellow_cards=7,
    )
    wangpeng = Player.objects.create(name="王鹏", number=88, goals=2)
    temp = Player.objects.create(name="临时球员", number=77)
    match = Match.objects.create(
        title="测试比赛",
        red_count=9,
        red_formation="3-3-2",
        green_count=9,
        green_formation="2-3-3",
    )
    match.participants.set([tianhua, wangpeng, temp])
    match.lineup = {
        "red": {"0": tianhua.pk, "1": wangpeng.pk},
        "green": {"0": temp.pk},
    }
    match.save()
    return tianhua, wangpeng, temp, match


class ParseSampleWorkbookTests(SimpleTestCase):
    def test_parses_sample_workbook(self):
        records = sample_records()
        self.assertEqual(len(records), 68)
        self.assertEqual(
            records[0],
            {
                "name": "天华",
                "number": 10,
                "goals": 105,
                "assists": 52,
                "appearances": 48,
                "note": "",
                "win_rate": Decimal("0.4583"),
                "wins": 22,
                "draws": 9,
                "losses": 17,
                "points": 102,
                "points_rank": 4,
                "attendance_rate": Decimal("0.9057"),
                "unbeaten_rate": Decimal("0.6458"),
                "goal_contributions": 157,
                "goals_per_match": Decimal("2.1875"),
                "assists_per_match": Decimal("1.0833"),
                "goal_contributions_per_match": Decimal("3.2708"),
                "points_per_match": Decimal("2.1250"),
                "match_points": 102,
                "bonus_points": 0,
                "friendly_points": 4,
                "referee_count": 0,
                "yellow_cards": 0,
                "red_cards": 0,
                "own_goals": 0,
            },
        )
        self.assertEqual(
            records[-1],
            {
                "name": "红光",
                "number": 56,
                "goals": 0,
                "assists": 0,
                "appearances": 0,
                "note": "",
                "win_rate": None,
                "wins": 0,
                "draws": 0,
                "losses": 0,
                "points": 0,
                "points_rank": None,
                "attendance_rate": Decimal("0.0000"),
                "unbeaten_rate": None,
                "goal_contributions": 0,
                "goals_per_match": None,
                "assists_per_match": None,
                "goal_contributions_per_match": None,
                "points_per_match": None,
                "match_points": 0,
                "bonus_points": 0,
                "friendly_points": 0,
                "referee_count": 0,
                "yellow_cards": 0,
                "red_cards": 0,
                "own_goals": 0,
            },
        )

        by_name = {record["name"]: record for record in records}
        self.assertEqual(len(by_name), 68)
        self.assertEqual(by_name["范敬瑞"]["note"], "绿衣 10 号")
        self.assertEqual(by_name["曾浩"]["note"], "门将 1 号")
        self.assertEqual(by_name["天华"]["appearances"], 48)
        self.assertEqual(sum(record["goals"] for record in records), 604)
        self.assertEqual(sum(record["assists"] for record in records), 525)
        self.assertEqual(sum(record["appearances"] for record in records), 1245)
        self.assertEqual(sum(1 for record in records if record["number"] == 10), 2)
        self.assertNotIn("合计", by_name)
        self.assertEqual(
            sum(1 for record in records if record["win_rate"] is None), 12
        )
        self.assertEqual(
            sum(1 for record in records if record["points_rank"] is None), 12
        )
        self.assertEqual(
            sum(1 for record in records if record["own_goals"] == 1), 2
        )


class ParseWorkbookValidationTests(SimpleTestCase):
    def parse(self, rows, **kwargs):
        return parse_roster_excel(build_workbook(rows, **kwargs))

    def assert_parse_error(self, rows, *fragments, **kwargs):
        with self.assertRaises(RosterImportError) as context:
            self.parse(rows, **kwargs)
        text = "\n".join(context.exception.errors)
        for fragment in fragments:
            self.assertIn(fragment, text)
        return context.exception

    def test_skips_blank_rows_and_fills_extended_defaults(self):
        records = self.parse(
            [
                {},
                ["甲", 7, 0, 0, 3, None],
                {},
                ["乙", 8, 1, 2, 0, "备注"],
            ]
        )
        self.assertEqual(len(records), 2)
        first, second = records
        self.assertEqual(first["name"], "甲")
        self.assertEqual(first["number"], 7)
        self.assertEqual(first["appearances"], 3)
        self.assertEqual(first["note"], "")
        self.assertEqual(first["win_rate"], Decimal("0.0000"))
        self.assertEqual(first["wins"], 0)
        self.assertIsNone(first["points_rank"])
        self.assertEqual(first["goals_per_match"], Decimal("0.0000"))
        self.assertEqual(second["name"], "乙")
        self.assertEqual(second["note"], "备注")
        self.assertEqual(second["goals"], 1)
        self.assertEqual(second["assists"], 2)

    def test_blank_integer_stat_rejected(self):
        self.assert_parse_error(
            [["甲", 7, None, 0, 0, None]],
            "第 7 行「进球」不能为空",
        )

    def test_accepts_integral_float_and_numeric_string_cells(self):
        records = self.parse([["甲", 7.0, "10", 2.0, " 3 ", None]])
        record = records[0]
        self.assertEqual(record["name"], "甲")
        self.assertEqual(record["number"], 7)
        self.assertEqual(record["goals"], 10)
        self.assertEqual(record["assists"], 2)
        self.assertEqual(record["appearances"], 3)
        self.assertEqual(record["note"], "")

    def test_normalizes_name_whitespace_and_rejects_long_names(self):
        records = self.parse([[" 甲   乙 ", 7, 1, 1, 1, None]])
        self.assertEqual(records[0]["name"], "甲 乙")
        self.assert_parse_error(
            [["甲", 7, 0, 0, 0, None], ["乙" * 51, 8, 0, 0, 0, None]],
            "第 8 行「姓名」不能超过 50 个字符",
        )

    def test_stops_at_total_row(self):
        records = self.parse(
            [
                ["甲", 7, 1, 1, 1, None],
                ["乙", 8, 2, 2, 2, None],
                ["合计", None, 3, 3, 3, None],
                ["不应导入", 9, 0, 0, 0, None],
            ]
        )
        self.assertEqual([record["name"] for record in records], ["甲", "乙"])

    def test_extended_values_parsed_with_decimal_quantization(self):
        row = base_row({2: "测试员", 3: 9, 4: 10, 5: 20, 6: 30, 7: "绿衣 10 号", 8: 0.458333333333, 9: 22, 10: 9, 11: 17, 12: 102, 13: 4, 14: 1, 15: 0.645833333, 16: 157, 17: 2.1875, 18: 1.0833333, 19: 3.2708333, 20: 2.125, 21: 102, 22: 1, 23: 4, 24: 7, 25: 1, 26: 1, 27: 1})
        record = self.parse([row])[0]
        self.assertEqual(record["name"], "测试员")
        self.assertEqual(record["note"], "绿衣 10 号")
        self.assertEqual(record["win_rate"], Decimal("0.4583"))
        self.assertEqual(record["attendance_rate"], Decimal("1.0000"))
        self.assertEqual(record["unbeaten_rate"], Decimal("0.6458"))
        self.assertEqual(record["goals_per_match"], Decimal("2.1875"))
        self.assertEqual(record["assists_per_match"], Decimal("1.0833"))
        self.assertEqual(
            record["goal_contributions_per_match"], Decimal("3.2708")
        )
        self.assertEqual(record["points_per_match"], Decimal("2.1250"))
        self.assertEqual(record["wins"], 22)
        self.assertEqual(record["points_rank"], 4)
        self.assertEqual(record["yellow_cards"], 1)
        self.assertEqual(record["red_cards"], 1)
        self.assertEqual(record["own_goals"], 1)
        self.assertEqual(record["bonus_points"], 1)
        self.assertEqual(record["referee_count"], 7)

    def test_unavailable_tokens_and_blank_rank_become_none(self):
        row = base_row({8: "暂无", 13: None, 14: 0, 15: "暂无", 17: "暂无", 18: "暂无", 19: "暂无", 20: "暂无"})
        record = self.parse([row])[0]
        self.assertIsNone(record["win_rate"])
        self.assertIsNone(record["unbeaten_rate"])
        self.assertIsNone(record["points_rank"])
        self.assertEqual(record["attendance_rate"], Decimal("0.0000"))
        self.assertIsNone(record["goals_per_match"])
        self.assertIsNone(record["assists_per_match"])
        self.assertIsNone(record["goal_contributions_per_match"])
        self.assertIsNone(record["points_per_match"])

    def test_integer_rates_zero_and_one_are_decimals_not_none(self):
        record = self.parse([base_row({8: 1, 14: 0, 15: 1})])[0]
        self.assertEqual(record["win_rate"], Decimal("1.0000"))
        self.assertEqual(record["attendance_rate"], Decimal("0.0000"))
        self.assertEqual(record["unbeaten_rate"], Decimal("1.0000"))

    def test_invalid_extended_values_rejected(self):
        cases = [
            (base_row({8: None}), "第 7 行「胜率」不能为空"),
            (base_row({8: 1.2}), "第 7 行「胜率」必须在 0–1 之间"),
            (base_row({8: "abc"}), "第 7 行「胜率」必须为数字或「暂无」"),
            (base_row({17: -1}), "第 7 行「场均进球」不能为负数"),
            (base_row({9: None}), "第 7 行「胜」不能为空"),
            (base_row({9: "暂无"}), "第 7 行「胜」必须为整数"),
            (base_row({13: 0}), "第 7 行「积分排名」必须为 1–9999 之间的整数"),
            (base_row({13: "abc"}), "第 7 行「积分排名」必须为整数"),
            (base_row({27: -1}), "第 7 行「乌龙球」必须是不小于 0 的整数"),
        ]
        for row, expected in cases:
            with self.subTest(expected=expected):
                self.assert_parse_error([row], expected)

    def test_ignores_other_sheets_and_requires_roster_sheet(self):
        buffer = build_workbook(
            [["活动表球员", 7, 0, 0, 0, None]],
            sheet_title="其他",
            extra_sheets={"在册球员": [["在册球员甲", 9, 1, 1, 1, None]]},
        )
        records = parse_roster_excel(buffer)
        self.assertEqual([record["name"] for record in records], ["在册球员甲"])

        buffer = build_workbook(
            [["活动表球员", 7, 0, 0, 0, None]],
            sheet_title="其他",
            extra_sheets={"名册外球员": [["不应导入", 9, 0, 0, 0, None]]},
        )
        with self.assertRaises(RosterImportError) as context:
            parse_roster_excel(buffer)
        self.assertIn("缺少「在册球员」工作表", context.exception.errors[0])

    def test_missing_required_headers_rejected(self):
        headers = {2: "姓名", 3: "号码", 4: "进球", 5: "助攻"}
        self.assert_parse_error(
            [["甲", 7, 0, 0]],
            "第 6 行表头缺少必要列",
            "出场（场）",
            "胜率",
            "乌龙球",
            headers=headers,
        )
        headers_without_win_rate = {
            column: title
            for column, title in DEFAULT_HEADERS.items()
            if title != "胜率"
        }
        self.assert_parse_error(
            [base_row()],
            "缺少必要列",
            "胜率",
            headers=headers_without_win_rate,
        )

    def test_invalid_rows_reported_with_row_numbers(self):
        rows = [
            [None, 7, 0, 0, 0, None],
            ["甲", "abc", 0, 0, 0, None],
            ["乙", 100, 0, 0, 0, None],
            ["丙", 7, -1, 0, 0, None],
            ["丁", 7, 0, 1.5, 0, None],
            ["戊", 7, 0, 0, "x", None],
            ["己", 7, 0, 0, 0, "备" * 101],
            ["甲", 8, 0, 0, 0, None],
        ]
        exc = self.assert_parse_error(
            rows,
            "第 7 行「姓名」不能为空",
            "第 8 行「号码」必须为整数",
            "第 9 行「号码」必须是 1–99 之间的整数",
            "第 10 行「进球」必须是不小于 0 的整数",
            "第 11 行「助攻」必须为整数",
            "第 12 行「出场（场）」必须为整数",
            "第 13 行「其他号码」不能超过 100 个字符",
            "第 14 行球员「甲」在文件中重复",
            "首次出现在第 8 行",
        )
        self.assertEqual(len(exc.errors), 8)

    def test_no_data_rows_rejected(self):
        self.assert_parse_error([], "没有找到可导入的球员数据")

    def test_corrupt_file_rejected(self):
        with self.assertRaises(RosterImportError) as context:
            parse_roster_excel(BytesIO(b"not an excel file"))
        self.assertIn("无法读取 Excel 文件", context.exception.errors[0])


class ImportRosterTests(TestCase):
    def test_append_into_empty_roster(self):
        result = import_roster(sample_records(), "append")
        self.assertEqual(
            result, {"created": 68, "updated": 0, "removed": 0, "processed": 68}
        )
        self.assertEqual(Player.objects.count(), 68)
        tianhua = Player.objects.get(name="天华")
        self.assertEqual(tianhua.number, 10)
        self.assertEqual(tianhua.goals, 105)
        self.assertEqual(tianhua.assists, 52)
        self.assertEqual(tianhua.appearances, 48)
        self.assertEqual(tianhua.win_rate, Decimal("0.4583"))
        self.assertEqual(tianhua.wins, 22)
        self.assertEqual(tianhua.draws, 9)
        self.assertEqual(tianhua.losses, 17)
        self.assertEqual(tianhua.points, 102)
        self.assertEqual(tianhua.points_rank, 4)
        self.assertEqual(tianhua.attendance_rate, Decimal("0.9057"))
        self.assertEqual(tianhua.unbeaten_rate, Decimal("0.6458"))
        self.assertEqual(tianhua.goal_contributions, 157)
        self.assertEqual(tianhua.goals_per_match, Decimal("2.1875"))
        self.assertEqual(tianhua.assists_per_match, Decimal("1.0833"))
        self.assertEqual(
            tianhua.goal_contributions_per_match, Decimal("3.2708")
        )
        self.assertEqual(tianhua.points_per_match, Decimal("2.1250"))
        self.assertEqual(tianhua.match_points, 102)
        self.assertEqual(tianhua.bonus_points, 0)
        self.assertEqual(tianhua.friendly_points, 4)
        self.assertEqual(tianhua.referee_count, 0)
        self.assertEqual(tianhua.yellow_cards, 0)
        self.assertEqual(tianhua.red_cards, 0)
        self.assertEqual(tianhua.own_goals, 0)

        hongguang = Player.objects.get(name="红光")
        self.assertIsNone(hongguang.win_rate)
        self.assertIsNone(hongguang.points_rank)
        self.assertIsNone(hongguang.unbeaten_rate)
        self.assertIsNone(hongguang.goals_per_match)
        self.assertEqual(hongguang.attendance_rate, Decimal("0.0000"))
        self.assertEqual(Player.objects.get(name="范敬瑞").note, "绿衣 10 号")
        self.assertEqual(Player.objects.filter(number=10).count(), 2)

    def test_append_updates_same_name_and_keeps_other_players(self):
        tianhua, wangpeng, temp, match = create_existing_roster()
        tianhua_pk = tianhua.pk
        wangpeng_pk = wangpeng.pk

        result = import_roster(sample_records(), "append")
        self.assertEqual(
            result, {"created": 66, "updated": 2, "removed": 0, "processed": 68}
        )
        self.assertEqual(Player.objects.count(), 69)

        tianhua.refresh_from_db()
        self.assertEqual(tianhua.pk, tianhua_pk)
        self.assertEqual(tianhua.number, 10)
        self.assertEqual(tianhua.goals, 105)
        self.assertEqual(tianhua.assists, 52)
        self.assertEqual(tianhua.appearances, 48)
        self.assertEqual(tianhua.note, "")
        self.assertEqual(tianhua.wins, 22)
        self.assertEqual(tianhua.points, 102)
        self.assertEqual(tianhua.points_rank, 4)
        self.assertEqual(tianhua.win_rate, Decimal("0.4583"))
        self.assertEqual(tianhua.yellow_cards, 0)

        wangpeng.refresh_from_db()
        self.assertEqual(wangpeng.pk, wangpeng_pk)
        self.assertEqual(wangpeng.number, 18)
        self.assertEqual(wangpeng.goals, 31)
        self.assertEqual(wangpeng.assists, 19)
        self.assertEqual(wangpeng.appearances, 45)

        temp.refresh_from_db()
        self.assertEqual(temp.number, 77)
        self.assertEqual(temp.goals, 0)

        match.refresh_from_db()
        self.assertEqual(match.participants.count(), 3)
        self.assertEqual(
            match.lineup,
            {"red": {"0": tianhua.pk, "1": wangpeng.pk}, "green": {"0": temp.pk}},
        )

    def test_overwrite_removes_unlisted_players_and_cleans_matches(self):
        tianhua, wangpeng, temp, match = create_existing_roster()
        tianhua_pk = tianhua.pk
        wangpeng_pk = wangpeng.pk
        temp_pk = temp.pk

        result = import_roster(sample_records(), "overwrite")
        self.assertEqual(
            result, {"created": 66, "updated": 2, "removed": 1, "processed": 68}
        )
        self.assertEqual(Player.objects.count(), 68)
        self.assertFalse(Player.objects.filter(pk=temp_pk).exists())
        self.assertEqual(Player.objects.get(name="天华").pk, tianhua_pk)
        self.assertEqual(Player.objects.get(name="王鹏").pk, wangpeng_pk)

        match.refresh_from_db()
        self.assertNotIn(temp, match.participants.all())
        self.assertEqual(
            set(match.participants.values_list("pk", flat=True)),
            {tianhua_pk, wangpeng_pk},
        )
        self.assertEqual(
            match.lineup,
            {"red": {"0": tianhua_pk, "1": wangpeng_pk}, "green": {}},
        )

    def test_overwrite_again_updates_without_duplicates(self):
        import_roster(sample_records(), "overwrite")
        result = import_roster(sample_records(), "overwrite")
        self.assertEqual(
            result, {"created": 0, "updated": 68, "removed": 0, "processed": 68}
        )
        self.assertEqual(Player.objects.count(), 68)

    def test_full_overwrite_clears_note_and_available_values_to_none(self):
        player = Player.objects.create(
            name="红光",
            number=99,
            goals=5,
            assists=5,
            appearances=5,
            note="旧备注",
            wins=9,
            points=99,
            points_rank=1,
            win_rate=Decimal("0.9999"),
            attendance_rate=Decimal("0.5000"),
            yellow_cards=8,
        )
        records = [r for r in sample_records() if r["name"] == "红光"]
        result = import_roster(records, "append")
        self.assertEqual(result["updated"], 1)
        player.refresh_from_db()
        self.assertEqual(player.number, 56)
        self.assertEqual(player.goals, 0)
        self.assertEqual(player.assists, 0)
        self.assertEqual(player.appearances, 0)
        self.assertEqual(player.note, "")
        self.assertEqual(player.wins, 0)
        self.assertEqual(player.points, 0)
        self.assertIsNone(player.points_rank)
        self.assertIsNone(player.win_rate)
        self.assertIsNone(player.unbeaten_rate)
        self.assertIsNone(player.goals_per_match)
        self.assertEqual(player.yellow_cards, 0)
        self.assertEqual(player.attendance_rate, Decimal("0.0000"))

    def test_invalid_mode_raises(self):
        with self.assertRaises(ValueError):
            import_roster([], "merge")


class PlayerImportViewTests(TestCase):
    def setUp(self):
        self.url = reverse("team:player_import")

    def post_import(self, *, mode="append", upload=None, follow=False):
        data = {}
        if mode is not None:
            data["mode"] = mode
        if upload is not None:
            data["file"] = upload
        return self.client.post(self.url, data, follow=follow)

    def test_get_import_page(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Excel 批量导入球员")
        self.assertContains(response, "柏林FC-2026赛季球员数据（四表版）.xlsx")
        self.assertContains(response, "只读取「在册球员」工作表")
        self.assertContains(response, "第 6 行为表头")
        self.assertContains(response, "续增导入")
        self.assertContains(response, "覆盖导入")
        self.assertContains(response, 'id="roster-file"')
        self.assertEqual(response.context["player_count"], 0)

    def test_append_upload_sample_file(self):
        response = self.post_import(upload=sample_upload(), follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("team:player_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "续增导入完成")
        self.assertContains(response, "新增 68 名")
        self.assertEqual(Player.objects.count(), 68)
        self.assertEqual(Player.objects.get(name="范敬瑞").note, "绿衣 10 号")
        tianhua = Player.objects.get(name="天华")
        self.assertEqual(tianhua.appearances, 48)
        self.assertEqual(tianhua.win_rate, Decimal("0.4583"))
        self.assertEqual(tianhua.wins, 22)
        self.assertEqual(tianhua.points, 102)
        self.assertEqual(tianhua.points_rank, 4)
        self.assertEqual(tianhua.goals_per_match, Decimal("2.1875"))
        self.assertEqual(tianhua.yellow_cards, 0)

    def test_append_twice_keeps_roster_size(self):
        self.post_import(upload=sample_upload())
        response = self.post_import(upload=sample_upload(), follow=True)
        self.assertContains(response, "新增 0 名，更新同名球员 68 名")
        self.assertEqual(Player.objects.count(), 68)

    def test_overwrite_upload_removes_unlisted_and_cleans_matches(self):
        tianhua, wangpeng, temp, match = create_existing_roster()
        tianhua_pk = tianhua.pk
        wangpeng_pk = wangpeng.pk
        response = self.post_import(
            mode="overwrite", upload=sample_upload(), follow=True
        )
        self.assertEqual(response.redirect_chain[-1][0], reverse("team:player_list"))
        self.assertContains(response, "覆盖导入完成")
        self.assertContains(response, "新增 66 名")
        self.assertContains(response, "更新同名球员 2 名")
        self.assertContains(response, "移除 1 名原有球员")
        self.assertContains(response, "已从相关比赛的名单与阵容中清理")
        self.assertEqual(Player.objects.count(), 68)
        self.assertEqual(Player.objects.get(name="天华").pk, tianhua_pk)
        self.assertFalse(Player.objects.filter(name="临时球员").exists())

        match.refresh_from_db()
        self.assertEqual(
            set(match.participants.values_list("pk", flat=True)),
            {tianhua_pk, wangpeng_pk},
        )
        self.assertEqual(
            match.lineup,
            {"red": {"0": tianhua_pk, "1": wangpeng_pk}, "green": {}},
        )

    def test_invalid_requests_do_not_change_roster(self):
        Player.objects.create(name="甲", number=7)
        cases = [
            (
                {"mode": "append"},
                "请选择要导入的 Excel 文件",
            ),
            (
                {"mode": "append", "file": SimpleUploadedFile("roster.xls", b"data")},
                "仅支持 .xlsx 格式的 Excel 文件",
            ),
            (
                {"mode": "merge", "file": sample_upload()},
                "请选择导入方式",
            ),
            (
                {
                    "mode": "append",
                    "file": SimpleUploadedFile("broken.xlsx", b"broken"),
                },
                "无法读取 Excel 文件",
            ),
            (
                {
                    "mode": "append",
                    "file": SimpleUploadedFile(
                        "large.xlsx",
                        b"0" * (5 * 1024 * 1024 + 1),
                        content_type=XLSX_CONTENT_TYPE,
                    ),
                },
                "文件不能超过 5MB",
            ),
        ]
        for data, expected_error in cases:
            with self.subTest(expected_error=expected_error):
                response = self.client.post(self.url, data)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected_error)
                self.assertEqual(Player.objects.count(), 1)
                self.assertTrue(Player.objects.filter(name="甲", number=7).exists())

    def test_invalid_workbook_rows_are_reported(self):
        upload = SimpleUploadedFile(
            "bad.xlsx",
            build_workbook([["甲", 7, -1, 0, 0, None]]).getvalue(),
            content_type=XLSX_CONTENT_TYPE,
        )
        response = self.post_import(upload=upload)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "导入失败，球员库未发生任何改动")
        self.assertContains(response, "第 7 行「进球」必须是不小于 0 的整数")
        self.assertEqual(Player.objects.count(), 0)

    def test_error_list_is_capped(self):
        rows = [[f"球员{i}", "bad", 0, 0, 0, None] for i in range(22)]
        upload = SimpleUploadedFile(
            "many-errors.xlsx",
            build_workbook(rows).getvalue(),
            content_type=XLSX_CONTENT_TYPE,
        )
        response = self.post_import(upload=upload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["errors"]), 20)
        self.assertEqual(response.context["error_remaining"], 2)
        self.assertContains(response, "另有 2 条错误未显示")
        self.assertEqual(Player.objects.count(), 0)
