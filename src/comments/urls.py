from django.urls import path

from .views import CommentCreateView, CommentDeleteView, CommentUpdateView

app_name = "comments"

urlpatterns = [
    path("<slug:post_slug>/", CommentCreateView.as_view(), name="create"),
    path("<int:pk>/edit/", CommentUpdateView.as_view(), name="edit"),
    path("<int:pk>/delete/", CommentDeleteView.as_view(), name="delete"),
]
