from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import SimpleTestCase

from posts.storage import VercelBlobStorage


class VercelBlobStorageTests(SimpleTestCase):
    def setUp(self):
        self.storage = VercelBlobStorage()

    @patch("posts.storage.blob.put_blob")
    def test_save_uploads_bytes_and_returns_delivery_url(self, put_blob):
        put_blob.return_value = SimpleNamespace(
            url="https://example.public.blob.vercel-storage.com/covers/image.png"
        )
        content = ContentFile(b"image")
        content.content_type = "image/png"

        saved_name = self.storage._save("covers/image.png", content)

        self.assertEqual(
            saved_name,
            "https://example.public.blob.vercel-storage.com/covers/image.png",
        )
        put_blob.assert_called_once_with(
            "covers/image.png",
            b"image",
            access="public",
            content_type="image/png",
            add_random_suffix=True,
        )

    def test_url_returns_an_existing_delivery_url(self):
        url = "https://example.public.blob.vercel-storage.com/covers/image.png"

        self.assertEqual(self.storage.url(url), url)

    @patch("posts.storage.blob.delete_blob")
    def test_delete_removes_blob(self, delete_blob):
        url = "https://example.public.blob.vercel-storage.com/covers/image.png"

        self.storage.delete(url)

        delete_blob.assert_called_once_with(url)

    @patch("posts.storage.blob.get_blob")
    def test_open_returns_blob_bytes(self, get_blob):
        get_blob.return_value = SimpleNamespace(body=b"image")

        with self.storage.open("covers/image.png") as file:
            self.assertEqual(file.read(), b"image")

        get_blob.assert_called_once_with("covers/image.png", access="public")

    @patch("posts.storage.blob.head_blob")
    def test_size_returns_blob_size(self, head_blob):
        head_blob.return_value = SimpleNamespace(size=123)

        self.assertEqual(self.storage.size("covers/image.png"), 123)

        head_blob.assert_called_once_with("covers/image.png")
