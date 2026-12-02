from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.views import (
    LoginView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.urls import reverse, reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from posts.models import Post
from posts.services import render_markdown

from .forms import PostForm, RegistrationForm


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("accounts:login")


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_staff


class OwnedPostMixin:
    def get_queryset(self):
        return Post.objects.filter(author=self.request.user).select_related("author")


class PostDashboardView(StaffRequiredMixin, ListView):
    template_name = "accounts/post_dashboard.html"
    context_object_name = "posts"

    def get_queryset(self):
        return Post.objects.filter(author=self.request.user).order_by("-updated_at")


class PostCreateView(StaffRequiredMixin, CreateView):
    form_class = PostForm
    template_name = "accounts/post_form.html"

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("accounts:post-preview", kwargs={"pk": self.object.pk})


class PostUpdateView(StaffRequiredMixin, OwnedPostMixin, UpdateView):
    form_class = PostForm
    template_name = "accounts/post_form.html"

    def get_success_url(self):
        return reverse("accounts:post-preview", kwargs={"pk": self.object.pk})


class PostDeleteView(StaffRequiredMixin, OwnedPostMixin, DeleteView):
    template_name = "accounts/post_confirm_delete.html"
    success_url = reverse_lazy("accounts:dashboard")


class PostPreviewView(StaffRequiredMixin, OwnedPostMixin, DetailView):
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
