import pytest
from defusedxml import ElementTree
from werkzeug.test import Client

from cuckoo import Cuckoo
from cuckoo.exceptions import (
    CatalogError,
    ConfigurationError,
    ConflictingRoutesError,
    DatasetNotFoundError,
    ForwardingLoopError,
    NoCommonNodeError,
    RemoteConnectionError,
    RemoteTimeoutError,
)
from cuckoo.responses import exception_response


OWS = "{http://www.opengis.net/ows/1.1}"


@pytest.mark.parametrize(
    "error, status, code",
    [
        (CatalogError("secret"), 503, "NoApplicableCode"),
        (DatasetNotFoundError('<tas>&"secret"'), 400, "InvalidParameterValue"),
        (NoCommonNodeError("secret"), 400, "NoApplicableCode"),
        (ConflictingRoutesError("secret"), 400, "NoApplicableCode"),
        (ForwardingLoopError("secret"), 508, "NoApplicableCode"),
        (RemoteConnectionError("secret"), 502, "NoApplicableCode"),
        (RemoteTimeoutError("secret"), 504, "NoApplicableCode"),
    ],
)
def test_ows_exception_report(error, status, code):
    response = exception_response(error, "subset")
    assert response.status_code == status
    assert response.mimetype == "text/xml"
    report = ElementTree.fromstring(response.data)
    assert report.tag == f"{OWS}ExceptionReport"
    assert report.attrib["version"] == "1.1.0"
    assert report.attrib["{http://www.w3.org/XML/1998/namespace}lang"] == "en"
    (exception,) = report
    assert exception.tag == f"{OWS}Exception"
    assert exception.attrib["exceptionCode"] == code
    assert exception.get("locator") == ("collection" if code == "InvalidParameterValue" else None)
    (text,) = exception
    assert text.tag == f"{OWS}ExceptionText"
    assert text.text.startswith("Cuckoo: ")
    assert b"secret" not in response.data


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("identifier, locator", [("subset", "collection"), ("average", "collection"), ("orchestrate", "workflow")])
def test_invalid_dataset_report_at_wsgi_boundary(method, identifier, locator):
    class EmptyCatalog:
        def find_nodes(self, dataset_id):
            return frozenset()

    client = Client(Cuckoo(None, catalog=EmptyCatalog(), local_node="ceda"))
    value = '{"inputs": {"tas": "unknown"}}' if identifier == "orchestrate" else "unknown"
    if method == "GET":
        response = client.get(
            "/wps", query_string={"request": "Execute", "identifier": identifier, "DataInputs": f"{locator}={value}", "status": "true"}
        )
    else:
        response = client.post(
            "/wps",
            data=f'<wps:Execute xmlns:wps="http://www.opengis.net/wps/1.0.0" '
            'xmlns:ows="http://www.opengis.net/ows/1.1" service="WPS" version="1.0.0">'
            f"<ows:Identifier>{identifier}</ows:Identifier><wps:DataInputs><wps:Input><ows:Identifier>{locator}</ows:Identifier>"
            f"<wps:Data><wps:LiteralData>{value}</wps:LiteralData></wps:Data></wps:Input></wps:DataInputs></wps:Execute>",
            content_type="text/xml",
        )
    assert response.status_code == 400
    exception = ElementTree.fromstring(response.data).find(f"{OWS}Exception")
    assert exception.attrib == {"exceptionCode": "InvalidParameterValue", "locator": locator}
    assert "statusLocation" not in response.data.decode()


def test_configuration_errors_are_not_serialized():
    error = ConfigurationError("invalid startup configuration")
    with pytest.raises(ConfigurationError) as raised:
        exception_response(error, "subset")
    assert raised.value is error
