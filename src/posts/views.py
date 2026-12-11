import json

from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Count, Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DetailView, ListView

from accounts.models import Notification
from accounts.services import create_notification
from comments.models import Comment

from .models import Bookmark, Category, Like, Post, Series, Tag
from .services import (
    adjacent_published_posts,
    categories_with_published_article_counts,
    popular_posts,
    posts_by_author,
    published_posts,
    published_series,
    record_post_view,
    related_published_posts,
    render_markdown_with_toc,
    search_posts,
)

VIEWED_POSTS_SESSION_KEY = "viewed_post_ids"
BOT_USER_AGENT_MARKERS = ("bot", "crawler", "spider", "slurp")


class CategorySidebarMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        categories = list(categories_with_published_article_counts())
        popular_categories = sorted(
            categories,
            key=lambda category: (
                -category.published_article_count,
                category.name.casefold(),
            ),
        )[:4]
        popular_category_ids = {category.pk for category in popular_categories}
        other_categories = [
            category
            for category in categories
            if category.pk not in popular_category_ids
        ]
        context["category_sidebar"] = categories
        context["popular_categories"] = popular_categories
        context["other_categories"] = other_categories
        context["selected_category_slug"] = getattr(
            self,
            "selected_category_slug",
            "",
        )
        context["selected_category_in_other"] = any(
            category.slug == context["selected_category_slug"]
            for category in other_categories
        )
        return context


class PostListView(CategorySidebarMixin, ListView):
    model = Post
    template_name = "posts/post_list.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        self.selected_type = ""
        posts = published_posts()
        if (
            self.request.resolver_match
            and self.request.resolver_match.url_name == "home"
            and self.request.GET.get("language") != "all"
        ):
            posts = posts.filter(language=self.request.LANGUAGE_CODE)
        return posts

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("page_title", _("Latest articles"))
        context["selected_type"] = ""
        context.setdefault(
            "page_description",
            _("Thoughtful articles, ideas, and practical guides."),
        )
        context["show_all_languages"] = (
            self.request.GET.get("language") == "all"
            if self.request.resolver_match
            and self.request.resolver_match.url_name == "home"
            else False
        )
        if (
            self.request.resolver_match
            and self.request.resolver_match.url_name == "home"
        ):
            context["popular_posts"] = popular_posts(
                language=(
                    None
                    if context["show_all_languages"]
                    else self.request.LANGUAGE_CODE
                )
            )
        return context


class PostDetailView(DetailView):
    model = Post
    template_name = "posts/post_detail.html"
    context_object_name = "post"

    def get_queryset(self):
        return published_posts().select_related("series")

    def get_object(self, queryset=None):
        post = super().get_object(queryset)
        if self._should_count_view(post):
            record_post_view(post)
        return post

    def _should_count_view(self, post):
        user = self.request.user
        if user.is_authenticated and user.pk == post.author_id:
            return False

        user_agent = self.request.META.get("HTTP_USER_AGENT", "").lower()
        if any(marker in user_agent for marker in BOT_USER_AGENT_MARKERS):
            return False

        viewed_post_ids = self.request.session.get(VIEWED_POSTS_SESSION_KEY, [])
        if post.pk in viewed_post_ids:
            return False
        self.request.session[VIEWED_POSTS_SESSION_KEY] = [
            *viewed_post_ids,
            post.pk,
        ]
        return True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rendered_body, table_of_contents = render_markdown_with_toc(self.object.body)
        context["rendered_body"] = rendered_body
        context["table_of_contents"] = table_of_contents
        context["related_posts"] = related_published_posts(self.object)
        context["comments"] = (
            self.object.comments.filter(
                approved=True,
                hidden=False,
                parent__isnull=True,
            )
            .select_related("author")
            .prefetch_related(
                Prefetch(
                    "replies",
                    queryset=Comment.objects.filter(
                        approved=True,
                        hidden=False,
                    ).select_related("author"),
                )
            )
        )
        if self.request.user.is_authenticated:
            context["user_has_liked"] = Like.objects.filter(
                user=self.request.user,
                post=self.object,
            ).exists()
            context["user_has_bookmarked"] = Bookmark.objects.filter(
                user=self.request.user,
                post=self.object,
            ).exists()
        else:
            context["user_has_liked"] = False
            context["user_has_bookmarked"] = False
        context["reading_time"] = self.object.reading_time
        context["article_language"] = self.object.language
        context["next_post"], context["previous_post"] = adjacent_published_posts(
            self.object
        )
        if self.object.series_id:
            series_posts = list(
                published_posts()
                .filter(series=self.object.series)
                .order_by("series_order", "published_at", "created_at")
            )
            current_index = next(
                index
                for index, series_post in enumerate(series_posts)
                if series_post.pk == self.object.pk
            )
            context["series_posts"] = series_posts
            context["series_previous_post"] = (
                series_posts[current_index - 1] if current_index > 0 else None
            )
            context["series_next_post"] = (
                series_posts[current_index + 1]
                if current_index + 1 < len(series_posts)
                else None
            )
        context["page_title"] = self.object.title
        context["page_description"] = (
            self.object.excerpt
            or strip_tags(rendered_body)[:160]
            or _("Read this article on Fieldnotes.")
        )
        context["canonical_url"] = self.request.build_absolute_uri(
            self.object.get_absolute_url()
        )
        context["author_url"] = self.request.build_absolute_uri(
            reverse("public_profile", args=[self.object.author.get_username()])
        )
        structured_data = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": self.object.title,
            "description": context["page_description"],
            "author": {
                "@type": "Person",
                "name": self.object.author.get_username(),
                "url": context["author_url"],
            },
            "mainEntityOfPage": context["canonical_url"],
            "publisher": {
                "@type": "Organization",
                "name": "Fieldnotes",
            },
        }
        if self.object.published_at:
            structured_data["datePublished"] = self.object.published_at
        if self.object.updated_at:
            structured_data["dateModified"] = self.object.updated_at
        if self.object.cover_image:
            context["og_image"] = self.request.build_absolute_uri(
                self.object.cover_image.url
            )
            context["og_image_alt"] = self.object.cover_alt or self.object.title
            structured_data["image"] = [context["og_image"]]
        context["article_json_ld"] = (
            json.dumps(structured_data, cls=DjangoJSONEncoder)
            .replace("&", "\\u0026")
            .replace("<", "\\u003C")
            .replace(">", "\\u003E")
        )
        return context


class SeriesDetailView(DetailView):
    model = Series
    template_name = "posts/series_detail.html"
    context_object_name = "series"

    def get_queryset(self):
        return published_series().select_related("author")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["posts"] = (
            published_posts()
            .filter(series=self.object)
            .order_by("series_order", "published_at", "created_at")
        )
        context["page_title"] = self.object.title
        context["page_description"] = self.object.description or _(
            "Articles in the %(title)s series."
        ) % {"title": self.object.title}
        context["canonical_url"] = self.request.build_absolute_uri(
            self.object.get_absolute_url()
        )
        return context


class PostRelationToggleView(LoginRequiredMixin, View):
    relation_model = None
    result_key = ""

    def post(self, request, slug):
        post = get_object_or_404(published_posts(), slug=slug)
        relation, created = self.relation_model.objects.get_or_create(
            user=request.user,
            post=post,
        )
        if created:
            self.on_created(request, post)
        else:
            relation.delete()
        active = created
        if request.headers.get("Accept") == "application/json":
            return JsonResponse(
                {
                    self.result_key: active,
                    "count": self.count_for(post),
                }
            )
        return redirect(post.get_absolute_url())

    def on_created(self, request, post):
        return None

    def count_for(self, post):
        raise NotImplementedError


class LikeToggleView(PostRelationToggleView):
    relation_model = Like
    result_key = "liked"

    def count_for(self, post):
        return post.likes.count()

    def on_created(self, request, post):
        create_notification(
            recipient=post.author,
            actor=request.user,
            verb=Notification.Verb.LIKE_ON_POST,
            target=post,
        )


class BookmarkToggleView(PostRelationToggleView):
    relation_model = Bookmark
    result_key = "bookmarked"

    def count_for(self, post):
        return Bookmark.objects.filter(post=post).count()


class BookmarkListView(LoginRequiredMixin, ListView):
    template_name = "posts/bookmarks.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        return published_posts().filter(bookmarks__user=self.request.user)


class CategoryIndexView(ListView):
    model = Category
    template_name = "posts/category_index.html"
    context_object_name = "categories"

    def get_queryset(self):
        return Category.objects.annotate(
            article_count=Count(
                "posts",
                filter=Q(
                    posts__status=Post.Status.PUBLISHED,
                    posts__published_at__lte=timezone.now(),
                ),
                distinct=True,
            )
        ).order_by("name")


class CategoryPostListView(PostListView):
    template_name = "posts/category_posts.html"

    def get_queryset(self):
        self.category = get_object_or_404(Category, slug=self.kwargs["slug"])
        self.selected_category_slug = self.category.slug
        return super().get_queryset().filter(categories=self.category)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        context["page_title"] = _("%(category)s articles") % {
            "category": self.category.name
        }
        context["page_description"] = self.category.description or _(
            "Articles filed under %(category)s."
        ) % {"category": self.category.name}
        context["canonical_url"] = self.request.build_absolute_uri(
            reverse("posts:category-alias", kwargs={"slug": self.category.slug})
        )
        return context


class TagIndexView(ListView):
    model = Tag
    template_name = "posts/tag_index.html"
    context_object_name = "tags"


class TagPostListView(PostListView):
    template_name = "posts/tag_posts.html"

    def get_queryset(self):
        self.tag = get_object_or_404(Tag, slug=self.kwargs["slug"])
        return super().get_queryset().filter(tags=self.tag)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["tag"] = self.tag
        context["page_title"] = _("Tagged: %(tag)s") % {"tag": self.tag.name}
        context["page_description"] = _("Posts tagged %(tag)s.") % {
            "tag": self.tag.name
        }
        return context


class AuthorPostListView(PostListView):
    template_name = "posts/author_posts.html"

    def get_queryset(self):
        self.author = get_object_or_404(
            get_user_model(),
            username=self.kwargs["username"],
        )
        return posts_by_author(self.author)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["author"] = self.author
        context["page_title"] = _("Articles by %(username)s") % {
            "username": self.author.get_username()
        }
        context["page_description"] = _("Published articles by %(username)s.") % {
            "username": self.author.get_username()
        }
        return context


class SearchView(PostListView):
    template_name = "posts/search_results.html"

    def get_queryset(self):
        self.query = self.request.GET.get("q", "").strip()
        category_slug = self.request.GET.get("category", "").strip()
        self.selected_category_slug = category_slug
        if not self.query:
            posts = published_posts().none()
        else:
            posts = search_posts(self.query)
        if category_slug:
            category = get_object_or_404(Category, slug=category_slug)
            posts = posts.filter(categories=category)
        return posts

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["query"] = getattr(self, "query", "")
        context["page_title"] = (
            _("Search results for %(query)s") % {"query": self.query}
            if self.query
            else _("Search")
        )
        context["page_description"] = _("Search published articles.")
        context["canonical_url"] = self.request.build_absolute_uri(
            reverse("posts:search")
        )
        return context
