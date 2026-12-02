from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from django.views.generic import DetailView, ListView

from .models import Category, Post, Tag
from .services import posts_by_author, published_posts, render_markdown, search_posts


class PostListView(ListView):
    model = Post
    template_name = "posts/post_list.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        return published_posts()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("page_title", "Latest stories")
        context.setdefault(
            "page_description",
            "Thoughtful articles, ideas, and practical guides.",
        )
        return context


class PostDetailView(DetailView):
    model = Post
    template_name = "posts/post_detail.html"
    context_object_name = "post"

    def get_queryset(self):
        return published_posts()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rendered_body"] = render_markdown(self.object.body)
        context["comments"] = self.object.comments.filter(approved=True).select_related(
            "author"
        )
        return context


class CategoryIndexView(ListView):
    model = Category
    template_name = "posts/category_index.html"
    context_object_name = "categories"


class CategoryPostListView(PostListView):
    template_name = "posts/category_posts.html"

    def get_queryset(self):
        self.category = get_object_or_404(Category, slug=self.kwargs["slug"])
        return super().get_queryset().filter(categories=self.category)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        context["page_title"] = self.category.name
        context["page_description"] = (
            self.category.description or f"Posts filed under {self.category.name}."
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
        context["page_title"] = f"Tagged: {self.tag.name}"
        context["page_description"] = f"Posts tagged {self.tag.name}."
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
        context["page_title"] = f"Stories by {self.author.get_username()}"
        context["page_description"] = (
            f"Published stories by {self.author.get_username()}."
        )
        return context


class SearchView(PostListView):
    template_name = "posts/search_results.html"

    def get_queryset(self):
        self.query = self.request.GET.get("q", "").strip()
        if not self.query:
            return published_posts().none()
        return search_posts(self.query)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["query"] = getattr(self, "query", "")
        context["page_title"] = (
            f"Search results for {self.query}" if self.query else "Search"
        )
        context["page_description"] = "Search published stories."
        return context
