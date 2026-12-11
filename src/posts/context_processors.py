from django.conf import settings
from django.urls import translate_url


def language_alternates(request):
    urls = {}
    for language_code, _ in settings.LANGUAGES:
        translated_url = translate_url(request.get_full_path(), language_code)
        if translated_url:
            urls[language_code] = request.build_absolute_uri(translated_url)
    return {
        "hreflang_urls": urls,
        "x_default_url": urls.get("en"),
    }
