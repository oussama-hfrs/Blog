from django.contrib.sitemaps.views import sitemap
from django.urls import path
from django.views.generic import RedirectView

from . import views
from .feeds import LatestPostsFeed
from .seo import robots_txt
from .sitemaps import (
    CategorySitemap,
    PostSitemap,
    SeriesSitemap,
    StaticPageSitemap,
    TagSitemap,
)

app_name = "posts"

sitemaps = {
    "posts": PostSitemap,
    "categories": CategorySitemap,
    "tags": TagSitemap,
    "series": SeriesSitemap,
    "pages": StaticPageSitemap,
}

urlpatterns = [
    path("", views.PostListView.as_view(), name="home"),
    path("search/", views.SearchView.as_view(), name="search"),
    path("bookmarks/", views.BookmarkListView.as_view(), name="bookmarks"),
    path("feed/", LatestPostsFeed(), name="feed"),
    path("robots.txt", robots_txt, name="robots"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("categories/", views.CategoryIndexView.as_view(), name="category-index"),
    path(
        "category/<slug:slug>/",
        views.CategoryPostListView.as_view(),
        name="category-alias",
    ),
    path("types/<slug:type_name>/", RedirectView.as_view(url="/", permanent=True)),
    path("stories/", RedirectView.as_view(pattern_name="posts:home", permanent=True)),
    path("articles/", RedirectView.as_view(pattern_name="posts:home", permanent=True)),
    path(
        "categories/<slug:slug>/",
        views.CategoryPostListView.as_view(),
        name="category",
    ),
    path("tags/", views.TagIndexView.as_view(), name="tag-index"),
    path("tags/<slug:slug>/", views.TagPostListView.as_view(), name="tag"),
    path(
        "series/<slug:slug>/",
        views.SeriesDetailView.as_view(),
        name="series-detail",
    ),
    path(
        "authors/<str:username>/",
        views.AuthorPostListView.as_view(),
        name="author",
    ),
    path(
        "<slug:slug>/like/",
        views.LikeToggleView.as_view(),
        name="like-toggle",
    ),
    path(
        "<slug:slug>/bookmark/",
        views.BookmarkToggleView.as_view(),
        name="bookmark-toggle",
    ),
    path("<slug:slug>/", views.PostDetailView.as_view(), name="detail"),
]
