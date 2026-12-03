"""Transparent WSGI middleware for inspecting WPS request metadata."""

from collections.abc import Iterable
from io import BytesIO
import logging
from urllib.parse import parse_qsl
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring
from werkzeug.wrappers import Request


class Cuckoo:
    """Inspect WPS requests and delegate unchanged to a WSGI application.

    Parameters
    ----------
    app : callable
        Wrapped WSGI application.
    logger : logging.Logger, optional
        Metadata logger; defaults to ``cuckoo``.
    """

    def __init__(self, app: WSGIApplication, logger: logging.Logger | None = None):
        self.app = app
        self.logger = logger if logger is not None else logging.getLogger("cuckoo")

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Log request metadata and return the original response iterable."""
        request = Request(environ, populate_request=False)
        operation = identifier = None
        if request.method == "GET":
            params = {key.lower(): value for key, value in parse_qsl(environ.get("QUERY_STRING", ""))}
            operation = params.get("request")
            identifier = params.get("identifier")
        elif request.method == "POST" and (request.content_length or environ.get("wsgi.input_terminated")):
            # Only read to EOF when the server explicitly marks the input as
            # terminated; otherwise respect CONTENT_LENGTH to avoid blocking.
            length = request.content_length
            body = environ["wsgi.input"].read(length) if length else environ["wsgi.input"].read()
            environ["wsgi.input"] = BytesIO(body)
            try:
                root = fromstring(body, forbid_dtd=True)
            except (ParseError, DefusedXmlException, ValueError, LookupError):
                # Inspection must not replace the application's error response.
                self.logger.debug("WPS XML inspection skipped: malformed or unsafe XML")
            else:
                namespace, _, name = root.tag.rpartition("}")
                if namespace in ("", "{http://www.opengis.net/wps/1.0.0", "{http://www.opengis.net/wps/2.0"):
                    operation = name
                    # Only direct children identify processes. Nested Identifier
                    # elements name inputs and must not be mistaken for processes.
                    identifiers = [
                        child.text.strip()
                        for child in root
                        if child.tag in ("Identifier", "{http://www.opengis.net/ows/1.1}Identifier", "{http://www.opengis.net/ows/2.0}Identifier")
                        and child.text
                    ]
                    identifier = ",".join(identifiers) or None
        self.logger.info("WPS request method=%s request=%r identifier=%r", request.method, operation, identifier)
        return self.app(environ, start_response)
