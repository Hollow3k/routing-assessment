import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..errors import ServiceError

_session = requests.Session()
_session.headers["User-Agent"] = "weather-truck-routing/1.0"
_session.mount(
    "https://",
    HTTPAdapter(
        pool_maxsize=16,
        max_retries=Retry(
            total=2,
            read=0,  # a request that timed out once would only double the wait
            backoff_factor=0.5,
            # Not 429: free services can ask for a wait of nearly a minute, so report it instead.
            status_forcelist=(502, 503, 504),
            allowed_methods=("GET", "POST"),  # every call here is a read
            raise_on_status=False,
        ),
    ),
)


def request_json(service, method, url, timeout=30, **kwargs):
    """Returns (status code, parsed body).

    Request errors are replaced rather than chained: their text includes the URL,
    and TomTom's URL contains the API key.
    """
    try:
        response = _session.request(method, url, timeout=timeout, **kwargs)
    except requests.RequestException:
        raise ServiceError(
            "service_unavailable", f"{service} did not respond. Please try again."
        ) from None
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, {}
