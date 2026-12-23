import json
import logging

from django.test import SimpleTestCase

from config.logging import JsonFormatter


class JsonFormatterTests(SimpleTestCase):
    def test_formats_structured_log_record(self):
        record = logging.LogRecord(
            name="django.request",
            level=logging.WARNING,
            pathname="test",
            lineno=1,
            msg="Request failed",
            args=(),
            exc_info=None,
        )

        payload = json.loads(JsonFormatter().format(record))

        self.assertEqual(payload["level"], "WARNING")
        self.assertEqual(payload["logger"], "django.request")
        self.assertEqual(payload["message"], "Request failed")
        self.assertIn("timestamp", payload)
