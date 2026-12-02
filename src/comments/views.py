from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import FormView

from posts.services import published_posts

from .forms import CommentForm
from .services import create_comment, is_rate_limited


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

    def form_valid(self, form):
        if is_rate_limited(self.request.user):
            form.add_error(
                None,
                "Please wait a few minutes before submitting another comment.",
            )
            return self.form_invalid(form)

        create_comment(
            post=self.post_object,
            author=self.request.user,
            body=form.cleaned_data["body"],
        )
        messages.success(
            self.request,
            "Your comment was submitted and is awaiting moderation.",
        )
        return redirect(self.get_success_url())

    def get_success_url(self):
        return f"{reverse('posts:detail', args=[self.post_object.slug])}#comments"
