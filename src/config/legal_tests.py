from django.test import SimpleTestCase
from django.urls import reverse


class LegalPageTests(SimpleTestCase):
    def test_privacy_page_renders_and_links_from_footer(self):
        response = self.client.get(reverse("privacy"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Draft for legal review")
        self.assertContains(response, reverse("privacy"))

    def test_terms_page_renders_and_links_from_footer(self):
        response = self.client.get(reverse("terms"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Draft for legal review")
        self.assertContains(response, reverse("terms"))
