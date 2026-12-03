from importlib import import_module

from django.apps import AppConfig


class PostsConfig(AppConfig):
    name = "posts"

    def ready(self):
        import_module(".signals", package=self.name)
