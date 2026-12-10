import ipaddress
import json
import logging
import socket
import time
from dataclasses import dataclass
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont, ImageOps

logger = logging.getLogger(__name__)


class ImageProviderError(Exception):
    pass


class ImageSecurityError(ImageProviderError):
    pass


@dataclass(frozen=True)
class ImageCandidate:
    provider_id: str
    download_url: str
    alt: str
    credit: str = ""
    source_url: str = ""
    license: str = ""
    kind: str = "stock"


class ImageProvider:
    kind = "stock"

    def search(self, topic, category):
        raise NotImplementedError

    def get_image(self, topic, category):
        return self.search(topic, category)


class UnsplashStockProvider(ImageProvider):
    kind = "stock"

    def search(self, topic, category):
        key = getattr(settings, "UNSPLASH_ACCESS_KEY", "")
        if not key:
            raise ImageProviderError("Unsplash access key is not configured.")
        query = f"{topic} {category}".strip()
        request = Request(
            f"https://api.unsplash.com/search/photos"
            f"?query={_urlencode(query)}&per_page=30",
            headers={
                "Accept": "application/json",
                "Accept-Version": "v1",
                "Authorization": f"Client-ID {key}",
            },
        )
        try:
            with build_opener().open(request, timeout=10) as response:
                payload = json.loads(response.read(2_000_000))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ImageProviderError(f"Unsplash search failed: {exc}") from exc

        used_ids = set()
        from .models import Post

        used_ids = set(
            Post.objects.exclude(image_source_id__isnull=True)
            .exclude(image_source_id="")
            .values_list("image_source_id", flat=True)
        )

        for photo in payload.get("results", []):
            photo_id = str(photo.get("id", "")).strip()
            if not photo_id or f"unsplash:{photo_id}" in used_ids:
                continue
            urls = photo.get("urls", {})
            download_url = urls.get("raw") or urls.get("regular")
            user = photo.get("user", {})
            if not download_url:
                continue
            return ImageCandidate(
                provider_id=f"unsplash:{photo_id}",
                download_url=download_url,
                alt=f"{topic} - {category}",
                credit=user.get("name", "Unsplash contributor"),
                source_url=photo.get("links", {}).get("html", "https://unsplash.com"),
                license="Unsplash License",
                kind="stock",
            )
        raise ImageProviderError("Unsplash returned no unused matching photo.")


class GeneratedCoverProvider(ImageProvider):
    kind = "generated"

    def search(self, topic, category):
        return ImageCandidate(
            provider_id=f"generated:{topic}:{category}",
            download_url="",
            alt=f"{topic} - {category}",
            credit="",
            source_url="",
            license="Local generated cover",
            kind="generated",
        )

    def get_image(self, topic, category):
        return self.search(topic, category)


def _urlencode(value):
    from urllib.parse import quote

    return quote(value)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ImageSecurityError("Redirects are not allowed for image downloads.")


def validate_download_url(url, allowed_hosts=None):
    parsed = urlparse(str(url))
    allowed_hosts = set(
        allowed_hosts
        if allowed_hosts is not None
        else getattr(settings, "DAILY_ARTICLE_IMAGE_ALLOWED_HOSTS", ())
    )
    if parsed.scheme.lower() != "https":
        raise ImageSecurityError("Only HTTPS image downloads are allowed.")
    host = (parsed.hostname or "").lower()
    if not host:
        raise ImageSecurityError("The image host is missing.")
    if allowed_hosts and host not in {item.lower() for item in allowed_hosts}:
        raise ImageSecurityError("The image host is not allow-listed.")
    for address in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(address[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise ImageSecurityError(
                "The image host resolves to a private or unsafe IP."
            )
    return parsed


def download_image(url, max_bytes=None, allowed_hosts=None):
    validate_download_url(url, allowed_hosts)
    max_bytes = max_bytes or getattr(
        settings,
        "DAILY_ARTICLE_IMAGE_MAX_BYTES",
        8 * 1024 * 1024,
    )
    request = Request(str(url), headers={"User-Agent": "Fieldnotes/1.0"})
    opener = build_opener(_NoRedirect())
    for attempt in range(3):
        try:
            with opener.open(request, timeout=10) as response:
                final_url = response.geturl()
                validate_download_url(final_url, allowed_hosts)
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > max_bytes:
                    raise ImageSecurityError(
                        "The image download exceeds the size limit."
                    )
                chunks = []
                size = 0
                while True:
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise ImageSecurityError(
                            "The image download exceeds the size limit."
                        )
                    chunks.append(chunk)
                return b"".join(chunks)
        except (HTTPError, URLError, TimeoutError, ImageSecurityError) as exc:
            if isinstance(exc, ImageSecurityError):
                raise
            if attempt == 2:
                raise ImageProviderError(f"Image download failed: {exc}") from exc
            time.sleep(0.25 * (2**attempt))


def crop_to_16_9(image):
    image.seek(0)
    image.load()
    image = ImageOps.exif_transpose(image)
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGBA")
    else:
        image = image.convert("RGBA")
    source_width, source_height = image.size
    target_ratio = 16 / 9
    source_ratio = source_width / source_height
    if source_ratio > target_ratio:
        crop_width = int(source_height * target_ratio)
        left = (source_width - crop_width) // 2
        box = (left, 0, left + crop_width, source_height)
    else:
        crop_height = int(source_width / target_ratio)
        top = (source_height - crop_height) // 2
        box = (0, top, source_width, top + crop_height)
    return image.crop(box).convert("RGB")


def process_image_bytes(raw_bytes):
    try:
        source = Image.open(BytesIO(raw_bytes))
        if source.format not in ("JPEG", "PNG", "WEBP"):
            raise ImageSecurityError("Unsupported image type.")
        cover = crop_to_16_9(source)
    except (OSError, SyntaxError) as exc:
        raise ImageSecurityError("The downloaded file is not a valid image.") from exc

    cover.thumbnail((1600, 900), Image.Resampling.LANCZOS)
    cover = (
        cover.resize((1600, 900), Image.Resampling.LANCZOS)
        if cover.size != (1600, 900)
        else cover
    )
    cover_bytes = _encode_webp(cover)
    thumbnail = cover.resize((640, 360), Image.Resampling.LANCZOS)
    thumbnail_bytes = _encode_webp(thumbnail)
    return cover_bytes, thumbnail_bytes


def _encode_webp(image):
    for quality in (82, 72, 62, 52):
        output = BytesIO()
        image.save(output, "WEBP", quality=quality, method=6)
        if output.tell() <= 500 * 1024:
            return output.getvalue()
    return output.getvalue()


def generated_cover_bytes(topic, category):
    width, height = 1600, 900
    category_color = _category_color(category)
    image = Image.new("RGB", (width, height), category_color)
    draw = ImageDraw.Draw(image)
    for index in range(0, width + height, 36):
        shade = (min(255, index // 20 + 35),) * 3
        draw.line((index, 0, 0, index), fill=shade, width=3)

    title_font = _font(82)
    brand_font = _font(34)
    title = str(topic).strip() or "Daily Fieldnotes"
    lines = _wrap_text(draw, title, title_font, width - 240)
    y = 360 - (len(lines) * 95 // 2)
    for line in lines[:4]:
        box = draw.textbbox((0, 0), line, font=title_font)
        x = (width - (box[2] - box[0])) // 2
        draw.text((x, y), line, font=title_font, fill="white")
        y += 95
    draw.text((120, 120), "FIELDNOTES", font=brand_font, fill="white")
    draw.text((120, 820), str(category).upper(), font=brand_font, fill="white")

    cover_bytes = _encode_webp(image)
    thumbnail = image.resize((640, 360), Image.Resampling.LANCZOS)
    thumbnail_bytes = _encode_webp(thumbnail)
    return cover_bytes, thumbnail_bytes


def _font(size):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _wrap_text(draw, text, font, max_width):
    words = str(text).split()
    lines = []
    current = ""
    for word in words:
        test = f"{current} {word}".strip()
        box = draw.textbbox((0, 0), test, font=font)
        if box[2] - box[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _category_color(category):
    palette = {
        "technology": (28, 78, 120),
        "programming": (42, 91, 106),
        "artificial intelligence": (74, 61, 120),
        "science": (40, 95, 82),
        "health and wellness": (62, 112, 82),
        "business": (91, 72, 48),
        "finance": (69, 87, 55),
        "education": (72, 82, 120),
        "travel": (56, 105, 130),
        "food and cooking": (128, 83, 55),
        "lifestyle": (116, 76, 105),
        "culture and arts": (120, 60, 95),
        "sports": (85, 92, 55),
        "personal development": (75, 92, 115),
        "opinion": (96, 69, 82),
    }
    return palette.get(str(category).lower(), (72, 82, 120))


def get_provider_chain(mode=None):
    mode = mode or getattr(settings, "DAILY_ARTICLE_IMAGE_MODE", "auto")
    if mode == "stock":
        return [UnsplashStockProvider()]
    if mode == "generated":
        return [GeneratedCoverProvider()]
    return [UnsplashStockProvider(), GeneratedCoverProvider()]


def choose_image(topic, category, mode=None, providers=None, dry_run=False):
    chain = providers if providers is not None else get_provider_chain(mode)
    for provider in chain:
        try:
            if dry_run:
                if getattr(provider, "kind", "") == "stock":
                    return ImageCandidate(
                        provider_id="stock-search-on-run",
                        download_url="",
                        alt=f"{topic} - {category}",
                        credit="Stock photo author (shown after a live search)",
                        source_url="",
                        license="Provider license (verified before use)",
                        kind="stock",
                    )
                return provider.search(topic, category)
            return provider.search(topic, category)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Image provider %s failed for %r: %s",
                provider.__class__.__name__,
                topic,
                exc,
            )
    raise ImageProviderError("No image provider could supply a cover.")


def attach_candidate(post, candidate, topic, category):
    if candidate.kind == "generated":
        cover_bytes, thumbnail_bytes = generated_cover_bytes(topic, category)
    else:
        raw = download_image(
            candidate.download_url,
            getattr(settings, "DAILY_ARTICLE_IMAGE_MAX_BYTES", 8 * 1024 * 1024),
            getattr(settings, "DAILY_ARTICLE_IMAGE_ALLOWED_HOSTS", ()),
        )
        cover_bytes, thumbnail_bytes = process_image_bytes(raw)

    written_names = []
    try:
        post.cover_image.save(
            "cover.webp",
            ContentFile(cover_bytes),
            save=False,
        )
        written_names.append(post.cover_image.name)
        post.cover_thumbnail.save(
            "thumbnail.webp",
            ContentFile(thumbnail_bytes),
            save=False,
        )
        written_names.append(post.cover_thumbnail.name)
        post.cover_alt = candidate.alt or f"{topic} - {category}"
        post.image_credit = candidate.credit
        post.image_source_url = candidate.source_url
        post.image_license = candidate.license
        post.image_source_id = candidate.provider_id
        post.image_kind = candidate.kind
        return written_names
    except Exception:
        for name in written_names:
            post.cover_image.storage.delete(name)
        raise


def delete_attached_files(post):
    for field in (post.cover_image, post.cover_thumbnail):
        name = getattr(field, "name", "")
        if name:
            field.storage.delete(name)
