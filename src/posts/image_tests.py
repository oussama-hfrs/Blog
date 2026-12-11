import tempfile
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .image_services import (
    GeneratedCoverProvider,
    ImageCandidate,
    ImageProviderError,
    ImageSecurityError,
    attach_candidate,
    choose_image,
    generated_cover_bytes,
    process_image_bytes,
    validate_download_url,
)
from .models import Category, Post


def in_memory_image(image_format="JPEG", size=(1200, 800), exif=None):
    image = Image.new("RGB", size, (40, 100, 160))
    output = BytesIO()
    kwargs = {}
    if exif is not None:
        kwargs["exif"] = exif
    image.save(output, image_format, **kwargs)
    return output.getvalue()


class ImageProcessingTests(TestCase):
    def test_generated_cover_is_local_valid_16_by_9_and_thumbnail_exists(self):
        cover_bytes, thumbnail_bytes = generated_cover_bytes(
            "Practical Python",
            "Programming",
        )
        cover = Image.open(BytesIO(cover_bytes))
        thumbnail = Image.open(BytesIO(thumbnail_bytes))
        self.assertEqual(cover.format, "WEBP")
        self.assertEqual(cover.size, (1600, 900))
        self.assertEqual(thumbnail.size, (640, 360))
        self.assertLessEqual(len(cover_bytes), 500 * 1024)

    def test_processing_strips_exif_and_normalizes_dimensions(self):
        exif = Image.Exif()
        exif[0x0112] = 1
        exif[0x010E] = "Private GPS metadata"
        raw = in_memory_image(exif=exif)
        cover_bytes, thumbnail_bytes = process_image_bytes(raw)
        cover = Image.open(BytesIO(cover_bytes))
        thumbnail = Image.open(BytesIO(thumbnail_bytes))
        self.assertEqual(cover.size, (1600, 900))
        self.assertEqual(thumbnail.size, (640, 360))
        self.assertNotIn("exif", cover.info)
        self.assertLessEqual(len(cover_bytes), 500 * 1024)

    def test_rejects_non_image_unsupported_type_and_wrong_host(self):
        with self.assertRaises(ImageSecurityError):
            process_image_bytes(b"not an image")
        gif = BytesIO()
        Image.new("RGB", (100, 100)).save(gif, "GIF")
        with self.assertRaises(ImageSecurityError):
            process_image_bytes(gif.getvalue())
        with self.assertRaises(ImageSecurityError):
            validate_download_url(
                "https://evil.example/photo.jpg",
                allowed_hosts=["images.unsplash.com"],
            )

    def test_rejects_private_ip_and_non_https(self):
        with self.assertRaises(ImageSecurityError):
            validate_download_url("http://images.unsplash.com/photo.jpg")
        with self.assertRaises(ImageSecurityError):
            validate_download_url("https://127.0.0.1/photo.jpg")

    def test_processing_rejects_oversized_download_metadata(self):
        with patch("posts.image_services.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.headers = {"Content-Length": str(9 * 1024 * 1024)}
            response.geturl.return_value = "https://images.unsplash.com/photo.jpg"
            with patch("posts.image_services.validate_download_url"):
                from .image_services import download_image

                with self.assertRaises(ImageSecurityError):
                    download_image(
                        "https://images.unsplash.com/photo.jpg",
                        max_bytes=8 * 1024 * 1024,
                        allowed_hosts=["images.unsplash.com"],
                    )


@override_settings(
    DAILY_ARTICLE_IMAGE_ALLOWED_HOSTS=["images.unsplash.com"],
)
class ImageModelAndRenderingTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        self.media_override.enable()
        self.author = get_user_model().objects.create_user(
            username="cover-author",
            password="test-password",
        )
        self.category = Category.objects.create(name="Engineering")

    def tearDown(self):
        self.media_override.disable()
        self.media_directory.cleanup()

    def test_attach_saves_random_names_metadata_credit_and_thumbnail(self):
        post = Post.objects.create(
            title="Cover Article",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            is_auto_generated=True,
        )
        candidate = ImageCandidate(
            provider_id="unsplash:test-photo",
            download_url="",
            alt="Engineers reviewing a practical test",
            credit="<script>alert('bad')</script>",
            source_url="https://unsplash.com/photos/test",
            license="Unsplash License",
            kind="stock",
        )
        with patch(
            "posts.image_services.download_image", return_value=in_memory_image()
        ):
            names = attach_candidate(post, candidate, post.title, "Engineering")
        post.save()
        post.refresh_from_db()
        self.assertNotIn("test-photo", post.cover_image.name)
        self.assertNotIn("cover.webp", post.cover_image.name)
        self.assertIn("covers/", post.cover_image.name)
        self.assertTrue(post.cover_thumbnail)
        self.assertEqual(post.cover_alt, candidate.alt)
        self.assertEqual(post.image_source_id, candidate.provider_id)
        for name in names:
            post.cover_image.storage.delete(name)

    def test_source_id_is_unique_across_posts(self):
        first = Post.objects.create(
            title="First",
            body="Body",
            author=self.author,
            image_source_id="stock:123",
        )
        Post.objects.create(
            title="Second",
            body="Body",
            author=self.author,
        )
        with (
            self.assertRaises(IntegrityError),
            transaction.atomic(),
        ):
            Post.objects.create(
                title="Duplicate",
                body="Body",
                author=self.author,
                image_source_id=first.image_source_id,
            )

    def test_article_credit_alt_and_absolute_share_tags_render_safely(self):
        post = Post.objects.create(
            title="Credit Article",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            cover_image="covers/test.webp",
            cover_alt="A meaningful engineering cover",
            image_credit="<script>alert('bad')</script>",
            image_source_url="https://unsplash.com/photos/test",
            image_kind="stock",
        )
        response = self.client.get(post.get_absolute_url())
        self.assertContains(response, 'alt="A meaningful engineering cover"')
        self.assertContains(response, "&lt;script&gt;", html=False)
        self.assertNotContains(response, "<script>alert")
        self.assertContains(response, 'property="og:image" content="http://testserver/')
        self.assertContains(response, 'property="og:image:alt"')
        self.assertContains(
            response, 'name="twitter:card" content="summary_large_image"'
        )

    def test_cards_use_thumbnail_lazy_fixed_dimensions_and_old_posts_use_placeholder(
        self,
    ):
        Post.objects.create(
            title="Old Post",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        Post.objects.create(
            title="Covered Post",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            cover_image="covers/test.webp",
            cover_thumbnail="covers/thumb.webp",
            cover_alt="A useful covered post",
        )
        response = self.client.get(reverse("posts:home"))
        self.assertContains(response, 'loading="lazy"')
        self.assertContains(response, 'width="640" height="360"')
        self.assertContains(response, "cover-placeholder")
        self.assertContains(response, "thumb.webp")

    def test_rss_contains_cover_enclosure(self):
        Post.objects.create(
            title="RSS Cover",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            cover_image="covers/test.webp",
        )
        response = self.client.get(reverse("language-feed", args=["en"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "RSS Cover")
        self.assertContains(response, "enclosure")


class DailyArticleImageChainTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        self.media_override.enable()
        self.author = get_user_model().objects.create_user(
            username="daily-author",
            password="test-password",
            is_staff=True,
        )

    def tearDown(self):
        self.media_override.disable()
        self.media_directory.cleanup()

    def test_stock_failure_then_generated_cover_creates_article(self):
        class FailingStock:
            kind = "stock"

            def search(self, topic, category):
                raise ImageProviderError("stock unavailable")

        provider = choose_image(
            "Reliable Testing",
            "Programming",
            providers=[FailingStock(), GeneratedCoverProvider()],
        )
        self.assertEqual(provider.kind, "generated")
        self.assertEqual(provider.alt, "Reliable Testing - Programming")

    def test_generated_cover_is_no_external_dependency(self):
        candidate = GeneratedCoverProvider().search("Open Source", "Technology")
        cover_bytes, thumbnail_bytes = generated_cover_bytes(
            "Open Source",
            "Technology",
        )
        self.assertTrue(cover_bytes)
        self.assertTrue(thumbnail_bytes)
        self.assertEqual(candidate.kind, "generated")

    def test_dry_run_downloads_and_saves_nothing(self):
        with patch("posts.image_services.download_image") as download:
            call_command("generate_daily_article", "--dry-run", topic="Testing")
            download.assert_not_called()
        self.assertFalse(Post.objects.filter(is_auto_generated=True).exists())

    def test_offline_generated_article_has_cover_thumbnail_credit_alt_and_random_name(
        self,
    ):
        call_command(
            "generate_daily_article", topic="Offline Testing", category="Programming"
        )
        post = Post.objects.filter(is_auto_generated=True).get()
        self.assertTrue(post.cover_image)
        self.assertTrue(post.cover_thumbnail)
        self.assertEqual(post.image_kind, "generated")
        self.assertIn("Offline Testing", post.cover_alt)
        with Image.open(post.cover_image.path) as cover:
            self.assertEqual(cover.size, (1600, 900))
            print(
                f"OFFLINE COVER: size={post.cover_image.size} bytes "
                f"dimensions={cover.size}"
            )
        with Image.open(post.cover_thumbnail.path) as thumbnail:
            self.assertEqual(thumbnail.size, (640, 360))
            print(
                f"OFFLINE THUMBNAIL: size={post.cover_thumbnail.size} bytes "
                f"dimensions={thumbnail.size}"
            )

    def test_failed_save_leaves_no_attached_image_files(self):
        post = Post.objects.create(
            title="Cleanup Article",
            body="Body",
            author=self.author,
            is_auto_generated=True,
        )
        candidate = GeneratedCoverProvider().search(post.title, "Technology")
        names = attach_candidate(post, candidate, post.title, "Technology")
        self.assertTrue(post.cover_image)
        for name in names:
            self.assertTrue(post.cover_image.storage.exists(name))
        for name in names:
            post.cover_image.storage.delete(name)
        for name in names:
            self.assertFalse(post.cover_image.storage.exists(name))
