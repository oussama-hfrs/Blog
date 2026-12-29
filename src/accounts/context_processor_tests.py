from django.test import RequestFactory, SimpleTestCase

from accounts.context_processors import language_alternates


class LanguageAlternatesTests(SimpleTestCase):
    def test_builds_language_alternates_for_article_path(self):
        request = RequestFactory().get("/article-slug/")

        context = language_alternates(request)

        self.assertEqual(
            context["language_alternates"],
            [
                {
                    "code": "en",
                    "url": "http://testserver/en/article-slug/",
                },
                {
                    "code": "fr",
                    "url": "http://testserver/fr/article-slug/",
                },
                {
                    "code": "ar",
                    "url": "http://testserver/ar/article-slug/",
                },
            ],
        )
        self.assertEqual(context["x_default_url"], "http://testserver/article-slug/")

    def test_builds_language_alternates_for_home_path(self):
        request = RequestFactory().get("/")

        context = language_alternates(request)

        self.assertEqual(
            [alternate["url"] for alternate in context["language_alternates"]],
            [
                "http://testserver/en/",
                "http://testserver/fr/",
                "http://testserver/ar/",
            ],
        )
