from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health_view, name="health"),
    path("auth/signup", views.signup_view, name="auth-signup"),
    path("auth/login", views.login_view, name="auth-login"),
    path("auth/me", views.me_view, name="auth-me"),
    path("auth/logout", views.logout_view, name="auth-logout"),
    path("matches", views.matches_list_view, name="matches-list"),
    path("matches/<slug:match_id>", views.match_detail_view, name="match-detail"),
    path("matches/<slug:match_id>/balls", views.match_balls_view, name="match-balls"),
    path("matches/<slug:match_id>/predictions", views.match_predictions_view, name="match-predictions"),
    path("matches/<slug:match_id>/leaderboard", views.match_leaderboard_view, name="match-leaderboard"),
    path("matches/<slug:match_id>/chat", views.match_chat_view, name="match-chat"),
    path("matches/<slug:match_id>/ask", views.match_ask_view, name="match-ask"),
    path("matches/<slug:match_id>/simulate", views.match_simulate_view, name="match-simulate"),
]
