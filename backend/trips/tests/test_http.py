from django.test import SimpleTestCase

from trips.clients.http import _session


class RetryTests(SimpleTestCase):
    def setUp(self):
        self.retry = _session.get_adapter("https://example.com").max_retries

    def test_rate_limit_is_reported_instead_of_waited_out(self):
        self.assertFalse(self.retry.is_retry("GET", 429, has_retry_after=True))

    def test_brief_server_errors_are_retried(self):
        self.assertTrue(self.retry.is_retry("GET", 503))
