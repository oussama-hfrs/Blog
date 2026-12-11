"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path, reverse_lazy
from django.views.generic import RedirectView

from accounts.views import (
    FollowingPostListView,
    FollowToggleView,
    NotificationListView,
    NotificationMarkAllReadView,
    NotificationMarkReadView,
    PostCreateView,
    PostDashboardView,
    ProfileSettingsView,
    PublicProfileView,
)
from comments.views import (
    ModerationActionView,
    ModerationQueueView,
    ReportCreateView,
)
from posts.feeds import LatestPostsFeed
from posts.seo import robots_txt
from posts.sitemaps import (
    CategorySitemap,
    PostSitemap,
    SeriesSitemap,
    StaticPageSitemap,
    TagSitemap,
)

sitemaps = {
    "posts": PostSitemap,
    "categories": CategorySitemap,
    "tags": TagSitemap,
    "series": SeriesSitemap,
    "pages": StaticPageSitemap,
}

urlpatterns = [
    path("admin/", admin.site.urls),
    path("feed/", LatestPostsFeed(), name="feed"),
    path(
        "feed/<str:language_code>/",
        LatestPostsFeed(),
        name="language-feed",
    ),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("robots.txt", robots_txt, name="robots"),
    path("i18n/", include("django.conf.urls.i18n")),
    path("", RedirectView.as_view(url=reverse_lazy("posts:home"), permanent=False)),
]

urlpatterns += i18n_patterns(
    path("submit/", PostCreateView.as_view(submission_mode=True), name="submit_post"),
    path("my-posts/", PostDashboardView.as_view(), name="my_posts"),
    path("following/", FollowingPostListView.as_view(), name="following"),
    path("notifications/", NotificationListView.as_view(), name="notifications"),
    path(
        "notifications/read-all/",
        NotificationMarkAllReadView.as_view(),
        name="notifications-read-all",
    ),
    path(
        "notifications/<int:pk>/read/",
        NotificationMarkReadView.as_view(),
        name="notification-read",
    ),
    path(
        "u/<str:username>/follow/",
        FollowToggleView.as_view(),
        name="follow-toggle",
    ),
    path("u/<str:username>/", PublicProfileView.as_view(), name="public_profile"),
    path(
        "settings/profile/",
        ProfileSettingsView.as_view(),
        name="profile_settings",
    ),
    path("moderation/", ModerationQueueView.as_view(), name="moderation_queue"),
    path(
        "moderation/reports/<int:report_id>/",
        ModerationActionView.as_view(),
        name="moderation_action",
    ),
    path(
        "reports/posts/<int:pk>/",
        ReportCreateView.as_view(content_kind="post"),
        name="report_post",
    ),
    path(
        "reports/comments/<int:pk>/",
        ReportCreateView.as_view(content_kind="comment"),
        name="report_comment",
    ),
    path("accounts/", include("accounts.urls")),
    path("comments/", include("comments.urls")),
    path("", include("posts.urls")),
    prefix_default_language=True,
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
