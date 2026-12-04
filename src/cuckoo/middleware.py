"""Coordinate local WSGI execution and dataset discovery."""

from collections.abc import Iterable, Mapping
import logging
import math
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from werkzeug.wrappers import Request

from .catalog import Catalog
from .exceptions import (
    CatalogError,
    ConfigurationError,
    ConflictingRoutesError,
    CuckooError,
    DatasetNotFoundError,
    ForwardingLoopError,
    NoCommonNodeError,
)
from .forwarding import FORWARDED_HEADER, forward_request
from .inspection import inspect_request
from .routing import extract_datasets, validate_routes
from .responses import exception_response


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
    catalog : Catalog, optional
        Query provider returning the nodes holding an exact dataset ID.
    local_node : str, optional
        Stable ID of this node, required when using a catalog.
    """

    def __init__(
        self,
        app: WSGIApplication,
        logger: logging.Logger | None = None,
        routes: Mapping[str, str | None] | None = None,
        timeout: float = 30,
        catalog: Catalog | None = None,
        local_node: str | None = None,
    ) -> None:
        self.app = app
        self.logger = logger if logger is not None else logging.getLogger("cuckoo")
        self.routes = validate_routes(routes)
        if catalog is not None and not local_node:
            raise ConfigurationError("Cuckoo catalog queries require a local node ID")
        if catalog is not None and self.routes:
            raise ConfigurationError("Configure a catalog or static routes, not both")
        self.catalog = catalog
        self.local_node = local_node
        if not math.isfinite(timeout) or timeout <= 0:
            raise ConfigurationError("Cuckoo timeout must be a positive finite number")
        self.timeout = timeout

    def _select_endpoint(self, datasets: set[str], request_url: str) -> str | None:
        """Resolve datasets or raise a typed discovery or routing failure."""
        if self.catalog is not None and datasets:
            locations = []
            for dataset in sorted(datasets):
                nodes = self.catalog.find_nodes(dataset)
                if not nodes:
                    raise DatasetNotFoundError(dataset)
                locations.append(nodes)
            candidates = set.intersection(*(set(nodes) for nodes in locations))
            if not candidates:
                raise NoCommonNodeError("No node holds all requested datasets")
            node = min(candidates, key=lambda node: (node.id != self.local_node, node.id, node.endpoint))
            destinations = {None if node.id == self.local_node else node.endpoint}
        else:
            destinations = {self.routes.get(dataset) for dataset in datasets}
        destinations = {None if endpoint and endpoint.rstrip("/") == request_url.rstrip("/") else endpoint for endpoint in destinations}
        if not destinations:
            return None
        if len(destinations) != 1:
            raise ConflictingRoutesError("Datasets resolve to different WPS endpoints")
        return destinations.pop()

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Inspect, select one destination, and preserve the ExecuteResponse."""
        request = Request(environ, populate_request=False)
        operation, identifier, inputs, body = inspect_request(request)
        self.logger.info("WPS request method=%s request=%r identifier=%r", request.method, operation, identifier)
        datasets = extract_datasets(identifier, inputs) if operation and operation.lower() == "execute" else set()
        try:
            endpoint = self._select_endpoint(datasets, request.base_url)
            if endpoint is None:
                # Execute the application outside the broker error boundary.
                response = None
            else:
                if request.headers.get(FORWARDED_HEADER) is not None:
                    raise ForwardingLoopError("A second forwarding hop is required")
                self.logger.info("Cuckoo forwarding datasets=%r endpoint=%r", sorted(datasets), endpoint)
                response = forward_request(request, endpoint, body, timeout=self.timeout, logger=self.logger)
        except CuckooError as error:
            self.logger.warning("Cuckoo request failed error=%s", type(error).__name__, exc_info=isinstance(error, CatalogError))
            response = exception_response(error, identifier)
        if response is None:
            return self.app(environ, start_response)
        return response(environ, start_response)
