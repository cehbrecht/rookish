"""Small WSGI broker with request inspection and static dataset routing."""

from collections.abc import Iterable, Mapping
from io import BytesIO
import json
import logging
import math
from urllib.parse import unquote, urlsplit
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring
import requests
from urllib3.exceptions import ReadTimeoutError
from werkzeug.datastructures import Headers
from werkzeug.http import remove_hop_by_hop_headers
from werkzeug.wrappers import Request, Response


FORWARDED_HEADER = "X-Cuckoo-Forwarded"
WPS_NAMESPACES = ("", "{http://www.opengis.net/wps/1.0.0", "{http://www.opengis.net/wps/2.0")
IDENTIFIER_TAGS = ("Identifier", "{http://www.opengis.net/ows/1.1}Identifier", "{http://www.opengis.net/ows/2.0}Identifier")


def _inspect(request: Request) -> tuple[str | None, str | None, dict[str, list[str]], bytes | None]:
    """Return WPS metadata, inline inputs and a replayable POST body."""
    operation = identifier = None
    inputs: dict[str, list[str]] = {}
    body = None
    if request.method == "GET":
        params = {key.lower(): value for key, value in request.args.items()}
        operation = params.get("request")
        identifier = params.get("identifier")
        for item in params.get("datainputs", "").split(";"):
            name, separator, value = item.partition("=")
            if separator:
                inputs.setdefault(name, []).append(unquote(value.split("@", 1)[0]))
    elif request.method == "POST" and (request.content_length or request.environ.get("wsgi.input_terminated")):
        # Only read to EOF when the server explicitly marks the input as
        # terminated; otherwise respect CONTENT_LENGTH to avoid blocking.
        length = request.content_length
        body = request.environ["wsgi.input"].read(length) if length else request.environ["wsgi.input"].read()
        request.environ["wsgi.input"] = BytesIO(body)
        try:
            root = fromstring(body, forbid_dtd=True)
        except (ParseError, DefusedXmlException, ValueError, LookupError):
            return operation, identifier, inputs, body
        namespace, _, name = root.tag.rpartition("}")
        if namespace in WPS_NAMESPACES:
            operation = name
            identifiers = [child.text.strip() for child in root if child.tag in IDENTIFIER_TAGS and child.text]
            identifier = ",".join(identifiers) or None
            prefix = f"{namespace}}}" if namespace else ""
            for item in root.findall(f"{prefix}DataInputs/{prefix}Input"):
                names = [child.text for child in item if child.tag in IDENTIFIER_TAGS and child.text]
                for kind in ("LiteralData", "ComplexData"):
                    value = item.find(f"{prefix}Data/{prefix}{kind}")
                    if names and value is not None and value.text:
                        inputs.setdefault(names[0], []).append(value.text)
    return operation, identifier, inputs, body


def _datasets(identifier: str | None, inputs: dict[str, list[str]]) -> set[str]:
    """Extract exact collection IDs or Rooki workflow input dataset IDs."""
    if identifier in ("subset", "average"):
        return set(inputs.get("collection", []))
    if identifier != "orchestrate" or len(inputs.get("workflow", [])) != 1:
        return set()
    try:
        workflow = json.loads(inputs["workflow"][0])
    except (ValueError, RecursionError):
        return set()
    if not isinstance(workflow, dict) or not isinstance(workflow.get("inputs"), dict):
        return set()
    datasets = set()
    for value in workflow["inputs"].values():
        values = value if isinstance(value, list) else [value]
        if not all(isinstance(dataset, str) for dataset in values):
            return set()
        datasets.update(values)
    return datasets


def _forward_headers(headers: Headers | Mapping[str, str]) -> dict[str, str]:
    """Remove hop-by-hop and transport-specific headers before forwarding."""
    connection = headers.get("Connection", "")
    excluded = {name.strip().lower() for name in connection.split(",")} | {"host", "content-length"}
    result = [(key, value) for key, value in headers.items() if key.lower() not in excluded]
    remove_hop_by_hop_headers(result)
    return dict(result)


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
        if routes is not None and not isinstance(routes, Mapping):
            raise ValueError("Cuckoo routes must be a dataset-to-endpoint mapping")
        self.routes = dict(routes or {})
        for dataset, endpoint in self.routes.items():
            if not isinstance(dataset, str) or not dataset:
                raise ValueError("Cuckoo dataset IDs must be nonempty strings")
            if endpoint is not None:
                if not isinstance(endpoint, str):
                    raise ValueError("Cuckoo endpoints must be HTTP(S) URLs or null")
                url = urlsplit(endpoint)
                if url.scheme not in ("http", "https") or not url.hostname or url.query or url.fragment or url.username or url.password:
                    raise ValueError("Cuckoo endpoints must be absolute HTTP(S) URLs without query, fragment or credentials")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Cuckoo timeout must be a positive finite number")
        self.timeout = timeout

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Inspect, select one destination, and preserve the ExecuteResponse."""
        request = Request(environ, populate_request=False)
        operation, identifier, inputs, body = _inspect(request)
        self.logger.info("WPS request method=%s request=%r identifier=%r", request.method, operation, identifier)
        datasets = _datasets(identifier, inputs) if operation and operation.lower() == "execute" else set()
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
                response = self._forward(request, endpoint, body)
        return response(environ, start_response)

    def _forward(self, request: Request, endpoint: str, body: bytes | None) -> Response:
        headers = _forward_headers(request.headers)
        headers[FORWARDED_HEADER] = "1"
        query = request.environ.get("QUERY_STRING", "")
        url = f"{endpoint}?{query}" if query else endpoint
        try:
            with requests.request(request.method, url, data=body, headers=headers, timeout=self.timeout, allow_redirects=False) as remote:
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
                self.logger.warning("Cuckoo forwarding timed out endpoint=%r", endpoint)
                return Response("Cuckoo: remote WPS timed out.\n", status=504, mimetype="text/plain")
            self.logger.warning("Cuckoo forwarding failed endpoint=%r", endpoint)
            return Response("Cuckoo: remote WPS connection failed.\n", status=502, mimetype="text/plain")
