from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.core import signing
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    FormView,
    ListView,
    TemplateView,
    UpdateView,
)

from posts.models import Post
from posts.services import (
    author_dashboard_totals,
    author_posts_with_stats,
    published_posts,
    render_markdown,
    submission_rate_limit_message,
)

from .forms import (
    PostForm,
    ProfileForm,
    RegistrationForm,
    SeriesForm,
    SubmissionForm,
)
from .models import Follow, Notification, Profile
from .services import DIGEST_UNSUBSCRIBE_SALT, create_notification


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
        requested_sort = self.request.GET.get("sort", "-updated_at")
        posts, self.sort = author_posts_with_stats(self.request.user, requested_sort)
        return posts

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["author_totals"], context["daily_views"] = author_dashboard_totals(
            self.request.user
        )
        context["sort_links"] = {
            key: key if self.sort == f"-{key}" else f"-{key}"
            for key in ("views", "likes", "bookmarks", "comments")
        }
        return context


class PostCreateView(LoginRequiredMixin, CreateView):
    template_name = "accounts/post_form.html"
    submission_mode = False

    def get_form_class(self):
        if self.submission_mode:
            return SubmissionForm
        return PostForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["author"] = self.request.user
        kwargs["language"] = get_language()
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["submission_mode"] = self.submission_mode
        return context

    def dispatch(self, request, *args, **kwargs):
        profile = (
            getattr(request.user, "profile", None)
            if request.user.is_authenticated
            else None
        )
        if self.submission_mode and profile and profile.banned_from_publishing:
            messages.error(
                request, _("Your account is currently blocked from publishing.")
            )
            return redirect("my_posts")
        return super().dispatch(request, *args, **kwargs)

    @transaction.atomic
    def form_valid(self, form):
        if message := submission_rate_limit_message(self.request.user):
            form.add_error(None, message)
            return self.form_invalid(form)

        action = None
        if self.submission_mode:
            action = self.request.POST.get("action")
            if action not in {"publish", "draft"}:
                form.add_error(None, _("Choose whether to publish or save a draft."))
                return self.form_invalid(form)
            form.instance.status = (
                Post.Status.PUBLISHED if action == "publish" else Post.Status.DRAFT
            )
            form.instance.published_at = timezone.now() if action == "publish" else None
            form.instance.excerpt = form.generated_excerpt()

        profile = getattr(self.request.user, "profile", None)
        if (
            profile
            and profile.banned_from_publishing
            and form.instance.status == Post.Status.PUBLISHED
        ):
            form.add_error(
                None, _("Your account is currently blocked from publishing.")
            )
            return self.form_invalid(form)

        if (
            form.instance.status == Post.Status.PUBLISHED
            and settings.REQUIRE_VERIFIED_EMAIL_TO_PUBLISH
            and not getattr(
                getattr(self.request.user, "profile", None),
                "email_verified",
                False,
            )
        ):
            form.add_error(None, _("Verify your email address before publishing."))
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
                _("Your post is published.")
                if action == "publish"
                else _("Draft saved."),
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

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["author"] = self.request.user
        return kwargs

    def get_form(self, form_class=None):
        self.original_status = self.object.status
        self.original_published_at = self.object.published_at
        return super().get_form(form_class)

    def form_valid(self, form):
        profile = getattr(self.request.user, "profile", None)
        if (
            self.original_status != Post.Status.PUBLISHED
            and form.instance.status == Post.Status.PUBLISHED
            and profile
            and profile.banned_from_publishing
        ):
            form.add_error(
                None, _("Your account is currently blocked from publishing.")
            )
            return self.form_invalid(form)
        if self.original_status == Post.Status.PUBLISHED:
            form.instance.status = Post.Status.PUBLISHED
            form.instance.published_at = self.original_published_at
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("accounts:post-preview", kwargs={"pk": self.object.pk})


class SeriesCreateView(LoginRequiredMixin, CreateView):
    form_class = SeriesForm
    template_name = "accounts/series_form.html"

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("accounts:post-create")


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


class ProfileSettingsView(LoginRequiredMixin, FormView):
    form_class = ProfileForm
    template_name = "accounts/profile_settings.html"
    success_url = reverse_lazy("profile_settings")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = self.request.user.profile
        return kwargs

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Your profile has been updated."))
        return super().form_valid(form)


class PublicProfileView(DetailView):
    model = Profile
    template_name = "accounts/public_profile.html"
    context_object_name = "profile"

    def get_object(self, queryset=None):
        return get_object_or_404(
            Profile.objects.select_related("user")
            .annotate(
                published_post_count=Count(
                    "user__posts",
                    distinct=True,
                    filter=Q(
                        user__posts__status=Post.Status.PUBLISHED,
                        user__posts__published_at__lte=timezone.now(),
                    ),
                ),
                follower_count=Count("user__followers", distinct=True),
            )
            .filter(user__username=self.kwargs["username"])
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["author"] = self.object.user
        context["posts"] = published_posts().filter(author=self.object.user)
        context["follower_count"] = self.object.follower_count
        context["is_following"] = (
            self.request.user.is_authenticated
            and self.request.user != self.object.user
            and Follow.objects.filter(
                follower=self.request.user,
                author=self.object.user,
            ).exists()
        )
        return context


class FollowToggleView(LoginRequiredMixin, View):
    def post(self, request, username):
        author = get_object_or_404(get_user_model(), username=username)
        if author == request.user:
            messages.error(request, _("You cannot follow your own profile."))
            return redirect("public_profile", username=username)

        follow, created = Follow.objects.get_or_create(
            follower=request.user,
            author=author,
        )
        if created:
            create_notification(
                recipient=author,
                actor=request.user,
                verb=Notification.Verb.NEW_FOLLOWER,
                target=request.user,
            )
            messages.success(
                request,
                _("You are now following %(username)s.")
                % {"username": author.get_username()},
            )
        else:
            follow.delete()
            messages.success(
                request,
                _("You unfollowed %(username)s.") % {"username": author.get_username()},
            )
        return redirect("public_profile", username=username)


class FollowingPostListView(LoginRequiredMixin, ListView):
    template_name = "accounts/following.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        return (
            published_posts()
            .filter(
                author__followers__follower=self.request.user,
            )
            .distinct()
        )


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "accounts/notifications.html"
    context_object_name = "notifications"
    paginate_by = 20

    def get_queryset(self):
        return (
            Notification.objects.filter(recipient=self.request.user)
            .select_related("actor", "content_type")
            .prefetch_related("target")
        )


class NotificationMarkReadView(LoginRequiredMixin, View):
    def post(self, request, pk):
        notification = get_object_or_404(
            Notification,
            pk=pk,
            recipient=request.user,
        )
        notification.read = True
        notification.save(update_fields=["read"])
        return redirect("notifications")


class NotificationMarkAllReadView(LoginRequiredMixin, View):
    def post(self, request):
        Notification.objects.filter(
            recipient=request.user,
            read=False,
        ).update(read=True)
        messages.success(request, _("All notifications have been marked as read."))
        return redirect("notifications")


class WeeklyDigestUnsubscribeView(View):
    def get_user(self, token):
        try:
            data = signing.loads(
                token,
                salt=DIGEST_UNSUBSCRIBE_SALT,
            )
        except signing.BadSignature:
            raise Http404 from None

        if not isinstance(data, dict):
            raise Http404
        user = get_user_model().objects.filter(pk=data.get("user_id")).first()
        if user is None:
            raise Http404
        return user

    def get(self, request, token):
        self.get_user(token)
        return render(
            request,
            "accounts/digest_unsubscribe.html",
            {"token": token, "unsubscribed": False},
        )

    def post(self, request, token):
        user = self.get_user(token)
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.weekly_digest = False
        profile.save(update_fields=["weekly_digest"])
        return render(
            request,
            "accounts/digest_unsubscribe.html",
            {"token": token, "unsubscribed": True},
        )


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
