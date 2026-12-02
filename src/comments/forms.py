from django import forms
from django.core.exceptions import ValidationError

from .models import Comment


class CommentForm(forms.ModelForm):
    website = forms.CharField(
        required=False,
        widget=forms.HiddenInput,
    )

    class Meta:
        model = Comment
        fields = ("body",)
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": "Share a thoughtful response",
                }
            ),
        }

    def clean_website(self):
        if self.cleaned_data["website"]:
            raise ValidationError("The form could not be submitted. Please try again.")
        return ""
