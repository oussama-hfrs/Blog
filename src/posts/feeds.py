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

    def item_enclosure_url(self, item):
        if not item.cover_image:
            return None
        url = item.cover_image.url
        if hasattr(self, "request"):
            return self.request.build_absolute_uri(url)
        return url

    def item_enclosure_length(self, item):
        if not item.cover_image:
            return 0
        try:
            return item.cover_image.size
        except OSError:
            return 0

    def item_enclosure_mime_type(self, item):
        return "image/webp" if item.cover_image else None
