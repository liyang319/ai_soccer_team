from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from openpyxl import Workbook

from team.excel_import import RosterImportError, import_roster, parse_roster_excel
from team.models import Match, Player

SAMPLE_PATH = Path(settings.BASE_DIR) / "team" / "柏林FC-2026赛季球员数据.xlsx"
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DEFAULT_HEADERS = {
    2: "姓名",
    3: "号码",
    4: "进球",
    5: "助攻",
    6: "出场（场）",
    7: "其他号码",
}


def _write_rows(worksheet, rows):
    for index, row in enumerate(rows):
        row_number = 7 + index
        if isinstance(row, dict):
            for column, value in row.items():
                worksheet.cell(row=row_number, column=column, value=value)
        else:
            for offset, value in enumerate(row):
                worksheet.cell(row=row_number, column=2 + offset, value=value)


def build_workbook(rows, headers=None, sheet_title=None, extra_sheets=None):
    workbook = Workbook()
    worksheet = workbook.active
    if sheet_title:
        worksheet.title = sheet_title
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


def sample_upload(name="柏林FC-2026赛季球员数据.xlsx"):
    return SimpleUploadedFile(name, SAMPLE_PATH.read_bytes(), content_type=XLSX_CONTENT_TYPE)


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

    def test_skips_blank_rows_and_treats_blank_stats_as_zero(self):
        records = self.parse(
            [
                {},
                ["甲", 7, None, "", 3, None],
                {},
                ["乙", 8, 1, 2, None, "备注"],
            ]
        )
        self.assertEqual(
            records,
            [
                {
                    "name": "甲",
                    "number": 7,
                    "goals": 0,
                    "assists": 0,
                    "appearances": 3,
                    "note": "",
                },
                {
                    "name": "乙",
                    "number": 8,
                    "goals": 1,
                    "assists": 2,
                    "appearances": 0,
                    "note": "备注",
                },
            ],
        )

    def test_missing_note_column_returns_none(self):
        headers = {2: "姓名", 3: "号码", 4: "进球", 5: "助攻", 6: "出场（场）"}
        records = self.parse([["甲", 7, 1, 2, 3]], headers=headers)
        self.assertIsNone(records[0]["note"])

    def test_accepts_integral_float_and_numeric_string_cells(self):
        records = self.parse([["甲", 7.0, "10", 2.0, " 3 ", None]])
        self.assertEqual(
            records[0],
            {
                "name": "甲",
                "number": 7,
                "goals": 10,
                "assists": 2,
                "appearances": 3,
                "note": "",
            },
        )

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

    def test_prefers_roster_sheet_and_falls_back_to_active_sheet(self):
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
        records = parse_roster_excel(buffer)
        self.assertEqual([record["name"] for record in records], ["活动表球员"])

    def test_missing_required_headers_rejected(self):
        headers = {2: "姓名", 3: "号码", 4: "进球", 5: "助攻"}
        self.assert_parse_error(
            [["甲", 7, 0, 0]],
            "第 6 行表头缺少必要列",
            "出场（场）",
            headers=headers,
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

    def test_note_is_preserved_when_record_note_is_none(self):
        player = Player.objects.create(name="天华", number=99, note="旧备注")
        records = [
            {
                "name": "天华",
                "number": 10,
                "goals": 1,
                "assists": 2,
                "appearances": 3,
                "note": None,
            }
        ]
        result = import_roster(records, "append")
        self.assertEqual(result["updated"], 1)
        player.refresh_from_db()
        self.assertEqual(player.number, 10)
        self.assertEqual(player.appearances, 3)
        self.assertEqual(player.note, "旧备注")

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
        self.assertEqual(Player.objects.get(name="天华").appearances, 48)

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
