"""Coordinate local WSGI execution and static remote routing."""

from collections.abc import Iterable, Mapping
import logging
import math
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from werkzeug.wrappers import Request, Response

from .forwarding import FORWARDED_HEADER, forward_request
from .inspection import inspect_request
from .routing import extract_datasets, validate_routes


class Cuckoo:
    """Inspect WPS requests and forward Execute requests by dataset ID.

    Parameters
    ----------
    app : callable
        Local WSGI application.
    logger : logging.Logger, optional
        Metadata logger; defaults to ``cuckoo``.
    routes : mapping, optional
        Exact dataset IDs mapped to absolute HTTP(S) WPS URLs. Missing IDs
        and values of None use the local application.
    timeout : float, optional
        Connection and read timeout in seconds, default 30.
    """

    def __init__(
        self,
        app: WSGIApplication,
        logger: logging.Logger | None = None,
        routes: Mapping[str, str | None] | None = None,
        timeout: float = 30,
    ) -> None:
        self.app = app
        self.logger = logger if logger is not None else logging.getLogger("cuckoo")
        self.routes = validate_routes(routes)
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Cuckoo timeout must be a positive finite number")
        self.timeout = timeout

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Inspect, select one destination, and preserve the ExecuteResponse."""
        request = Request(environ, populate_request=False)
        operation, identifier, inputs, body = inspect_request(request)
        self.logger.info("WPS request method=%s request=%r identifier=%r", request.method, operation, identifier)
        datasets = extract_datasets(identifier, inputs) if operation and operation.lower() == "execute" else set()
        destinations = {self.routes.get(dataset) for dataset in datasets}
        destinations = {None if endpoint and endpoint.rstrip("/") == request.base_url.rstrip("/") else endpoint for endpoint in destinations}
        if not destinations:
            return self.app(environ, start_response)
        if len(destinations) != 1:
            response = Response("Cuckoo: datasets must resolve to a single WPS endpoint.\n", status=400, mimetype="text/plain")
        else:
            endpoint = destinations.pop()
            if endpoint is None:
                return self.app(environ, start_response)
            if request.headers.get(FORWARDED_HEADER) is not None:
                response = Response("Cuckoo: forwarding loop detected.\n", status=508, mimetype="text/plain")
            else:
                self.logger.info("Cuckoo forwarding datasets=%r endpoint=%r", sorted(datasets), endpoint)
                response = forward_request(request, endpoint, body, timeout=self.timeout, logger=self.logger)
        return response(environ, start_response)
