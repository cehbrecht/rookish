"""Forward WPS HTTP requests without rewriting response URLs."""

from collections.abc import Mapping
import logging

import requests
from urllib3.exceptions import ReadTimeoutError
from werkzeug.datastructures import Headers
from werkzeug.http import remove_hop_by_hop_headers
from werkzeug.wrappers import Request, Response


FORWARDED_HEADER = "X-Cuckoo-Forwarded"


def _forward_headers(headers: Headers | Mapping[str, str]) -> dict[str, str]:
    """Remove hop-by-hop and transport-specific headers before forwarding."""
    connection = headers.get("Connection", "")
    excluded = {name.strip().lower() for name in connection.split(",")} | {"host", "content-length"}
    result = [(key, value) for key, value in headers.items() if key.lower() not in excluded]
    remove_hop_by_hop_headers(result)
    return dict(result)


def forward_request(request: Request, endpoint: str, body: bytes | None, *, timeout: float, logger: logging.Logger) -> Response:
    """Forward once and preserve the remote response and its URLs.

    Parameters
    ----------
    request : werkzeug.wrappers.Request
        Incoming request supplying the method, query string, and headers.
    endpoint : str
        Remote WPS endpoint.
    body : bytes or None
        Original POST body, or None for GET requests.
    timeout : float
        Connection and read timeout in seconds.
    logger : logging.Logger
        Logger for transport errors.

    Returns
    -------
    werkzeug.wrappers.Response
        Remote response, or a 502/504 response on transport failure.
    """
    headers = _forward_headers(request.headers)
    headers[FORWARDED_HEADER] = "1"
    query = request.environ.get("QUERY_STRING", "")
    url = f"{endpoint}?{query}" if query else endpoint
    try:
        with requests.request(request.method, url, data=body, headers=headers, timeout=timeout, allow_redirects=False) as remote:
            # requests decodes Content-Encoding. Keep the XML unchanged and
            # let Werkzeug recalculate its length for the decoded bytes.
            response_headers = {key: value for key, value in _forward_headers(remote.headers).items() if key.lower() != "content-encoding"}
            return Response(remote.content, status=remote.status_code, headers=response_headers)
    except requests.RequestException as error:
        # Requests wraps urllib3 body-read timeouts in ConnectionError,
        # including during eager response consumption in requests.request.
        if isinstance(error, requests.Timeout) or (
            isinstance(error, requests.ConnectionError) and error.args and isinstance(error.args[0], ReadTimeoutError)
        ):
            logger.warning("Cuckoo forwarding timed out endpoint=%r", endpoint)
            return Response("Cuckoo: remote WPS timed out.\n", status=504, mimetype="text/plain")
        logger.warning("Cuckoo forwarding failed endpoint=%r", endpoint)
        return Response("Cuckoo: remote WPS connection failed.\n", status=502, mimetype="text/plain")
