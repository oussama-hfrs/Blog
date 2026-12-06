from django.contrib.syndication.views import Feed
from django.urls import reverse

from .services import published_posts, render_markdown


class LatestPostsFeed(Feed):
    title = "Fieldnotes — Latest articles"
    link = "/"
    description = "Thoughtful articles, ideas, and practical guides."

    def items(self):
        return published_posts()[:20]

    def item_title(self, item):
        return item.title

    def item_link(self, item):
        return reverse("posts:detail", kwargs={"slug": item.slug})

    def item_description(self, item):
        return render_markdown(item.body)

    def item_author_name(self, item):
        return item.author.get_username()

    def item_pubdate(self, item):
        return item.published_at
