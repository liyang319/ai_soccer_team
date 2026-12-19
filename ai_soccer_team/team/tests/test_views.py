import json
from datetime import date, time
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from team.formations import formations_for_count
from team.models import Match, Player

MATCH_DATE = date(2026, 12, 18)


def make_players(count, start=1):
    return [
        Player.objects.create(name=f"球员{number:02d}", number=number)
        for number in range(start, start + count)
    ]


def setup_payload(players, **overrides):
    data = {
        "title": "周末队内对抗赛",
        "date": MATCH_DATE.isoformat(),
        "participants": [str(player.pk) for player in players],
        "red_count": "9",
        "red_formation": "3-3-2",
        "red_color": "#E53935",
        "green_count": "9",
        "green_formation": "2-3-3",
        "green_color": "#2E7D32",
    }
    data.update(overrides)
    return data


def create_match(
    players,
    red_count=9,
    red_formation="3-3-2",
    green_count=9,
    green_formation="2-3-3",
    lineup=None,
):
    match = Match.objects.create(
        title="周末队内对抗赛",
        date=MATCH_DATE,
        red_count=red_count,
        red_formation=red_formation,
        green_count=green_count,
        green_formation=green_formation,
        lineup=lineup or {},
    )
    match.participants.set(players)
    return match


class PageTests(TestCase):
    def setUp(self):
        self.players = make_players(18)

    def test_home_redirects_to_match_list(self):
        response = self.client.get("/")
        self.assertRedirects(response, reverse("team:match_list"))

    def test_players_page_lists_players_and_summary(self):
        player = self.players[0]
        player.goals = 3
        player.assists = 2
        player.appearances = 4
        player.note = "绿衣 10 号"
        player.win_rate = Decimal("0.4583")
        player.points = 102
        player.points_rank = 4
        player.save()
        response = self.client.get(reverse("team:player_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, player.name)
        self.assertContains(response, "绿衣 10 号")
        self.assertContains(response, "45.8%")
        self.assertContains(response, "胜率")
        self.assertContains(response, "积分")
        self.assertContains(response, "排名")
        self.assertContains(
            response, reverse("team:player_detail", args=[player.pk])
        )
        self.assertContains(response, 'data-field="appearances"')
        self.assertEqual(
            response.context["summary"],
            {"count": 18, "goals": 3, "assists": 2, "appearances": 4},
        )

    def test_player_form_pages_render(self):
        response = self.client.get(reverse("team:player_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "新增球员")
        player = self.players[0]
        response = self.client.get(reverse("team:player_edit", args=[player.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, player.name)

    def test_match_list_shows_card_progress(self):
        lineup = {
            "red": {"0": self.players[0].pk, "1": self.players[1].pk},
            "green": {"0": self.players[2].pk},
        }
        match = create_match(self.players, lineup=lineup)
        response = self.client.get(reverse("team:match_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, match.title)
        cards = response.context["cards"]
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["red_filled"], 2)
        self.assertEqual(cards[0]["green_filled"], 1)
        self.assertEqual(cards[0]["bench_count"], 15)
        self.assertFalse(cards[0]["complete"])

    def test_board_renders_payload(self):
        lineup = {
            "red": {"0": self.players[0].pk, "8": self.players[1].pk},
            "green": {"0": self.players[2].pk},
        }
        match = create_match(self.players, lineup=lineup)
        response = self.client.get(reverse("team:match_board", args=[match.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="board-data"')
        self.assertContains(response, 'id="pool-zone"')

        payload = response.context["board_payload"]
        self.assertEqual(len(payload["teams"]["red"]["slots"]), 9)
        self.assertEqual(len(payload["teams"]["green"]["slots"]), 9)
        self.assertEqual(len(payload["players"]), 18)
        self.assertEqual(
            payload["saveUrl"],
            reverse("team:match_lineup", args=[match.pk]),
        )
        self.assertEqual(
            payload["initialLineup"]["red"],
            {"0": self.players[0].pk, "8": self.players[1].pk},
        )
        self.assertEqual(payload["initialLineup"]["green"], {"0": self.players[2].pk})
        self.assertEqual(
            payload["predictUrl"],
            reverse("team:match_predict", args=[match.pk]),
        )
        self.assertContains(response, 'id="ai-predict-btn"')
        self.assertContains(response, 'id="ai-modal"')
        self.assertContains(response, "pitch-team-tag-left")
        self.assertContains(response, "pitch-team-tag-right")
        self.assertContains(response, ">红队</span>")
        self.assertContains(response, ">绿队</span>")
        self.assertNotContains(response, "左半场")
        self.assertNotContains(response, "右半场")
        self.assertContains(response, 'id="board-screenshot-btn"')
        self.assertContains(response, "柏林FC足球俱乐部——战术板")
        self.assertContains(response, 'class="brand-club"')
        self.assertContains(response, 'class="brand-divider"')
        self.assertContains(response, 'class="brand-board"')
        self.assertEqual(payload["matchTime"], "")
        self.assertEqual(payload["matchDate"], "2026-12-18")
        self.assertContains(response, 'id="pitch-time-tag"')
        self.assertContains(response, 'id="pitch-date-value">2026-12-18</span>')
        self.assertContains(response, 'id="board-time-hour"')
        self.assertContains(response, 'id="board-time-minute"')
        self.assertContains(response, "team/img/team_logo.png")

        formation_slots = payload["teams"]["red"]["formationSlots"]
        self.assertEqual(set(formation_slots), set(formations_for_count(9)))
        for slots in formation_slots.values():
            self.assertEqual(len(slots), 9)
        expected_options = [
            {"value": name, "label": "自由模式" if name == "free" else name}
            for name in formations_for_count(9, include_free=True)
        ]
        self.assertEqual(
            response.context["formation_options"]["red"], expected_options
        )
        self.assertEqual(payload["initialFreePositions"], {"red": {}, "green": {}})
        self.assertEqual(payload["freeFormation"], "free")
        self.assertEqual(
            payload["teams"]["red"]["freeBounds"],
            {"x_min": 4.0, "x_max": 46.0, "y_min": 10.0, "y_max": 90.0},
        )
        self.assertEqual(set(payload["teams"]["red"]["freeDefaults"]), {str(i) for i in range(9)})
        self.assertContains(response, 'data-formation-select="red"')
        self.assertContains(response, 'data-formation-select="green"')
        self.assertContains(response, 'id="reset-lineup"')
        self.assertContains(response, "自由模式")
        self.assertContains(response, 'id="free-zones"')
        self.assertContains(response, "team/js/board.js?v=")
        self.assertContains(response, "team/css/app.css?v=")

    def test_board_payload_with_free_mode(self):
        p = self.players
        match = create_match(self.players, red_formation="free")
        match.lineup = {"red": {"0": p[0].pk, "2": p[1].pk}, "green": {"0": p[2].pk}}
        match.free_positions = {
            "red": {"0": {"x": 15.5, "y": 30.0}, "2": {"x": 35.0, "y": 60.0}},
            "green": {},
        }
        match.save()
        response = self.client.get(reverse("team:match_board", args=[match.pk]))
        self.assertEqual(response.status_code, 200)
        payload = response.context["board_payload"]
        self.assertEqual(payload["teams"]["red"]["formation"], "free")
        self.assertEqual(payload["teams"]["red"]["slots"], [])
        self.assertEqual(
            payload["initialFreePositions"]["red"],
            {"0": {"x": 15.5, "y": 30.0}, "2": {"x": 35.0, "y": 60.0}},
        )
        self.assertEqual(payload["initialFreePositions"]["green"], {})
        self.assertContains(response, "自由模式")
        selected_values = response.context["formation_options"]["red"]
        self.assertIn({"value": "free", "label": "自由模式"}, selected_values)

    def test_board_sanitizes_stale_lineup_on_load(self):
        p = self.players
        match = create_match(
            self.players,
            lineup={
                "red": {"0": p[0].pk, "1": 999999, "99": p[1].pk},
                "green": {"0": p[0].pk, "1": p[2].pk},
            },
        )
        response = self.client.get(reverse("team:match_board", args=[match.pk]))
        self.assertEqual(response.status_code, 200)
        match.refresh_from_db()
        self.assertEqual(match.lineup, {"red": {"0": p[0].pk}, "green": {"1": p[2].pk}})

    def test_board_redirects_to_setup_when_formation_invalid(self):
        match = create_match(self.players, red_count=9, red_formation="4-4-2")
        response = self.client.get(reverse("team:match_board", args=[match.pk]))
        self.assertRedirects(
            response,
            reverse("team:match_setup", args=[match.pk]),
            target_status_code=200,
        )

    def test_setup_page_without_players_shows_guidance(self):
        Player.objects.all().delete()
        response = self.client.get(reverse("team:match_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "先添加球员")
        self.assertNotContains(response, 'id="setup-form"')


class PlayerViewTests(TestCase):
    def test_create_player_and_redirect(self):
        response = self.client.post(
            reverse("team:player_create"),
            {
                "name": " 张伟 ",
                "number": "7",
                "goals": "2",
                "assists": "1",
                "appearances": "5",
                "note": " 绿衣 10 号 ",
            },
        )
        self.assertRedirects(response, reverse("team:player_list"))
        player = Player.objects.get(number=7)
        self.assertEqual(player.name, "张伟")
        self.assertEqual(player.goals, 2)
        self.assertEqual(player.assists, 1)
        self.assertEqual(player.appearances, 5)
        self.assertEqual(player.note, "绿衣 10 号")

    def test_create_player_blank_stats_default_to_zero(self):
        response = self.client.post(
            reverse("team:player_create"),
            {
                "name": "李明",
                "number": "8",
                "goals": "",
                "assists": "",
                "appearances": "",
                "note": "",
            },
        )
        self.assertRedirects(response, reverse("team:player_list"))
        player = Player.objects.get(number=8)
        self.assertEqual(player.goals, 0)
        self.assertEqual(player.assists, 0)
        self.assertEqual(player.appearances, 0)
        self.assertEqual(player.note, "")

    def test_duplicate_number_allowed(self):
        Player.objects.create(name="甲", number=7)
        response = self.client.post(
            reverse("team:player_create"),
            {
                "name": "乙",
                "number": "7",
                "goals": "0",
                "assists": "0",
                "appearances": "0",
                "note": "",
            },
        )
        self.assertRedirects(response, reverse("team:player_list"))
        self.assertEqual(Player.objects.filter(number=7).count(), 2)
        self.assertTrue(Player.objects.filter(name="乙", number=7).exists())

    def test_duplicate_name_rejected(self):
        Player.objects.create(name="张伟", number=7)
        response = self.client.post(
            reverse("team:player_create"),
            {
                "name": " 张伟 ",
                "number": "8",
                "goals": "0",
                "assists": "0",
                "appearances": "0",
                "note": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("name", response.context["form"].errors)
        self.assertEqual(Player.objects.filter(name="张伟").count(), 1)

    def test_number_bounds_enforced(self):
        for number in ("0", "100"):
            with self.subTest(number=number):
                response = self.client.post(
                    reverse("team:player_create"),
                    {
                        "name": f"测试{number}",
                        "number": number,
                        "goals": "0",
                        "assists": "0",
                        "appearances": "0",
                        "note": "",
                    },
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn("number", response.context["form"].errors)
        self.assertEqual(Player.objects.count(), 0)

    def test_edit_player_updates_fields(self):
        player = Player.objects.create(name="旧名", number=7)
        response = self.client.post(
            reverse("team:player_edit", args=[player.pk]),
            {
                "name": "新名",
                "number": "9",
                "goals": "4",
                "assists": "3",
                "appearances": "12",
                "note": "门将 1 号",
            },
        )
        self.assertRedirects(response, reverse("team:player_list"))
        player.refresh_from_db()
        self.assertEqual(player.name, "新名")
        self.assertEqual(player.number, 9)
        self.assertEqual(player.goals, 4)
        self.assertEqual(player.assists, 3)
        self.assertEqual(player.appearances, 12)
        self.assertEqual(player.note, "门将 1 号")

    def test_delete_player_scrubs_matches(self):
        players = make_players(19)
        match = create_match(
            players[:18],
            lineup={"red": {"0": players[0].pk}, "green": {}},
        )
        response = self.client.post(
            reverse("team:player_delete", args=[players[0].pk])
        )
        self.assertRedirects(response, reverse("team:player_list"))
        self.assertFalse(Player.objects.filter(pk=players[0].pk).exists())
        match.refresh_from_db()
        self.assertNotIn(players[0], match.participants.all())
        self.assertEqual(match.lineup["red"], {})

    def test_delete_endpoint_requires_post(self):
        player = Player.objects.create(name="甲", number=7)
        response = self.client.get(reverse("team:player_delete", args=[player.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertTrue(Player.objects.filter(pk=player.pk).exists())

    def test_stats_ajax_increment_decrement_and_floor(self):
        player = Player.objects.create(name="甲", number=7, goals=1, assists=0)
        url = reverse("team:player_stats", args=[player.pk])

        response = self.client.post(
            url,
            {"field": "goals", "delta": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "field": "goals", "value": 2})

        response = self.client.post(
            url,
            {"field": "goals", "delta": "-1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.json()["value"], 1)

        response = self.client.post(
            url,
            {"field": "goals", "delta": "-1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.json()["value"], 0)

        response = self.client.post(
            url,
            {"field": "goals", "delta": "-1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.json()["ok"])
        self.assertEqual(response.json()["value"], 0)

        player.refresh_from_db()
        self.assertEqual(player.goals, 0)

        response = self.client.post(
            url,
            {"field": "assists", "delta": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.json()["value"], 1)

    def test_stats_ajax_appearances_increment_and_floor(self):
        player = Player.objects.create(name="甲", number=7, appearances=0)
        url = reverse("team:player_stats", args=[player.pk])

        response = self.client.post(
            url,
            {"field": "appearances", "delta": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"ok": True, "field": "appearances", "value": 1},
        )

        response = self.client.post(
            url,
            {"field": "appearances", "delta": "-1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.json()["value"], 0)

        response = self.client.post(
            url,
            {"field": "appearances", "delta": "-1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["value"], 0)
        player.refresh_from_db()
        self.assertEqual(player.appearances, 0)

    def test_stats_rejects_invalid_parameters(self):
        player = Player.objects.create(name="甲", number=7)
        url = reverse("team:player_stats", args=[player.pk])
        for data in (
            {"field": "number", "delta": "1"},
            {"field": "goals", "delta": "5"},
            {"field": "goals", "delta": "0"},
        ):
            with self.subTest(data=data):
                response = self.client.post(
                    url, data, HTTP_X_REQUESTED_WITH="XMLHttpRequest"
                )
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.json()["ok"])

    def test_stats_non_ajax_redirects_and_updates(self):
        player = Player.objects.create(name="甲", number=7, goals=0)
        url = reverse("team:player_stats", args=[player.pk])

        response = self.client.post(url, {"field": "goals", "delta": "1"})
        self.assertRedirects(response, reverse("team:player_list"))
        player.refresh_from_db()
        self.assertEqual(player.goals, 1)

        response = self.client.post(url, {"field": "goals", "delta": "-1"})
        self.assertRedirects(response, reverse("team:player_list"))
        player.refresh_from_db()
        self.assertEqual(player.goals, 0)

        response = self.client.post(url, {"field": "goals", "delta": "-1"})
        self.assertRedirects(response, reverse("team:player_list"))
        player.refresh_from_db()
        self.assertEqual(player.goals, 0)

    def test_stats_requires_post(self):
        player = Player.objects.create(name="甲", number=7)
        response = self.client.get(reverse("team:player_stats", args=[player.pk]))
        self.assertEqual(response.status_code, 405)


class PlayerDetailViewTests(TestCase):
    def test_detail_shows_all_groups_and_formatted_values(self):
        player = Player.objects.create(
            name="天华",
            number=10,
            goals=105,
            assists=52,
            appearances=48,
            note="绿衣 10 号",
            wins=22,
            draws=9,
            losses=17,
            points=102,
            points_rank=4,
            win_rate=Decimal("0.4583"),
            attendance_rate=Decimal("0.9057"),
            unbeaten_rate=Decimal("0.6458"),
            goal_contributions=157,
            goals_per_match=Decimal("2.1875"),
            assists_per_match=Decimal("1.0833"),
            goal_contributions_per_match=Decimal("3.2708"),
            points_per_match=Decimal("2.1250"),
            match_points=102,
            bonus_points=1,
            friendly_points=4,
            referee_count=7,
            yellow_cards=1,
            red_cards=1,
            own_goals=1,
        )
        response = self.client.get(
            reverse("team:player_detail", args=[player.pk])
        )
        self.assertEqual(response.status_code, 200)
        for text in (
            "天华",
            "绿衣 10 号",
            "基础数据",
            "赛季战绩",
            "场均数据",
            "比赛分与纪律",
            "45.8%",
            "90.6%",
            "64.6%",
            "2.19",
            "1.08",
            "3.27",
            "2.13",
            "102",
            "157",
            "比赛分",
            "执裁次数",
            "黄牌",
            "红牌",
            "乌龙球",
            "编辑基础信息",
            "返回球员库",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_detail_shows_unavailable_and_empty_markers(self):
        player = Player.objects.create(name="红光", number=56)
        response = self.client.get(
            reverse("team:player_detail", args=[player.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "暂无")
        self.assertContains(response, "<dd>—</dd>", html=False)
        self.assertNotContains(response, "0.0%")

    def test_detail_404(self):
        response = self.client.get(
            reverse("team:player_detail", args=[999999])
        )
        self.assertEqual(response.status_code, 404)


class MatchSetupViewTests(TestCase):
    def setUp(self):
        self.players = make_players(20)

    def test_create_match_valid(self):
        participants = self.players[:18]
        response = self.client.post(
            reverse("team:match_create"), setup_payload(participants)
        )
        match = Match.objects.get()
        self.assertRedirects(
            response, reverse("team:match_board", args=[match.pk])
        )
        self.assertEqual(match.title, "周末队内对抗赛")
        self.assertEqual(match.date, MATCH_DATE)
        self.assertEqual(match.red_count, 9)
        self.assertEqual(match.green_count, 9)
        self.assertEqual(match.red_formation, "3-3-2")
        self.assertEqual(match.green_formation, "2-3-3")
        self.assertEqual(match.red_color, "#e53935")
        self.assertEqual(match.green_color, "#2e7d32")
        self.assertEqual(
            set(match.participants.values_list("pk", flat=True)),
            {player.pk for player in participants},
        )
        self.assertEqual(match.lineup, {"red": {}, "green": {}})

    def test_create_match_get_initial_defaults(self):
        response = self.client.get(reverse("team:match_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="setup-form"')
        form = response.context["form"]
        self.assertEqual(form.initial["red_count"], 11)
        self.assertEqual(form.initial["green_count"], 11)
        self.assertEqual(form.initial["red_formation"], "4-4-2")
        self.assertEqual(form.initial["green_formation"], "4-3-3")

    def test_create_match_with_match_time(self):
        response = self.client.post(
            reverse("team:match_create"),
            setup_payload(self.players[:18], match_time="19:30"),
        )
        match = Match.objects.get()
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        self.assertEqual(match.match_time, time(19, 30))

        board = self.client.get(reverse("team:match_board", args=[match.pk]))
        self.assertEqual(board.context["board_payload"]["matchTime"], "19:30")
        self.assertContains(board, 'id="pitch-time-suffix"> 19:30</span>')
        self.assertContains(board, 'class="pitch-time-tag"')
        self.assertContains(board, 'id="pitch-date-value">2026-12-18</span>')

        setup = self.client.get(reverse("team:match_setup", args=[match.pk]))
        self.assertContains(setup, 'value="19:30"')

    def test_create_match_without_time_ok(self):
        response = self.client.post(
            reverse("team:match_create"),
            setup_payload(self.players[:18], match_time=""),
        )
        match = Match.objects.get()
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        self.assertIsNone(match.match_time)
        board = self.client.get(reverse("team:match_board", args=[match.pk]))
        self.assertEqual(board.context["board_payload"]["matchTime"], "")
        self.assertContains(board, 'id="pitch-time-tag"')
        self.assertContains(board, 'id="pitch-date-value">2026-12-18</span>')
        self.assertNotContains(board, "未设置")

    def test_edit_match_time_updates_and_clears(self):
        p = self.players[:18]
        match = create_match(
            p, lineup={"red": {"0": p[0].pk}, "green": {}}
        )
        url = reverse("team:match_setup", args=[match.pk])

        response = self.client.post(
            url, setup_payload(p, match_time="20:05")
        )
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        match.refresh_from_db()
        self.assertEqual(match.match_time, time(20, 5))
        self.assertEqual(match.lineup["red"], {"0": p[0].pk})

        response = self.client.post(url, setup_payload(p, match_time=""))
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        match.refresh_from_db()
        self.assertIsNone(match.match_time)
        self.assertEqual(match.lineup["red"], {"0": p[0].pk})

    def test_invalid_match_time_rejected(self):
        response = self.client.post(
            reverse("team:match_create"),
            setup_payload(self.players[:18], match_time="25:99"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("match_time", response.context["form"].errors)
        self.assertEqual(Match.objects.count(), 0)

    def test_participant_shortage_rejected(self):
        response = self.client.post(
            reverse("team:match_create"), setup_payload(self.players[:17])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Match.objects.count(), 0)
        errors = response.context["form"].errors["participants"]
        self.assertTrue(any("还差 1 人" in error for error in errors))

    def test_formation_mismatch_rejected(self):
        cases = (
            {"red_formation": "4-4-2"},
            {"red_count": "10", "red_formation": "4-4-2"},
            {"green_formation": "4-4-2"},
        )
        for overrides in cases:
            with self.subTest(overrides=overrides):
                response = self.client.post(
                    reverse("team:match_create"),
                    setup_payload(self.players[:18], **overrides),
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(Match.objects.count(), 0)
                form = response.context["form"]
                self.assertTrue(form.errors)

    def test_invalid_counts_rejected(self):
        for count in ("8", "14", ""):
            with self.subTest(count=count):
                response = self.client.post(
                    reverse("team:match_create"),
                    setup_payload(self.players[:18], red_count=count),
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(Match.objects.count(), 0)
                self.assertIn("red_count", response.context["form"].errors)

    def test_color_rules(self):
        response = self.client.post(
            reverse("team:match_create"),
            setup_payload(self.players[:18], green_color="#e53935"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("green_color", response.context["form"].errors)
        self.assertEqual(Match.objects.count(), 0)

        response = self.client.post(
            reverse("team:match_create"),
            setup_payload(self.players[:18], red_color="red"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("red_color", response.context["form"].errors)
        self.assertEqual(Match.objects.count(), 0)

    def test_edit_only_title_and_colors_keeps_lineup(self):
        p = self.players
        match = create_match(
            self.players[:18],
            lineup={
                "red": {"0": p[0].pk, "1": p[1].pk},
                "green": {"0": p[2].pk},
            },
        )
        response = self.client.post(
            reverse("team:match_setup", args=[match.pk]),
            setup_payload(
                self.players[:18],
                title="新的比赛名称",
                red_color="#1E88E5",
                green_color="#FB8C00",
            ),
        )
        self.assertRedirects(
            response, reverse("team:match_board", args=[match.pk])
        )
        match.refresh_from_db()
        self.assertEqual(match.title, "新的比赛名称")
        self.assertEqual(match.red_color, "#1e88e5")
        self.assertEqual(match.green_color, "#fb8c00")
        self.assertEqual(match.lineup["red"], {"0": p[0].pk, "1": p[1].pk})
        self.assertEqual(match.lineup["green"], {"0": p[2].pk})

    def test_edit_red_formation_change_clears_red_only(self):
        p = self.players
        match = create_match(
            self.players[:18],
            lineup={
                "red": {"0": p[0].pk, "1": p[1].pk},
                "green": {"0": p[2].pk},
            },
        )
        response = self.client.post(
            reverse("team:match_setup", args=[match.pk]),
            setup_payload(self.players[:18], red_formation="2-3-3"),
        )
        self.assertRedirects(
            response, reverse("team:match_board", args=[match.pk])
        )
        match.refresh_from_db()
        self.assertEqual(match.red_formation, "2-3-3")
        self.assertEqual(match.lineup["red"], {})
        self.assertEqual(match.lineup["green"], {"0": p[2].pk})

    def test_edit_red_count_change_clears_red_only(self):
        p = self.players
        participants = self.players[:19]
        match = create_match(
            participants,
            lineup={
                "red": {"0": p[0].pk, "1": p[1].pk},
                "green": {"0": p[2].pk},
            },
        )
        response = self.client.post(
            reverse("team:match_setup", args=[match.pk]),
            setup_payload(
                participants, red_count="10", red_formation="3-4-2"
            ),
        )
        self.assertRedirects(
            response, reverse("team:match_board", args=[match.pk])
        )
        match.refresh_from_db()
        self.assertEqual(match.red_count, 10)
        self.assertEqual(match.lineup["red"], {})
        self.assertEqual(match.lineup["green"], {"0": p[2].pk})

    def test_edit_deselect_participant_scrubs_lineup(self):
        p = self.players[:19]
        match = create_match(
            p,
            lineup={
                "red": {"0": p[0].pk, "1": p[1].pk},
                "green": {"0": p[2].pk},
            },
        )
        remaining = [player for player in p if player.pk != p[1].pk]
        response = self.client.post(
            reverse("team:match_setup", args=[match.pk]),
            setup_payload(remaining),
        )
        self.assertRedirects(
            response, reverse("team:match_board", args=[match.pk])
        )
        match.refresh_from_db()
        self.assertNotIn(p[1], match.participants.all())
        self.assertEqual(match.participants.count(), 18)
        self.assertEqual(match.lineup["red"], {"0": p[0].pk})
        self.assertEqual(match.lineup["green"], {"0": p[2].pk})

    def test_edit_invalid_post_leaves_match_unchanged(self):
        p = self.players
        original_lineup = {"red": {"0": p[0].pk}, "green": {"0": p[2].pk}}
        match = create_match(self.players[:18], lineup=original_lineup)
        response = self.client.post(
            reverse("team:match_setup", args=[match.pk]),
            setup_payload(
                self.players[:18],
                title="不会保存",
                green_color="#e53935",
            ),
        )
        self.assertEqual(response.status_code, 200)
        match.refresh_from_db()
        self.assertEqual(match.title, "周末队内对抗赛")
        self.assertEqual(match.lineup, original_lineup)
        self.assertEqual(match.participants.count(), 18)

    def test_edit_setup_get_prechecks_participants(self):
        match = create_match(self.players[:18])
        response = self.client.get(reverse("team:match_setup", args=[match.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["selected_participant_ids"],
            {player.pk for player in self.players[:18]},
        )
        self.assertContains(response, f'value="{self.players[0].pk}" checked')
        self.assertNotContains(response, f'value="{self.players[18].pk}" checked')
        self.assertContains(response, 'value="2026-12-18"')

    def test_create_match_with_12_player_new_formations(self):
        extra_players = make_players(4, start=21)
        participants = self.players + extra_players
        response = self.client.post(
            reverse("team:match_create"),
            setup_payload(
                participants,
                red_count="12",
                red_formation="5-4-2",
                green_count="12",
                green_formation="5-5-1",
            ),
        )
        match = Match.objects.get()
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        self.assertEqual(match.red_count, 12)
        self.assertEqual(match.green_count, 12)
        self.assertEqual(match.red_formation, "5-4-2")
        self.assertEqual(match.green_formation, "5-5-1")
        self.assertEqual(match.free_positions, {"red": {}, "green": {}})

    def test_create_match_with_free_formation(self):
        response = self.client.post(
            reverse("team:match_create"),
            setup_payload(self.players[:18], red_formation="free"),
        )
        match = Match.objects.get()
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        self.assertEqual(match.red_formation, "free")
        self.assertEqual(match.free_positions, {"red": {}, "green": {}})

    def test_edit_free_mode_keeps_positions_and_filters_removed_participants(self):
        p = self.players[:19]
        match = create_match(
            p,
            red_formation="free",
            lineup={
                "red": {"0": p[0].pk, "1": p[1].pk},
                "green": {"0": p[2].pk},
            },
        )
        match.free_positions = {
            "red": {
                "0": {"x": 12.5, "y": 40.0},
                "1": {"x": 30.0, "y": 60.0},
            },
            "green": {},
        }
        match.save()

        remaining = [player for player in p if player.pk != p[1].pk]
        response = self.client.post(
            reverse("team:match_setup", args=[match.pk]),
            setup_payload(remaining, red_formation="free", title="更新后的比赛"),
        )
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        match.refresh_from_db()
        self.assertEqual(match.title, "更新后的比赛")
        self.assertEqual(match.lineup["red"], {"0": p[0].pk})
        self.assertEqual(
            match.free_positions["red"], {"0": {"x": 12.5, "y": 40.0}}
        )
        self.assertEqual(match.lineup["green"], {"0": p[2].pk})
        self.assertEqual(match.free_positions["green"], {})

    def test_edit_switching_fixed_to_free_clears_team_and_positions(self):
        p = self.players[:18]
        match = create_match(
            p,
            lineup={
                "red": {"0": p[0].pk, "1": p[1].pk},
                "green": {"0": p[2].pk},
            },
        )
        response = self.client.post(
            reverse("team:match_setup", args=[match.pk]),
            setup_payload(p, red_formation="free"),
        )
        self.assertRedirects(response, reverse("team:match_board", args=[match.pk]))
        match.refresh_from_db()
        self.assertEqual(match.red_formation, "free")
        self.assertEqual(match.lineup["red"], {})
        self.assertEqual(match.lineup["green"], {"0": p[2].pk})
        self.assertEqual(match.free_positions, {"red": {}, "green": {}})


class BoardApiTests(TestCase):
    def setUp(self):
        self.players = make_players(18)
        self.match = create_match(self.players)
        self.url = reverse("team:match_lineup", args=[self.match.pk])

    def post_lineup(self, payload=None, raw=None, formations=None, free_positions=None):
        if raw is not None:
            body = raw
        else:
            request_body = {"lineup": payload}
            if formations is not None:
                request_body["formations"] = formations
            if free_positions is not None:
                request_body["freePositions"] = free_positions
            body = json.dumps(request_body)
        return self.client.post(self.url, data=body, content_type="application/json")

    def test_save_free_mode_with_positions(self):
        p = self.players
        lineup = {"red": {"0": p[0].pk, "1": p[1].pk}, "green": {"0": p[2].pk}}
        free_positions = {
            "red": {
                "0": {"x": 12.5, "y": 40.0},
                "1": {"x": 30.25, "y": 65.5},
            },
            "green": {},
        }
        response = self.post_lineup(
            lineup,
            formations={"red": "free"},
            free_positions=free_positions,
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["formations"], {"red": "free", "green": "2-3-3"})
        self.assertEqual(data["freePositions"], free_positions)
        self.match.refresh_from_db()
        self.assertEqual(self.match.red_formation, "free")
        self.assertEqual(self.match.lineup, lineup)
        self.assertEqual(self.match.free_positions, free_positions)

    def test_save_free_mode_requires_valid_positions(self):
        p = self.players
        lineup = {"red": {"0": p[0].pk}, "green": {}}
        initial = {"red": {"0": p[0].pk}, "green": {}}
        self.match.lineup = initial
        self.match.save()

        cases = [
            (None, "缺少自由站位坐标"),
            ({"red": {}}, "缺少自由站位坐标"),
            ({"red": {"0": {"x": 50.0, "y": 40.0}}}, "超出允许范围"),
            ({"red": {"0": {"x": "bad", "y": 40.0}}}, "格式不正确"),
            ({"red": {"0": "bad"}}, "格式不正确"),
            ({"red": []}, "格式不正确"),
            ({"blue": {"0": {"x": 20.0, "y": 20.0}}}, "未知队伍"),
            ("bad", "自由站位数据格式不正确"),
        ]
        for free_positions, expected in cases:
            with self.subTest(free_positions=free_positions):
                if free_positions is None:
                    response = self.post_lineup(
                        lineup, formations={"red": "free"}
                    )
                else:
                    response = self.post_lineup(
                        lineup,
                        formations={"red": "free"},
                        free_positions=free_positions,
                    )
                self.assertEqual(response.status_code, 400)
                data = response.json()
                self.assertFalse(data["ok"])
                self.assertIn(expected, "；".join(data["errors"]))
                self.match.refresh_from_db()
                self.assertEqual(self.match.red_formation, "3-3-2")
                self.assertEqual(self.match.lineup, initial)
                self.assertEqual(self.match.free_positions, {})

    def test_switching_back_to_fixed_clears_free_positions(self):
        p = self.players
        lineup = {"red": {"0": p[0].pk}, "green": {}}
        free_positions = {"red": {"0": {"x": 12.5, "y": 40.0}}, "green": {}}
        response = self.post_lineup(
            lineup, formations={"red": "free"}, free_positions=free_positions
        )
        self.assertEqual(response.status_code, 200)

        response = self.post_lineup(
            lineup, formations={"red": "3-3-2"}, free_positions=free_positions
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["freePositions"], {"red": {}, "green": {}}
        )
        self.match.refresh_from_db()
        self.assertEqual(self.match.red_formation, "3-3-2")
        self.assertEqual(self.match.free_positions, {"red": {}, "green": {}})

    def test_save_updates_keeps_and_clears_match_time(self):
        p = self.players
        lineup = {"red": {"0": p[0].pk}, "green": {}}
        response = self.client.post(
            self.url,
            data=json.dumps({"lineup": lineup, "matchTime": "19:30"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["matchTime"], "19:30")
        self.match.refresh_from_db()
        self.assertEqual(self.match.match_time, time(19, 30))

        response = self.post_lineup(lineup)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["matchTime"], "19:30")
        self.match.refresh_from_db()
        self.assertEqual(self.match.match_time, time(19, 30))

        response = self.client.post(
            self.url,
            data=json.dumps({"lineup": lineup, "matchTime": ""}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["matchTime"], "")
        self.match.refresh_from_db()
        self.assertIsNone(self.match.match_time)

    def test_invalid_match_time_rejected(self):
        for bad in ("25:00", "9:30:00", "abc", 123):
            with self.subTest(bad=bad):
                response = self.client.post(
                    self.url,
                    data=json.dumps({"lineup": {}, "matchTime": bad}),
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn(
                    "比赛时间格式不正确", "；".join(response.json()["errors"])
                )
                self.match.refresh_from_db()
                self.assertIsNone(self.match.match_time)
                self.assertEqual(self.match.lineup, {})

    def test_valid_save_round_trip(self):
        p = self.players
        payload = {
            "red": {"0": p[0].pk, "8": p[1].pk},
            "green": {"0": p[2].pk},
        }
        response = self.post_lineup(payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["lineup"], payload)
        self.match.refresh_from_db()
        self.assertEqual(self.match.lineup, payload)

    def test_save_updates_formation_and_lineup_together(self):
        p = self.players
        lineup = {"red": {"0": p[0].pk, "8": p[1].pk}, "green": {"0": p[2].pk}}
        response = self.post_lineup(lineup, formations={"red": "2-3-3"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["lineup"], lineup)
        self.assertEqual(
            data["formations"], {"red": "2-3-3", "green": "2-3-3"}
        )
        self.match.refresh_from_db()
        self.assertEqual(self.match.red_formation, "2-3-3")
        self.assertEqual(self.match.green_formation, "2-3-3")
        self.assertEqual(self.match.lineup, lineup)

    def test_save_accepts_both_formations(self):
        p = self.players
        lineup = {"red": {"0": p[0].pk}, "green": {"0": p[2].pk}}
        response = self.post_lineup(
            lineup, formations={"red": "4-3-1", "green": "3-3-2"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["formations"],
            {"red": "4-3-1", "green": "3-3-2"},
        )
        self.match.refresh_from_db()
        self.assertEqual(self.match.red_formation, "4-3-1")
        self.assertEqual(self.match.green_formation, "3-3-2")

    def test_invalid_formations_rejected_and_state_preserved(self):
        p = self.players
        initial_lineup = {"red": {"0": p[0].pk}, "green": {}}
        self.match.lineup = initial_lineup
        self.match.save()

        cases = [
            {"red": "4-4-2"},
            {"green": "4-4-2"},
            {"red": 123},
            {"red": None},
            {"blue": "2-3-3"},
        ]
        for formations in cases:
            with self.subTest(formations=formations):
                response = self.post_lineup(
                    {"red": {"0": p[1].pk}, "green": {}}, formations=formations
                )
                self.assertEqual(response.status_code, 400)
                data = response.json()
                self.assertFalse(data["ok"])
                self.assertTrue(data["errors"])
                self.match.refresh_from_db()
                self.assertEqual(self.match.red_formation, "3-3-2")
                self.assertEqual(self.match.green_formation, "2-3-3")
                self.assertEqual(self.match.lineup, initial_lineup)

        for raw in (
            json.dumps({"lineup": initial_lineup, "formations": ["bad"]}),
            json.dumps({"lineup": initial_lineup, "formations": None}),
        ):
            with self.subTest(raw=raw):
                response = self.post_lineup(raw=raw)
                self.assertEqual(response.status_code, 400)
                self.match.refresh_from_db()
                self.assertEqual(self.match.red_formation, "3-3-2")
                self.assertEqual(self.match.lineup, initial_lineup)

    def test_int_slot_keys_and_omitted_team_normalize(self):
        p = self.players
        response = self.post_lineup({"red": {0: p[0].pk}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["lineup"],
            {"red": {"0": p[0].pk}, "green": {}},
        )
        self.match.refresh_from_db()
        self.assertEqual(self.match.lineup, {"red": {"0": p[0].pk}, "green": {}})

    def test_invalid_lineups_rejected_and_existing_preserved(self):
        p = self.players
        initial = {"red": {"0": p[0].pk}, "green": {}}
        self.match.lineup = initial
        self.match.save()
        extra = Player.objects.create(name="额外球员", number=19)

        cases = {
            "cross_team_duplicate": {
                "red": {"0": p[0].pk},
                "green": {"0": p[0].pk},
            },
            "same_team_duplicate": {
                "red": {"0": p[0].pk, "1": p[0].pk},
                "green": {},
            },
            "non_participant": {"red": {"0": extra.pk}, "green": {}},
            "slot_out_of_range": {"red": {"9": p[0].pk}, "green": {}},
            "bad_player_id": {"red": {"0": "bad"}, "green": {}},
            "unknown_team": {"red": {}, "green": {}, "blue": {"0": p[0].pk}},
        }
        for name, payload in cases.items():
            with self.subTest(case=name):
                response = self.post_lineup(payload)
                self.assertEqual(response.status_code, 400)
                data = response.json()
                self.assertFalse(data["ok"])
                self.assertTrue(data["errors"])
                self.match.refresh_from_db()
                self.assertEqual(self.match.lineup, initial)

    def test_malformed_json_rejected(self):
        for raw in ("not json", json.dumps({}), json.dumps({"lineup": []})):
            with self.subTest(raw=raw):
                response = self.post_lineup(raw=raw)
                self.assertEqual(response.status_code, 400)
                data = response.json()
                self.assertFalse(data["ok"])
                self.assertTrue(data["errors"])
        self.match.refresh_from_db()
        self.assertEqual(self.match.lineup, {})

    def test_save_requires_post(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)

    def test_match_delete(self):
        response = self.client.post(
            reverse("team:match_delete", args=[self.match.pk])
        )
        self.assertRedirects(response, reverse("team:match_list"))
        self.assertFalse(Match.objects.filter(pk=self.match.pk).exists())

    def test_match_delete_requires_post(self):
        response = self.client.get(
            reverse("team:match_delete", args=[self.match.pk])
        )
        self.assertEqual(response.status_code, 405)
        self.assertTrue(Match.objects.filter(pk=self.match.pk).exists())
