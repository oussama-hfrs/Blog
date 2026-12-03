from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.utils.html import strip_tags
from PIL import Image, UnidentifiedImageError

from posts.models import Category, Post, Tag
from posts.services import markdown_link_count, render_markdown

MAX_COVER_IMAGE_SIZE = 2 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = (
            "title",
            "slug",
            "body",
            "cover_image",
            "excerpt",
            "status",
            "published_at",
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


class SubmissionForm(forms.ModelForm):
    title = forms.CharField(min_length=5, max_length=150)
    category = forms.ModelChoiceField(
        queryset=Category.objects.order_by("name"),
        required=False,
        empty_label="Choose a category",
    )
    tags = forms.CharField(
        required=False,
        help_text="Separate up to five tags with commas.",
    )
    website = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Post
        fields = ("title", "post_type", "excerpt", "body", "cover_image")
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
            raise ValidationError("The body must be at least 100 characters.")
        if markdown_link_count(body) > 10:
            raise ValidationError("Posts may contain at most 10 links.")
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
                    raise ValidationError("Each tag must be 80 characters or fewer.")
                tags.append(name)
                seen.add(normalized)
        if len(tags) > 5:
            raise ValidationError("Choose no more than five tags.")
        return tags

    def clean_website(self):
        if self.cleaned_data["website"]:
            raise ValidationError("The form could not be submitted. Please try again.")
        return ""

    def clean_cover_image(self):
        image = self.cleaned_data.get("cover_image")
        if not image:
            return image
        if image.size > MAX_COVER_IMAGE_SIZE:
            raise ValidationError("Cover images must be 2 MB or smaller.")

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
            raise ValidationError("Upload a valid JPEG, PNG, or WebP image.") from None

        extension = ALLOWED_IMAGE_FORMATS.get(image_format)
        if extension is None:
            raise ValidationError("Upload a valid JPEG, PNG, or WebP image.")

        image.name = f"cover{extension}"
        image.seek(0)
        return image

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
