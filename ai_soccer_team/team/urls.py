from django.urls import path

from . import views

app_name = "team"

urlpatterns = [
    path("", views.home, name="home"),
    path("players/", views.player_list, name="player_list"),
    path("players/new/", views.player_create, name="player_create"),
    path("players/import/", views.player_import, name="player_import"),
    path("players/<int:pk>/", views.player_detail, name="player_detail"),
    path("players/<int:pk>/edit/", views.player_edit, name="player_edit"),
    path("players/<int:pk>/delete/", views.player_delete, name="player_delete"),
    path("players/<int:pk>/stats/", views.player_stats, name="player_stats"),
    path("matches/", views.match_list, name="match_list"),
    path("matches/new/", views.match_setup, name="match_create"),
    path("matches/<int:pk>/setup/", views.match_setup, name="match_setup"),
    path("matches/<int:pk>/lineup/", views.match_lineup, name="match_lineup"),
    path("matches/<int:pk>/predict/", views.match_predict, name="match_predict"),
    path("matches/<int:pk>/delete/", views.match_delete, name="match_delete"),
    path("matches/<int:pk>/", views.match_board, name="match_board"),
    path("settings/", views.settings_page, name="settings"),
]
