from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DeleteView, FormView, TemplateView, UpdateView

from accounts.models import Notification, Profile
from accounts.services import create_notification
from posts.models import Post
from posts.services import published_posts

from .forms import CommentEditForm, CommentForm, ReportForm
from .models import Comment, Report
from .services import (
    DuplicateReportError,
    create_comment,
    create_report,
    is_rate_limited,
)


class CommentCreateView(LoginRequiredMixin, FormView):
    template_name = "comments/comment_form.html"
    form_class = CommentForm

    def dispatch(self, request, *args, **kwargs):
        self.post_object = get_object_or_404(
            published_posts(),
            slug=kwargs["post_slug"],
        )
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["post"] = self.post_object
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["post"] = self.post_object
        return kwargs

    def get_initial(self):
        initial = super().get_initial()
        parent_id = self.request.GET.get("parent")
        if parent_id and parent_id.isdecimal():
            parent = Comment.objects.filter(
                post=self.post_object,
                approved=True,
                hidden=False,
                is_deleted=False,
                pk=parent_id,
            ).first()
            if parent:
                initial["parent"] = parent
        return initial

    def form_valid(self, form):
        if is_rate_limited(self.request.user):
            form.add_error(
                None,
                _("Please wait a few minutes before submitting another comment."),
            )
            return self.form_invalid(form)

        comment = create_comment(
            post=self.post_object,
            author=self.request.user,
            body=form.cleaned_data["body"],
            parent=form.cleaned_data["parent"],
        )
        messages.success(
            self.request,
            (
                _("Your comment is now visible.")
                if comment.approved
                else _("Your comment was submitted and is awaiting moderation.")
            ),
        )
        return redirect(self.get_success_url())

    def get_success_url(self):
        return f"{reverse('posts:detail', args=[self.post_object.slug])}#comments"


class OwnedCommentMixin:
    def get_queryset(self):
        return Comment.objects.filter(author=self.request.user, is_deleted=False)


class CommentUpdateView(LoginRequiredMixin, OwnedCommentMixin, UpdateView):
    form_class = CommentEditForm
    template_name = "comments/comment_edit.html"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(created_at__gte=timezone.now() - timedelta(minutes=15))
        )

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, _("Your comment has been updated."))
        return response

    def get_success_url(self):
        return f"{reverse('posts:detail', args=[self.object.post.slug])}#comments"


class CommentDeleteView(LoginRequiredMixin, OwnedCommentMixin, DeleteView):
    template_name = "comments/comment_confirm_delete.html"

    def form_valid(self, form):
        post_url = reverse("posts:detail", args=[self.object.post.slug])
        if self.object.replies.exists():
            self.object.is_deleted = True
            self.object.body = ""
            self.object.save(update_fields=["is_deleted", "body", "updated_at"])
            messages.success(self.request, _("Your comment was deleted."))
            return redirect(f"{post_url}#comments")

        messages.success(self.request, _("Your comment was deleted."))
        return super().form_valid(form)

    def get_success_url(self):
        return f"{reverse('posts:detail', args=[self.object.post.slug])}#comments"


class ReportCreateView(LoginRequiredMixin, FormView):
    template_name = "comments/report_form.html"
    form_class = ReportForm
    content_kind = None

    def dispatch(self, request, *args, **kwargs):
        if self.content_kind == "post":
            self.target = get_object_or_404(published_posts(), pk=kwargs["pk"])
        elif self.content_kind == "comment":
            self.target = get_object_or_404(
                Comment.objects.filter(
                    post__in=published_posts(),
                    approved=True,
                    hidden=False,
                    is_deleted=False,
                ).select_related("post", "author"),
                pk=kwargs["pk"],
            )
        else:
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["target"] = self.target
        return context

    def form_valid(self, form):
        try:
            _created_report, auto_hidden = create_report(
                target=self.target,
                reporter=self.request.user,
                reason=form.cleaned_data["reason"],
                note=form.cleaned_data["note"],
            )
        except DuplicateReportError:
            form.add_error(None, _("You have already reported this item."))
            return self.form_invalid(form)

        message = (
            _("This item was hidden and flagged for staff review.")
            if auto_hidden
            else _("Your report was sent to the moderation team.")
        )
        messages.success(self.request, message)
        if auto_hidden and isinstance(self.target, Post):
            return redirect("posts:home")
        return redirect(self.get_success_url())

    def get_success_url(self):
        post = self.target if isinstance(self.target, Post) else self.target.post
        return f"{reverse('posts:detail', args=[post.slug])}#comments"


class ModerationQueueView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = "comments/moderation_queue.html"

    def test_func(self):
        return self.request.user.is_staff

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        post_content_type = ContentType.objects.get_for_model(Post)
        comment_type = ContentType.objects.get_for_model(Comment)
        reports = list(
            Report.objects.filter(
                Q(status=Report.Status.OPEN)
                | Q(
                    content_type=post_content_type,
                    object_id__in=Post.objects.filter(
                        status=Post.Status.REMOVED,
                    ).values("pk"),
                )
                | Q(
                    content_type=comment_type,
                    object_id__in=Comment.objects.filter(hidden=True).values("pk"),
                )
            )
            .select_related("content_type", "reporter")
            .order_by("-created_at")
        )

        post_ids = {
            report.object_id
            for report in reports
            if report.content_type_id == post_content_type.pk
        }
        comment_ids = {
            report.object_id
            for report in reports
            if report.content_type_id == comment_type.pk
        }
        posts = Post.objects.filter(pk__in=post_ids).select_related("author").in_bulk()
        comments = (
            Comment.objects.filter(pk__in=comment_ids)
            .select_related("author", "post")
            .in_bulk()
        )
        queue = []
        for report in reports:
            target = (
                posts.get(report.object_id)
                if report.content_type_id == post_content_type.pk
                else comments.get(report.object_id)
            )
            if target:
                report.target = target
                report.target_author = target.author
                queue.append(report)
        context["reports"] = queue
        return context


class ModerationActionView(LoginRequiredMixin, UserPassesTestMixin, View):
    def test_func(self):
        return self.request.user.is_staff

    def post(self, request, report_id):
        report = get_object_or_404(
            Report.objects.select_related("content_type"),
            pk=report_id,
        )
        target = report.content_object
        if not isinstance(target, (Post, Comment)):
            raise Http404

        action = request.POST.get("action")
        if action == "restore":
            was_removed = isinstance(target, Post) and (
                target.status == Post.Status.REMOVED
            )
            self.restore(target)
            if was_removed:
                create_notification(
                    recipient=target.author,
                    actor=request.user,
                    verb=Notification.Verb.POST_RESTORED,
                    target=target,
                )
            message = _("The item was restored.")
        elif action == "remove":
            reason = request.POST.get("removal_reason", "").strip()
            was_published = isinstance(target, Post) and (
                target.status != Post.Status.REMOVED
            )
            self.remove(target, reason)
            if was_published:
                create_notification(
                    recipient=target.author,
                    actor=request.user,
                    verb=Notification.Verb.POST_REMOVED,
                    target=target,
                )
            message = _("The item was removed.")
        elif action == "ban":
            profile, _created = Profile.objects.get_or_create(user=target.author)
            profile.banned_from_publishing = True
            profile.save(update_fields=["banned_from_publishing"])
            message = _("The author is now blocked from publishing.")
        else:
            messages.error(request, _("Choose a valid moderation action."))
            return redirect("moderation_queue")

        Report.objects.filter(
            content_type=report.content_type,
            object_id=report.object_id,
        ).update(
            status=Report.Status.REVIEWED,
            reviewed_at=timezone.now(),
            reviewed_by=request.user,
        )
        messages.success(request, message)
        return redirect("moderation_queue")

    @staticmethod
    def restore(target):
        if isinstance(target, Post):
            target.status = Post.Status.PUBLISHED
            target.removed_reason = ""
            if target.published_at is None:
                target.published_at = timezone.now()
            target.save(update_fields=["status", "removed_reason", "published_at"])
        else:
            target.hidden = False
            target.removed_reason = ""
            target.save(update_fields=["hidden", "removed_reason"])

    @staticmethod
    def remove(target, reason):
        removal_reason = reason[:500] or "Removed by staff after review."
        if isinstance(target, Post):
            target.status = Post.Status.REMOVED
            target.removed_reason = removal_reason
            target.save(update_fields=["status", "removed_reason"])
        else:
            target.hidden = True
            target.removed_reason = removal_reason
            target.save(update_fields=["hidden", "removed_reason"])
