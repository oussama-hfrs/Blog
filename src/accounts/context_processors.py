from django.conf import settings

from .models import Notification


def unread_notification_count(request):
    count = 0
    if request.user.is_authenticated:
        count = Notification.objects.filter(
            recipient=request.user,
            read=False,
        ).count()
    return {"unread_notification_count": count}


def language_alternates(request):
    remaining_path = request.path.lstrip("/")
    alternates = []
    for language_code, _language_name in settings.LANGUAGES:
        target_path = f"/{language_code}/"
        if remaining_path:
            target_path = f"/{language_code}/{remaining_path}"
        alternates.append(
            {
                "code": language_code,
                "url": request.build_absolute_uri(target_path),
            }
        )
    return {
        "language_alternates": alternates,
        "x_default_url": request.build_absolute_uri(request.path),
    }
