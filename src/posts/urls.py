from django.urls import path

from . import views

app_name = "posts"

urlpatterns = [
    path("", views.PostListView.as_view(), name="home"),
    path("search/", views.SearchView.as_view(), name="search"),
    path("categories/", views.CategoryIndexView.as_view(), name="category-index"),
    path(
        "categories/<slug:slug>/",
        views.CategoryPostListView.as_view(),
        name="category",
    ),
    path("tags/", views.TagIndexView.as_view(), name="tag-index"),
    path("tags/<slug:slug>/", views.TagPostListView.as_view(), name="tag"),
    path(
        "authors/<str:username>/",
        views.AuthorPostListView.as_view(),
        name="author",
    ),
    path("<slug:slug>/", views.PostDetailView.as_view(), name="detail"),
]
