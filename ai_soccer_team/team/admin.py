from django.contrib import admin

from .models import Match, Player


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "name",
        "wins",
        "draws",
        "losses",
        "points",
        "points_rank",
        "goals",
        "assists",
        "appearances",
        "note",
    )
    search_fields = ("name",)
    ordering = ("number",)


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "date",
        "red_count",
        "red_formation",
        "green_count",
        "green_formation",
    )
    filter_horizontal = ("participants",)
