from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.db import transaction
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from posts.models import Post
from posts.services import render_markdown, submission_rate_limit_message

from .forms import PostForm, RegistrationForm, SubmissionForm


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("accounts:login")


class OwnedPostMixin:
    def get_queryset(self):
        return Post.objects.filter(author=self.request.user).select_related("author")


class PostDashboardView(LoginRequiredMixin, ListView):
    template_name = "accounts/post_dashboard.html"
    context_object_name = "posts"

    def get_queryset(self):
        return Post.objects.filter(author=self.request.user).order_by("-updated_at")


class PostCreateView(LoginRequiredMixin, CreateView):
    template_name = "accounts/post_form.html"
    submission_mode = False

    def get_form_class(self):
        if self.submission_mode:
            return SubmissionForm
        return PostForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["submission_mode"] = self.submission_mode
        return context

    @transaction.atomic
    def form_valid(self, form):
        if message := submission_rate_limit_message(self.request.user):
            form.add_error(None, message)
            return self.form_invalid(form)

        action = None
        if self.submission_mode:
            action = self.request.POST.get("action")
            if action not in {"publish", "draft"}:
                form.add_error(None, "Choose whether to publish or save a draft.")
                return self.form_invalid(form)
            form.instance.status = (
                Post.Status.PUBLISHED if action == "publish" else Post.Status.DRAFT
            )
            form.instance.published_at = timezone.now() if action == "publish" else None
            form.instance.excerpt = form.generated_excerpt()

        if (
            form.instance.status == Post.Status.PUBLISHED
            and settings.REQUIRE_VERIFIED_EMAIL_TO_PUBLISH
            and not getattr(
                getattr(self.request.user, "profile", None),
                "email_verified",
                False,
            )
        ):
            form.add_error(None, "Verify your email address before publishing.")
            return self.form_invalid(form)

        form.instance.author = self.request.user
        response = super().form_valid(form)
        if self.submission_mode:
            category = form.cleaned_data["category"]
            if category:
                self.object.categories.set([category])
            else:
                self.object.categories.clear()
            self.object.tags.set(form.tags_for_save())
            messages.success(
                self.request,
                "Your post is published." if action == "publish" else "Draft saved.",
                extra_tags="clear-post-draft",
            )
        return response

    def get_success_url(self):
        if self.submission_mode and self.object.status == Post.Status.PUBLISHED:
            return self.object.get_absolute_url()
        return reverse("accounts:post-preview", kwargs={"pk": self.object.pk})


class PostUpdateView(LoginRequiredMixin, OwnedPostMixin, UpdateView):
    form_class = PostForm
    template_name = "accounts/post_form.html"

    def get_form(self, form_class=None):
        self.original_status = self.object.status
        self.original_published_at = self.object.published_at
        return super().get_form(form_class)

    def form_valid(self, form):
        if self.original_status == Post.Status.PUBLISHED:
            form.instance.status = Post.Status.PUBLISHED
            form.instance.published_at = self.original_published_at
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("accounts:post-preview", kwargs={"pk": self.object.pk})


class PostDeleteView(LoginRequiredMixin, OwnedPostMixin, DeleteView):
    template_name = "accounts/post_confirm_delete.html"
    success_url = reverse_lazy("accounts:dashboard")


class PostPreviewView(LoginRequiredMixin, OwnedPostMixin, DetailView):
    template_name = "accounts/post_preview.html"
    context_object_name = "post"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rendered_body"] = render_markdown(self.object.body)
        return context


class AccountProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["profile"] = self.request.user
        return context


class BlogLoginView(LoginView):
    template_name = "accounts/login.html"


class BlogPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.html"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password-reset-done")


class BlogPasswordResetDoneView(PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class BlogPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password-reset-complete")


class BlogPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
