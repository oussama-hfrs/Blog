from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.http import JsonResponse
from django.views import View


class CronCommandView(View):
    command_name = ""

    def get(self, request, *args, **kwargs):
        expected = settings.CRON_SECRET
        provided = request.headers.get("Authorization")
        if not expected or provided != f"Bearer {expected}":
            return JsonResponse({"detail": "Unauthorized"}, status=401)

        output = StringIO()
        call_command(self.command_name, stdout=output)
        return JsonResponse({"ok": True, "output": output.getvalue().strip()})


class CronDailyArticleView(CronCommandView):
    command_name = "generate_daily_article"


class CronWeeklyDigestView(CronCommandView):
    command_name = "send_weekly_digest"
