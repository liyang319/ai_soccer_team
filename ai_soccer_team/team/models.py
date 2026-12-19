from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .colors import DEFAULT_GREEN, DEFAULT_RED
from .formations import DEFAULT_COUNTS, DEFAULT_FORMATIONS, PLAYER_COUNTS, formation_label


class Player(models.Model):
    name = models.CharField("姓名", max_length=50, unique=True)
    number = models.PositiveSmallIntegerField(
        "号码",
        validators=[MinValueValidator(1), MaxValueValidator(99)],
    )
    goals = models.PositiveIntegerField("进球", default=0)
    assists = models.PositiveIntegerField("助攻", default=0)
    appearances = models.PositiveIntegerField("出场", default=0)
    note = models.CharField("备注", max_length=100, blank=True, default="")
    wins = models.PositiveIntegerField("胜", default=0)
    draws = models.PositiveIntegerField("平", default=0)
    losses = models.PositiveIntegerField("负", default=0)
    points = models.PositiveIntegerField("积分", default=0)
    points_rank = models.PositiveSmallIntegerField(
        "积分排名", null=True, blank=True
    )
    win_rate = models.DecimalField(
        "胜率", max_digits=7, decimal_places=4, null=True, blank=True
    )
    attendance_rate = models.DecimalField(
        "出勤率", max_digits=7, decimal_places=4, null=True, blank=True
    )
    unbeaten_rate = models.DecimalField(
        "不败率", max_digits=7, decimal_places=4, null=True, blank=True
    )
    goal_contributions = models.PositiveIntegerField("参与进球", default=0)
    goals_per_match = models.DecimalField(
        "场均进球", max_digits=7, decimal_places=4, null=True, blank=True
    )
    assists_per_match = models.DecimalField(
        "场均助攻", max_digits=7, decimal_places=4, null=True, blank=True
    )
    goal_contributions_per_match = models.DecimalField(
        "场均参与进球", max_digits=7, decimal_places=4, null=True, blank=True
    )
    points_per_match = models.DecimalField(
        "场均积分", max_digits=7, decimal_places=4, null=True, blank=True
    )
    match_points = models.PositiveIntegerField("比赛分", default=0)
    bonus_points = models.PositiveIntegerField("加分", default=0)
    friendly_points = models.PositiveIntegerField("友谊赛分", default=0)
    referee_count = models.PositiveIntegerField("执裁次数", default=0)
    yellow_cards = models.PositiveIntegerField("黄牌", default=0)
    red_cards = models.PositiveIntegerField("红牌", default=0)
    own_goals = models.PositiveIntegerField("乌龙球", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["number", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(number__gte=1, number__lte=99),
                name="player_number_range",
            ),
            models.CheckConstraint(
                condition=models.Q(goals__gte=0),
                name="player_goals_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(assists__gte=0),
                name="player_assists_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(appearances__gte=0),
                name="player_appearances_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.number}号 {self.name}"

    def get_absolute_url(self):
        return reverse("team:player_list")


class Match(models.Model):
    title = models.CharField("比赛名称", max_length=100)
    date = models.DateField("比赛日期", default=timezone.localdate)
    match_time = models.TimeField("比赛时间", null=True, blank=True)
    participants = models.ManyToManyField(
        Player, blank=True, related_name="matches", verbose_name="参赛球员"
    )
    red_count = models.PositiveSmallIntegerField("红队人数", default=DEFAULT_COUNTS["red"])
    green_count = models.PositiveSmallIntegerField(
        "绿队人数", default=DEFAULT_COUNTS["green"]
    )
    red_formation = models.CharField(
        "红队阵型", max_length=20, default=DEFAULT_FORMATIONS["red"]
    )
    green_formation = models.CharField(
        "绿队阵型", max_length=20, default=DEFAULT_FORMATIONS["green"]
    )
    red_color = models.CharField("红队队服颜色", max_length=7, default=DEFAULT_RED)
    green_color = models.CharField("绿队队服颜色", max_length=7, default=DEFAULT_GREEN)
    lineup = models.JSONField("阵容", default=dict, blank=True)
    free_positions = models.JSONField("自由站位", default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(red_count__gte=min(PLAYER_COUNTS))
                & models.Q(red_count__lte=max(PLAYER_COUNTS)),
                name="match_red_count_range",
            ),
            models.CheckConstraint(
                condition=models.Q(green_count__gte=min(PLAYER_COUNTS))
                & models.Q(green_count__lte=max(PLAYER_COUNTS)),
                name="match_green_count_range",
            ),
        ]

    def __str__(self):
        return f"{self.date} {self.title}"

    def get_absolute_url(self):
        return reverse("team:match_board", args=[self.pk])

    @property
    def red_formation_label(self):
        return formation_label(self.red_formation)

    @property
    def green_formation_label(self):
        return formation_label(self.green_formation)


class AppSetting(models.Model):
    deepseek_api_key = models.CharField(
        "DeepSeek API Key", max_length=255, blank=True, default=""
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "应用设置"
        verbose_name_plural = "应用设置"

    def __str__(self):
        return "应用设置"

    @classmethod
    def load(cls):
        setting, _ = cls.objects.get_or_create(pk=1)
        return setting

    def masked_api_key(self):
        key = self.deepseek_api_key.strip()
        if not key:
            return ""
        if len(key) < 12:
            return "••••••••"
        return f"{key[:3]}••••••{key[-4:]}"
