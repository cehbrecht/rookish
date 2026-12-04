"""Serialize broker failures as WPS 1.0 OWS exception reports."""

from xml.etree.ElementTree import Element, SubElement, tostring  # noqa: S405 - serialization only; no XML parsing

from werkzeug.wrappers import Response

from .exceptions import (
    CatalogError,
    ConflictingRoutesError,
    CuckooError,
    DatasetNotFoundError,
    ForwardingLoopError,
    NoCommonNodeError,
    RemoteConnectionError,
    RemoteTimeoutError,
)


OWS_NAMESPACE = "http://www.opengis.net/ows/1.1"
OWS_SCHEMA = "http://schemas.opengis.net/ows/1.1.0/owsExceptionReport.xsd"


def exception_response(error: CuckooError, identifier: str | None) -> Response:
    """Translate an expected broker failure into an OWS 1.1 exception report.

    Parameters
    ----------
    error : CuckooError
        Expected discovery, routing or transport failure. Internal exception
        messages and causes are excluded from the report.
    identifier : str or None
        WPS process identifier, used to locate invalid dataset inputs.

    Returns
    -------
    werkzeug.wrappers.Response
        XML exception report with a client or server error HTTP status.

    Raises
    ------
    CuckooError
        If the exception has no defined protocol mapping.
    """
    responses = {
        CatalogError: (503, "catalog unavailable"),
        DatasetNotFoundError: (400, "dataset not found in catalog"),
        NoCommonNodeError: (400, "no node holds all requested datasets"),
        ConflictingRoutesError: (400, "datasets must resolve to a single WPS endpoint"),
        ForwardingLoopError: (508, "forwarding loop detected"),
        RemoteTimeoutError: (504, "remote WPS timed out"),
        RemoteConnectionError: (502, "remote WPS connection failed"),
    }
    for kind in type(error).__mro__:
        if kind in responses:
            status, message = responses[kind]
            break
    else:
        raise error
    report = Element(
        "ows:ExceptionReport",
        {
            "xmlns:ows": OWS_NAMESPACE,
            "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
            "xsi:schemaLocation": f"{OWS_NAMESPACE} {OWS_SCHEMA}",
            "version": "1.1.0",
            "xml:lang": "en",
        },
    )
    attributes = {"exceptionCode": "NoApplicableCode"}
    if isinstance(error, DatasetNotFoundError):
        attributes["exceptionCode"] = "InvalidParameterValue"
        attributes["locator"] = "workflow" if identifier == "orchestrate" else "collection"
    exception = SubElement(report, "ows:Exception", attributes)
    SubElement(exception, "ows:ExceptionText").text = f"Cuckoo: {message}."
    return Response(tostring(report, encoding="utf-8", xml_declaration=True), status=status, mimetype="text/xml")
