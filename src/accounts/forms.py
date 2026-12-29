from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import URLValidator
from django.utils.html import strip_tags
from django.utils.translation import gettext_lazy as _
from PIL import Image, UnidentifiedImageError

from posts.models import Category, Post, Series, Tag
from posts.services import markdown_link_count, render_markdown

from .models import Profile

MAX_COVER_IMAGE_SIZE = 2 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}


def validate_image_upload(image, label):
    if not isinstance(image, UploadedFile):
        return image
    if image.size > MAX_COVER_IMAGE_SIZE:
        raise ValidationError(
            _("%(label)s images must be 2 MB or smaller.") % {"label": label}
        )

    try:
        with Image.open(image) as opened_image:
            image_format = opened_image.format
            opened_image.verify()
    except (
        Image.DecompressionBombError,
        OSError,
        UnidentifiedImageError,
        ValueError,
    ):
        raise ValidationError(_("Upload a valid JPEG, PNG, or WebP image.")) from None

    extension = ALLOWED_IMAGE_FORMATS.get(image_format)
    if extension is None:
        raise ValidationError(_("Upload a valid JPEG, PNG, or WebP image."))

    image.name = f"upload{extension}"
    image.seek(0)
    return image


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True, label=_("Email address"))

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")


class OwnedSeriesFormMixin:
    def __init__(self, *args, author=None, **kwargs):
        language = kwargs.pop("language", None)
        super().__init__(*args, **kwargs)
        if language and not self.instance.pk:
            self.fields["language"].initial = language
        author = author or getattr(self.instance, "author", None)
        self.fields["series_order"].required = False
        self.fields["series_order"].initial = 1
        self.fields["series"].queryset = (
            Series.objects.filter(author=author).order_by("title")
            if author
            else Series.objects.none()
        )

    def clean_series_order(self):
        order = self.cleaned_data.get("series_order")
        return 1 if order is None else order


class PostForm(OwnedSeriesFormMixin, forms.ModelForm):
    class Meta:
        model = Post
        labels = {
            "title": _("Title"),
            "slug": _("URL slug"),
            "body": _("Article body"),
            "cover_image": _("Cover image"),
            "cover_alt": _("Cover image description"),
            "excerpt": _("Excerpt"),
            "language": _("Article language"),
            "status": _("Status"),
            "published_at": _("Publication date"),
            "series": _("Series"),
            "series_order": _("Position in series"),
            "categories": _("Categories"),
            "tags": _("Tags"),
        }
        fields = (
            "title",
            "slug",
            "body",
            "cover_image",
            "cover_alt",
            "excerpt",
            "language",
            "status",
            "published_at",
            "series",
            "series_order",
            "categories",
            "tags",
        )
        widgets = {
            "body": forms.Textarea(attrs={"rows": 18}),
            "published_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["published_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["published_at"].required = False
        self.fields["status"].choices = [
            choice
            for choice in self.fields["status"].choices
            if choice[0] != Post.Status.REMOVED
        ]


class SubmissionForm(OwnedSeriesFormMixin, forms.ModelForm):
    title = forms.CharField(min_length=5, max_length=150, label=_("Title"))
    category = forms.ModelChoiceField(
        queryset=Category.objects.order_by("name"),
        required=False,
        empty_label=_("Choose a category"),
        label=_("Category"),
    )
    tags = forms.CharField(
        required=False,
        help_text=_("Separate up to five tags with commas."),
        label=_("Tags"),
    )
    website = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Post
        labels = {
            "excerpt": _("Short introduction"),
            "body": _("Article body"),
            "language": _("Article language"),
            "cover_image": _("Cover image"),
            "cover_alt": _("Cover image description"),
            "series": _("Series"),
            "series_order": _("Position in series"),
        }
        fields = (
            "title",
            "excerpt",
            "body",
            "language",
            "cover_image",
            "cover_alt",
            "series",
            "series_order",
        )
        widgets = {
            "excerpt": forms.Textarea(attrs={"rows": 3}),
            "body": forms.Textarea(
                attrs={
                    "rows": 18,
                    "minlength": 100,
                    "data-markdown-editor": "",
                }
            ),
        }

    def clean_title(self):
        return self.cleaned_data["title"].strip()

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) < 100:
            raise ValidationError(_("The body must be at least 100 characters."))
        if markdown_link_count(body) > 10:
            raise ValidationError(_("Posts may contain at most 10 links."))
        return body

    def clean_tags(self):
        raw_tags = self.cleaned_data["tags"]
        tags = []
        seen = set()
        for value in raw_tags.split(","):
            name = value.strip()
            normalized = name.casefold()
            if name and normalized not in seen:
                if len(name) > 80:
                    raise ValidationError(_("Each tag must be 80 characters or fewer."))
                tags.append(name)
                seen.add(normalized)
        if len(tags) > 5:
            raise ValidationError(_("Choose no more than five tags."))
        return tags

    def clean_website(self):
        if self.cleaned_data["website"]:
            raise ValidationError(
                _("The form could not be submitted. Please try again.")
            )
        return ""

    def clean_cover_image(self):
        return validate_image_upload(self.cleaned_data.get("cover_image"), _("Cover"))

    def generated_excerpt(self):
        excerpt = self.cleaned_data.get("excerpt", "").strip()
        if excerpt:
            return excerpt
        plain_text = " ".join(
            strip_tags(render_markdown(self.cleaned_data["body"])).split()
        )
        return plain_text[:300]

    def tags_for_save(self):
        return [
            Tag.objects.get_or_create(name=name)[0]
            for name in self.cleaned_data["tags"]
        ]


class ProfileForm(forms.ModelForm):
    social_links = forms.CharField(
        required=False,
        help_text=_("Add one http(s) URL per line."),
        label=_("Social links"),
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    class Meta:
        model = Profile
        labels = {
            "avatar": _("Profile photo"),
            "bio": _("Biography"),
            "website": _("Website"),
            "email_notifications": _("Email notifications"),
            "weekly_digest": _("Weekly digest"),
        }
        fields = (
            "avatar",
            "bio",
            "website",
            "email_notifications",
            "weekly_digest",
        )
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4, "maxlength": 300}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["social_links"].initial = "\n".join(
            self.instance.social_links or []
        )

    def clean_avatar(self):
        return validate_image_upload(self.cleaned_data.get("avatar"), _("Avatar"))

    def clean_social_links(self):
        validator = URLValidator(schemes=["http", "https"])
        links = []
        for value in self.cleaned_data["social_links"].splitlines():
            link = value.strip()
            if not link:
                continue
            try:
                validator(link)
            except ValidationError:
                raise ValidationError(
                    _("Enter valid http(s) URLs, one per line.")
                ) from None
            if link not in links:
                links.append(link)
        return links

    def save(self, commit=True):
        profile = super().save(commit=False)
        profile.social_links = self.cleaned_data["social_links"]
        if commit:
            profile.save()
            self.save_m2m()
        return profile


class SeriesForm(forms.ModelForm):
    class Meta:
        model = Series
        labels = {"title": _("Title"), "description": _("Description")}
        fields = ("title", "description")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }
