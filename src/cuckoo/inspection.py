"""Read WPS GET/XML metadata while preserving the request body."""

from io import BytesIO
from urllib.parse import unquote

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring
from werkzeug.wrappers import Request


WPS_NAMESPACES = ("", "{http://www.opengis.net/wps/1.0.0", "{http://www.opengis.net/wps/2.0")
IDENTIFIER_TAGS = ("Identifier", "{http://www.opengis.net/ows/1.1}Identifier", "{http://www.opengis.net/ows/2.0}Identifier")


def inspect_request(request: Request) -> tuple[str | None, str | None, dict[str, list[str]], bytes | None]:
    """Inspect WPS metadata and restore the body for the local application.

    Parameters
    ----------
    request : werkzeug.wrappers.Request
        Incoming request. Its WSGI input stream is replaced after reading.

    Returns
    -------
    tuple
        Operation, process identifier, inline inputs, and original POST bytes.
        Unavailable metadata and unread bodies are returned as None.
    """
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
