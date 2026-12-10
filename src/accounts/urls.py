from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.PostDashboardView.as_view(), name="dashboard"),
    path("profile/", views.AccountProfileView.as_view(), name="profile"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.BlogLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path(
        "digest/unsubscribe/<str:token>/",
        views.WeeklyDigestUnsubscribeView.as_view(),
        name="digest-unsubscribe",
    ),
    path(
        "password-reset/",
        views.BlogPasswordResetView.as_view(),
        name="password-reset",
    ),
    path(
        "password-reset/done/",
        views.BlogPasswordResetDoneView.as_view(),
        name="password-reset-done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        views.BlogPasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path(
        "password-reset/complete/",
        views.BlogPasswordResetCompleteView.as_view(),
        name="password-reset-complete",
    ),
    path("posts/new/", views.PostCreateView.as_view(), name="post-create"),
    path("series/new/", views.SeriesCreateView.as_view(), name="series-create"),
    path(
        "posts/<int:pk>/edit/",
        views.PostUpdateView.as_view(),
        name="post-edit",
    ),
    path(
        "posts/<int:pk>/delete/",
        views.PostDeleteView.as_view(),
        name="post-delete",
    ),
    path(
        "posts/<int:pk>/preview/",
        views.PostPreviewView.as_view(),
        name="post-preview",
    ),
]
