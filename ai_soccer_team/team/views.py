import json
from datetime import datetime

from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods

from .colors import (
    COLOR_PRESETS,
    DEFAULT_GREEN,
    DEFAULT_RED,
    contrast_text,
)
from .deepseek import DeepSeekError, build_match_payload, generate_prediction
from .formations import (
    DEFAULT_COUNTS,
    DEFAULT_FORMATIONS,
    FREE_FORMATION,
    FREE_POSITION_BOUNDS,
    PLAYER_COUNTS,
    TEAM_KEYS,
    TEAM_NAMES,
    default_free_coordinates,
    formation_label,
    formations_for_count,
    get_slots,
    is_free_formation,
    is_valid_formation,
)
from .excel_import import RosterImportError, import_roster, parse_roster_excel
from .forms import DeepSeekSettingsForm, MatchSetupForm, PlayerForm
from .models import AppSetting, Match, Player
from .services import (
    empty_free_positions,
    empty_lineup,
    match_counts,
    match_formations,
    preserve_free_positions,
    preserve_lineup,
    sanitize_free_positions,
    sanitize_match_lineup,
    scrub_player,
    validate_free_positions,
    validate_match_lineup,
)


def home(request):
    return redirect("team:match_list")


# ---------- 球员库 ----------


def player_list(request):
    players = list(Player.objects.all())
    summary = {
        "count": len(players),
        "goals": sum(player.goals for player in players),
        "assists": sum(player.assists for player in players),
        "appearances": sum(player.appearances for player in players),
    }
    return render(
        request, "team/players.html", {"players": players, "summary": summary}
    )


def _player_form_view(request, player=None):
    is_edit = player is not None
    if request.method == "POST":
        form = PlayerForm(request.POST, instance=player)
        if form.is_valid():
            saved = form.save()
            action = "已更新" if is_edit else "已添加"
            messages.success(request, f"{action}球员 {saved.number}号 {saved.name}。")
            return redirect("team:player_list")
    else:
        initial = None if is_edit else {"goals": 0, "assists": 0}
        form = PlayerForm(instance=player, initial=initial)
    return render(
        request,
        "team/player_form.html",
        {"form": form, "player": player, "is_edit": is_edit},
    )


def player_create(request):
    return _player_form_view(request)


def player_edit(request, pk):
    player = get_object_or_404(Player, pk=pk)
    return _player_form_view(request, player)


def player_detail(request, pk):
    player = get_object_or_404(Player, pk=pk)
    return render(request, "team/player_detail.html", {"player": player})


@require_POST
def player_delete(request, pk):
    player = get_object_or_404(Player, pk=pk)
    label = str(player)
    related_count = player.matches.count()
    scrub_player(player)
    if related_count:
        messages.success(
            request, f"已删除 {label}，并从 {related_count} 场比赛的名单与阵容中移除。"
        )
    else:
        messages.success(request, f"已删除 {label}。")
    return redirect("team:player_list")


@require_POST
def player_stats(request, pk):
    player = get_object_or_404(Player, pk=pk)
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    field = request.POST.get("field")
    raw_delta = request.POST.get("delta")

    if field not in ("goals", "assists", "appearances") or raw_delta not in ("1", "-1"):
        if is_ajax:
            return JsonResponse({"ok": False, "error": "统计更新参数不正确。"}, status=400)
        messages.error(request, "统计更新参数不正确。")
        return redirect("team:player_list")

    delta = int(raw_delta)
    guard = {f"{field}__gte": 1 if delta < 0 else 0}
    with transaction.atomic():
        updated = Player.objects.filter(pk=player.pk, **guard).update(
            **{field: F(field) + delta}
        )
    player.refresh_from_db()
    value = getattr(player, field)

    if not updated:
        message = "数值已经不能更低了。"
        if is_ajax:
            return JsonResponse(
                {"ok": False, "error": message, "field": field, "value": value},
                status=409,
            )
        messages.error(request, message)
        return redirect("team:player_list")

    if is_ajax:
        return JsonResponse({"ok": True, "field": field, "value": value})

    verbose_name = Player._meta.get_field(field).verbose_name
    messages.success(request, f"已更新 {player.name} 的{verbose_name}为 {value}。")
    return redirect("team:player_list")


MAX_IMPORT_FILE_SIZE = 5 * 1024 * 1024
MAX_DISPLAYED_IMPORT_ERRORS = 20


def player_import(request):
    errors = []
    if request.method == "POST":
        mode = request.POST.get("mode")
        upload = request.FILES.get("file")

        if mode not in ("append", "overwrite"):
            errors.append("请选择导入方式：续增导入或覆盖导入。")
        if upload is None:
            errors.append("请选择要导入的 Excel 文件。")
        elif not (upload.name or "").lower().endswith(".xlsx"):
            errors.append("仅支持 .xlsx 格式的 Excel 文件。")
        elif upload.size > MAX_IMPORT_FILE_SIZE:
            errors.append("文件不能超过 5MB。")

        if not errors:
            try:
                records = parse_roster_excel(upload)
                result = import_roster(records, mode)
            except RosterImportError as exc:
                errors.extend(exc.errors)
            else:
                if mode == "overwrite":
                    message = (
                        f"覆盖导入完成：共读取 {result['processed']} 行，新增 {result['created']} 名，"
                        f"更新同名球员 {result['updated']} 名，移除 {result['removed']} 名原有球员。"
                    )
                    if result["removed"]:
                        message += "被移除球员已从相关比赛的名单与阵容中清理。"
                else:
                    message = (
                        f"续增导入完成：共读取 {result['processed']} 行，新增 {result['created']} 名，"
                        f"更新同名球员 {result['updated']} 名，其他现有球员保持不变。"
                    )
                messages.success(request, message)
                return redirect("team:player_list")

    context = {
        "errors": errors[:MAX_DISPLAYED_IMPORT_ERRORS],
        "error_total": len(errors),
        "error_remaining": max(len(errors) - MAX_DISPLAYED_IMPORT_ERRORS, 0),
        "player_count": Player.objects.count(),
        "match_count": Match.objects.count(),
    }
    return render(request, "team/player_import.html", context)


# ---------- 比赛列表与设置 ----------


def _build_match_card(match):
    participants = list(match.participants.all())
    participant_ids = {player.pk for player in participants}
    cleaned = sanitize_match_lineup(match, participant_ids=participant_ids)
    red_filled = len(cleaned["red"])
    green_filled = len(cleaned["green"])
    setup_valid = all(
        is_valid_formation(
            getattr(match, f"{team}_count"), getattr(match, f"{team}_formation")
        )
        for team in TEAM_KEYS
    )
    complete = (
        setup_valid
        and red_filled == match.red_count
        and green_filled == match.green_count
    )
    return {
        "match": match,
        "participant_count": len(participants),
        "red_filled": red_filled,
        "green_filled": green_filled,
        "red_percent": round(red_filled / match.red_count * 100) if match.red_count else 0,
        "green_percent": round(green_filled / match.green_count * 100)
        if match.green_count
        else 0,
        "bench_count": max(len(participants) - red_filled - green_filled, 0),
        "red_text_color": contrast_text(match.red_color),
        "green_text_color": contrast_text(match.green_color),
        "complete": complete,
        "setup_valid": setup_valid,
    }


@never_cache
@require_http_methods(["GET", "POST"])
def settings_page(request):
    app_setting = AppSetting.load()
    if request.method == "POST":
        form = DeepSeekSettingsForm(request.POST)
        if form.is_valid():
            new_key = form.cleaned_data["api_key"]
            clear_key = form.cleaned_data["clear_key"]
            if clear_key:
                app_setting.deepseek_api_key = ""
                app_setting.save(update_fields=["deepseek_api_key", "updated_at"])
                messages.success(request, "已清除 DeepSeek API Key。")
            elif new_key:
                app_setting.deepseek_api_key = new_key
                app_setting.save(update_fields=["deepseek_api_key", "updated_at"])
                messages.success(request, "DeepSeek API Key 已保存。")
            elif app_setting.deepseek_api_key:
                messages.info(request, "未填写新的 API Key，已保留当前配置。")
            else:
                messages.info(request, "未填写 API Key，当前仍未配置。")
            return redirect("team:settings")
    else:
        form = DeepSeekSettingsForm()

    context = {
        "form": form,
        "has_api_key": bool(app_setting.deepseek_api_key.strip()),
        "masked_api_key": app_setting.masked_api_key(),
    }
    return render(request, "team/settings.html", context)


def match_list(request):
    matches = Match.objects.prefetch_related("participants").all()
    cards = [_build_match_card(match) for match in matches]
    return render(request, "team/match_list.html", {"cards": cards})


def _setup_initial(match):
    if match is not None:
        return {
            "title": match.title,
            "date": match.date,
            "match_time": match.match_time,
            "participants": list(match.participants.values_list("pk", flat=True)),
            "red_count": match.red_count,
            "red_formation": match.red_formation,
            "red_color": match.red_color,
            "green_count": match.green_count,
            "green_formation": match.green_formation,
            "green_color": match.green_color,
        }
    return {
        "title": "队内对抗赛",
        "date": timezone.localdate(),
        "match_time": None,
        "red_count": DEFAULT_COUNTS["red"],
        "red_formation": DEFAULT_FORMATIONS["red"],
        "red_color": DEFAULT_RED,
        "green_count": DEFAULT_COUNTS["green"],
        "green_formation": DEFAULT_FORMATIONS["green"],
        "green_color": DEFAULT_GREEN,
    }


def match_setup(request, pk=None):
    match = (
        get_object_or_404(Match.objects.prefetch_related("participants"), pk=pk)
        if pk is not None
        else None
    )
    editing = match is not None

    if request.method == "POST":
        form = MatchSetupForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            participants = list(data["participants"])
            new_counts = {"red": data["red_count"], "green": data["green_count"]}
            new_formations = {
                "red": data["red_formation"],
                "green": data["green_formation"],
            }
            participant_ids = {player.pk for player in participants}

            if match is None:
                match = Match(
                    title=data["title"],
                    date=data["date"],
                    match_time=data["match_time"],
                    red_count=new_counts["red"],
                    green_count=new_counts["green"],
                    red_formation=new_formations["red"],
                    green_formation=new_formations["green"],
                    red_color=data["red_color"],
                    green_color=data["green_color"],
                    lineup=empty_lineup(),
                    free_positions=empty_free_positions(),
                )
                match.save()
                match.participants.set(participants)
                messages.success(request, "比赛已创建，开始排阵吧。")
            else:
                old_counts = match_counts(match)
                old_formations = match_formations(match)
                old_free_positions = match.free_positions
                new_lineup = preserve_lineup(
                    match.lineup,
                    old_counts,
                    old_formations,
                    new_counts,
                    new_formations,
                    participant_ids,
                )
                match.title = data["title"]
                match.date = data["date"]
                match.match_time = data["match_time"]
                match.red_count = new_counts["red"]
                match.green_count = new_counts["green"]
                match.red_formation = new_formations["red"]
                match.green_formation = new_formations["green"]
                match.red_color = data["red_color"]
                match.green_color = data["green_color"]
                match.lineup = new_lineup
                match.free_positions = preserve_free_positions(
                    old_free_positions,
                    old_counts,
                    old_formations,
                    new_counts,
                    new_formations,
                    new_lineup,
                )
                match.save()
                match.participants.set(participants)
                messages.success(request, "比赛设置已更新。")
            return redirect("team:match_board", pk=match.pk)
    else:
        form = MatchSetupForm(initial=_setup_initial(match))

    players = list(Player.objects.all())
    if form.is_bound:
        selected_participant_ids = set()
        for raw_value in request.POST.getlist("participants"):
            try:
                selected_participant_ids.add(int(raw_value))
            except (TypeError, ValueError):
                continue
    else:
        selected_participant_ids = set(form.initial.get("participants", []))

    has_lineup = False
    if match is not None:
        safe_lineup = sanitize_match_lineup(match)
        has_lineup = any(safe_lineup[team] for team in TEAM_KEYS)

    def _int_or_zero(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    required_players = _int_or_zero(form["red_count"].value()) + _int_or_zero(
        form["green_count"].value()
    )

    context = {
        "form": form,
        "editing": editing,
        "match": match,
        "players": players,
        "has_lineup": has_lineup,
        "selected_participant_ids": selected_participant_ids,
        "required_players": required_players,
        "color_presets": COLOR_PRESETS,
        "formations_data": {
            str(count): formations_for_count(count, include_free=True)
            for count in PLAYER_COUNTS
        },
    }
    return render(request, "team/match_setup.html", context)


# ---------- 排阵看板 ----------


def match_board(request, pk):
    match = get_object_or_404(Match.objects.prefetch_related("participants"), pk=pk)

    setup_valid = all(
        is_valid_formation(
            getattr(match, f"{team}_count"), getattr(match, f"{team}_formation")
        )
        for team in TEAM_KEYS
    )
    if not setup_valid:
        messages.warning(request, "当前阵型配置已不可用，请重新选择人数和阵型。")
        return redirect("team:match_setup", pk=match.pk)

    participants = list(match.participants.all())
    participant_ids = {player.pk for player in participants}
    counts = match_counts(match)
    formations_map = match_formations(match)
    cleaned = sanitize_match_lineup(match, participant_ids=participant_ids)
    cleaned_free = sanitize_free_positions(
        match.free_positions, cleaned, counts, formations_map, fill_defaults=True
    )
    if cleaned != match.lineup or cleaned_free != match.free_positions:
        match.lineup = cleaned
        match.free_positions = cleaned_free
        match.save(update_fields=["lineup", "free_positions", "updated_at"])

    teams_payload = {}
    formation_options = {}
    for team in TEAM_KEYS:
        count = getattr(match, f"{team}_count")
        formation = getattr(match, f"{team}_formation")
        color = getattr(match, f"{team}_color")
        selectable_formations = formations_for_count(count, include_free=True)
        formation_options[team] = [
            {"value": name, "label": formation_label(name)}
            for name in selectable_formations
        ]
        formation_names = formations_for_count(count)
        formation_slots = {
            name: get_slots(count, name, team) for name in formation_names
        }
        free_defaults = {
            str(slot["index"]): {"x": slot["x"], "y": slot["y"]}
            for slot in default_free_coordinates(count, team)
        }
        teams_payload[team] = {
            "name": TEAM_NAMES[team],
            "count": count,
            "formation": formation,
            "formations": selectable_formations,
            "color": color,
            "textColor": contrast_text(color),
            "slots": formation_slots.get(formation, []),
            "formationSlots": formation_slots,
            "freeBounds": FREE_POSITION_BOUNDS[team],
            "freeDefaults": free_defaults,
        }

    board_payload = {
        "saveUrl": reverse("team:match_lineup", args=[match.pk]),
        "predictUrl": reverse("team:match_predict", args=[match.pk]),
        "matchTime": match.match_time.strftime("%H:%M") if match.match_time else "",
        "matchDate": match.date.strftime("%Y-%m-%d"),
        "teams": teams_payload,
        "players": {
            str(player.pk): {
                "id": player.pk,
                "name": player.name,
                "number": player.number,
            }
            for player in participants
        },
        "initialLineup": cleaned,
        "initialFreePositions": cleaned_free,
        "freeFormation": FREE_FORMATION,
    }

    context = {
        "match": match,
        "participant_count": len(participants),
        "red_text_color": contrast_text(match.red_color),
        "green_text_color": contrast_text(match.green_color),
        "formation_options": formation_options,
        "board_payload": board_payload,
    }
    return render(request, "team/match_board.html", context)


@require_POST
def match_lineup(request, pk):
    match = get_object_or_404(Match.objects.prefetch_related("participants"), pk=pk)

    try:
        body = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse(
            {"ok": False, "errors": ["请求数据不是合法的 JSON。"]}, status=400
        )

    if not isinstance(body, dict) or "lineup" not in body:
        return JsonResponse({"ok": False, "errors": ["缺少阵容数据。"]}, status=400)

    counts = match_counts(match)
    effective_formations = match_formations(match)
    if "formations" in body:
        raw_formations = body["formations"]
        if not isinstance(raw_formations, dict):
            return JsonResponse(
                {"ok": False, "errors": ["阵型数据格式不正确。"]}, status=400
            )
        if any(team not in TEAM_KEYS for team in raw_formations):
            return JsonResponse(
                {"ok": False, "errors": ["阵型数据包含未知队伍。"]}, status=400
            )
        formation_errors = []
        for team in TEAM_KEYS:
            if team not in raw_formations:
                continue
            formation = raw_formations[team]
            if not is_valid_formation(counts[team], formation):
                formation_errors.append(
                    f"{TEAM_NAMES[team]}的阵型不属于 {counts[team]} 人制，请重新选择。"
                )
                continue
            effective_formations[team] = formation
        if formation_errors:
            return JsonResponse(
                {"ok": False, "errors": formation_errors}, status=400
            )

    cleaned, errors = validate_match_lineup(
        match, body["lineup"], formations=effective_formations
    )
    if errors:
        return JsonResponse({"ok": False, "errors": errors}, status=400)

    cleaned_free, free_errors = validate_free_positions(
        body.get("freePositions"), cleaned, counts, effective_formations
    )
    if free_errors:
        return JsonResponse({"ok": False, "errors": free_errors}, status=400)

    new_match_time = match.match_time
    if "matchTime" in body:
        raw_match_time = body["matchTime"]
        if raw_match_time in (None, ""):
            new_match_time = None
        elif isinstance(raw_match_time, str):
            try:
                new_match_time = datetime.strptime(
                    raw_match_time.strip(), "%H:%M"
                ).time()
            except ValueError:
                return JsonResponse(
                    {
                        "ok": False,
                        "errors": ["比赛时间格式不正确，请使用 HH:MM 格式。"],
                    },
                    status=400,
                )
        else:
            return JsonResponse(
                {"ok": False, "errors": ["比赛时间格式不正确，请使用 HH:MM 格式。"]},
                status=400,
            )

    match.lineup = cleaned
    match.free_positions = cleaned_free
    match.match_time = new_match_time
    match.red_formation = effective_formations["red"]
    match.green_formation = effective_formations["green"]
    match.save(
        update_fields=[
            "lineup",
            "free_positions",
            "match_time",
            "red_formation",
            "green_formation",
            "updated_at",
        ]
    )
    return JsonResponse(
        {
            "ok": True,
            "lineup": cleaned,
            "formations": effective_formations,
            "freePositions": cleaned_free,
            "matchTime": new_match_time.strftime("%H:%M")
            if new_match_time
            else "",
        }
    )


@require_POST
def match_predict(request, pk):
    match = get_object_or_404(Match.objects.prefetch_related("participants"), pk=pk)
    setup_valid = all(
        is_valid_formation(
            getattr(match, f"{team}_count"), getattr(match, f"{team}_formation")
        )
        for team in TEAM_KEYS
    )
    if not setup_valid:
        return JsonResponse(
            {"ok": False, "error": "当前阵型配置不可用，请重新设置后再预测。"},
            status=400,
        )

    participants = list(match.participants.all())
    participant_ids = {player.pk for player in participants}
    lineup = sanitize_match_lineup(match, participant_ids=participant_ids)

    missing_parts = []
    red_missing = match.red_count - len(lineup["red"])
    green_missing = match.green_count - len(lineup["green"])
    if red_missing > 0:
        missing_parts.append(f"红队还差 {red_missing} 人")
    if green_missing > 0:
        missing_parts.append(f"绿队还差 {green_missing} 人")
    if missing_parts:
        return JsonResponse(
            {
                "ok": False,
                "error": "双方阵容必须全部排满才能预测："
                + "、".join(missing_parts)
                + "。",
            },
            status=400,
        )

    api_key = AppSetting.load().deepseek_api_key.strip()
    if not api_key:
        return JsonResponse(
            {
                "ok": False,
                "error": "尚未配置 DeepSeek API Key，请先前往「设置」页面填写并保存。",
                "settings_url": reverse("team:settings"),
            },
            status=400,
        )

    participants_by_id = {player.pk: player for player in participants}
    match_payload = build_match_payload(match, lineup, participants_by_id)
    try:
        prediction = generate_prediction(api_key, match_payload)
    except DeepSeekError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=502)

    return JsonResponse(
        {
            "ok": True,
            "prediction": prediction,
            "meta": {
                "red_filled": len(lineup["red"]),
                "green_filled": len(lineup["green"]),
                "red_count": match.red_count,
                "green_count": match.green_count,
            },
        }
    )


@require_POST
def match_delete(request, pk):
    match = get_object_or_404(Match, pk=pk)
    title = match.title
    match.delete()
    messages.success(request, f"已删除比赛「{title}」。")
    return redirect("team:match_list")
