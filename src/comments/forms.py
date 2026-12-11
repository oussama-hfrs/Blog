from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import Comment, Report


class CommentForm(forms.ModelForm):
    parent = forms.ModelChoiceField(
        queryset=Comment.objects.none(),
        required=False,
        widget=forms.HiddenInput,
    )
    website = forms.CharField(
        required=False,
        widget=forms.HiddenInput,
    )

    class Meta:
        model = Comment
        fields = ("body",)
        labels = {"body": _("Comment")}
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": _("Share a thoughtful response"),
                }
            ),
        }

    def __init__(self, *args, post=None, **kwargs):
        super().__init__(*args, **kwargs)
        if post is not None:
            self.fields["parent"].queryset = Comment.objects.filter(
                post=post,
                approved=True,
                hidden=False,
                is_deleted=False,
            ).select_related("parent")

    def clean_website(self):
        if self.cleaned_data["website"]:
            raise ValidationError(
                _("The form could not be submitted. Please try again.")
            )
        return ""


class CommentEditForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ("body",)
        labels = {"body": _("Comment")}
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": _("Share a thoughtful response"),
                }
            ),
        }


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ("reason", "note")
        labels = {"reason": _("Reason"), "note": _("Additional context")}
        widgets = {
            "note": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": _(
                        "Add context for the moderation team (optional)"
                    ),
                }
            ),
        }
