from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.utils import timezone

from .models import Category, Post, Tag
from .services import published_posts


class PostSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return published_posts()

    def lastmod(self, item):
        return item.updated_at


class CategorySitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return Category.objects.filter(
            posts__status=Post.Status.PUBLISHED,
            posts__published_at__lte=timezone.now(),
        ).distinct()


class TagSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return Tag.objects.filter(
            posts__status=Post.Status.PUBLISHED,
            posts__published_at__lte=timezone.now(),
        ).distinct()


class StaticPageSitemap(Sitemap):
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
