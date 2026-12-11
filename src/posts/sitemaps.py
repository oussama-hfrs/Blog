from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.utils import timezone

from .models import Category, Post, Tag
from .services import published_posts, published_series


class PostSitemap(Sitemap):
    i18n = True
    alternates = True
    x_default = True
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return published_posts()

    def lastmod(self, item):
        return item.updated_at


class CategorySitemap(Sitemap):
    i18n = True
    alternates = True
    x_default = True
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return Category.objects.all()


class TagSitemap(Sitemap):
    i18n = True
    alternates = True
    x_default = True
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return Tag.objects.filter(
            posts__status=Post.Status.PUBLISHED,
            posts__published_at__lte=timezone.now(),
        ).distinct()


class SeriesSitemap(Sitemap):
    i18n = True
    alternates = True
    x_default = True
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return published_series()


class StaticPageSitemap(Sitemap):
    i18n = True
    alternates = True
    x_default = True
    priority = 0.4
    changefreq = "daily"
    page_names = (
        "posts:home",
        "posts:category-index",
        "posts:tag-index",
    )

    def items(self):
        return self.page_names

    def location(self, item):
        return reverse(item)
