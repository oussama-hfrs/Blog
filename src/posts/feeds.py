from django.conf import settings
from django.contrib.syndication.views import Feed
from django.http import Http404
from django.urls import reverse, translate_url
from django.utils.translation import gettext as _
from django.utils.translation import override

from .services import published_posts, render_markdown


class LatestPostsFeed(Feed):
    def items(self):
        language_code = getattr(self, "language_code", "en")
        return published_posts().filter(language=language_code)[:20]

    def get_object(self, request, *args, **kwargs):
        language_code = kwargs.get("language_code", request.GET.get("language", "en"))
        language_codes = {code for code, _ in settings.LANGUAGES}
        if language_code not in language_codes:
            raise Http404("Unknown feed language.")
        self.language_code = language_code
        return self.language_code

    def title(self, obj):
        with override(obj):
            return _("Fieldnotes — Latest articles")

    def link(self, obj):
        with override(obj):
            return translate_url(reverse("posts:home"), obj)

    def description(self, obj):
        with override(obj):
            return _("Thoughtful articles, ideas, and practical guides.")

    def item_title(self, item):
        return item.title

    def item_link(self, item):
        with override(self.language_code):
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
