from unittest.mock import ANY, patch

from django.test import SimpleTestCase, override_settings
from django.urls import reverse


class CronCommandViewTests(SimpleTestCase):
    @override_settings(CRON_SECRET="test-secret")
    @patch("config.cron_views.call_command")
    def test_daily_article_requires_bearer_secret(self, call_command):
        response = self.client.get(reverse("cron-daily-article"))

        self.assertEqual(response.status_code, 401)
        call_command.assert_not_called()

    @override_settings(CRON_SECRET="test-secret")
    @patch("config.cron_views.call_command")
    def test_daily_article_runs_with_bearer_secret(self, call_command):
        response = self.client.get(
            reverse("cron-daily-article"),
            HTTP_AUTHORIZATION="Bearer test-secret",
        )

        self.assertEqual(response.status_code, 200)
        call_command.assert_called_once_with("generate_daily_article", stdout=ANY)

    @override_settings(CRON_SECRET="test-secret")
    @patch("config.cron_views.call_command")
    def test_weekly_digest_runs_with_bearer_secret(self, call_command):
        response = self.client.get(
            reverse("cron-weekly-digest"),
            HTTP_AUTHORIZATION="Bearer test-secret",
        )

        self.assertEqual(response.status_code, 200)
        call_command.assert_called_once_with("send_weekly_digest", stdout=ANY)
