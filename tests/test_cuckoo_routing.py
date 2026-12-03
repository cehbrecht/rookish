import json
from io import BytesIO
from unittest.mock import Mock

import pytest
import requests
from urllib3.exceptions import ReadTimeoutError
from werkzeug.test import Client, EnvironBuilder
from werkzeug.wrappers import Request, Response

from cuckoo import Cuckoo
from cuckoo.forwarding import FORWARDED_HEADER
from cuckoo.inspection import inspect_request
from cuckoo.routing import extract_datasets


REMOTE = "http://remote.test/wps"
EXECUTE_RESPONSE = (
    b'<wps:ExecuteResponse xmlns:wps="http://www.opengis.net/wps/1.0.0" '
    b'statusLocation="http://remote.test/outputs/job.xml"><wps:Status>'
    b"<wps:ProcessAccepted>accepted</wps:ProcessAccepted></wps:Status></wps:ExecuteResponse>"
)
WORKFLOW = {
    "doc": "workflow",
    "inputs": {"tas": ["remote.tas"], "pr": "remote.pr"},
    "steps": {"subset_tas_1": {"run": "subset", "in": {"collection": "inputs/tas"}}},
    "outputs": {"output": "subset_tas_1/output"},
}


def xml_execute(identifier, inputs):
    values = "".join(
        f"<wps:Input><ows:Identifier>{name}</ows:Identifier><wps:Data><wps:{kind}><![CDATA[{value}]]></wps:{kind}></wps:Data></wps:Input>"
        for name, kind, value in inputs
    )
    return (
        '<wps:Execute service="WPS" version="1.0.0" '
        'xmlns:wps="http://www.opengis.net/wps/1.0.0" xmlns:ows="http://www.opengis.net/ows/1.1">'
        f"<ows:Identifier>{identifier}</ows:Identifier><wps:DataInputs>{values}</wps:DataInputs>"
        '<wps:ResponseForm><wps:ResponseDocument storeExecuteResponse="true" status="true">'
        '<wps:Output asReference="true"><ows:Identifier>output</ows:Identifier></wps:Output>'
        "</wps:ResponseDocument></wps:ResponseForm></wps:Execute>"
    ).encode()


def local_app(environ, start_response):
    return Response(b"local response", headers={"X-Local": "yes"})(environ, start_response)


def remote_response(body=EXECUTE_RESPONSE, status=200, headers=None):
    response = requests.Response()
    response.status_code = status
    response._content = body
    response._content_consumed = True
    response.headers.update(headers or {"Content-Type": "text/xml", "X-Remote": "yes"})
    return response


@pytest.fixture
def forwarding(monkeypatch):
    calls = []

    def send(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return remote_response()

    monkeypatch.setattr("cuckoo.forwarding.requests.request", send)
    return calls


@pytest.mark.parametrize("identifier", ["subset", "average", "orchestrate"])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_forward_execute(forwarding, identifier, method):
    value = json.dumps(WORKFLOW) if identifier == "orchestrate" else "remote.tas"
    name = "workflow" if identifier == "orchestrate" else "collection"
    client = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE, "remote.pr": REMOTE}, timeout=7))
    query = {"service": "WPS", "request": "Execute", "version": "1.0.0", "identifier": identifier, "storeExecuteResponse": "true", "status": "true"}
    body = None
    if method == "GET":
        query["DataInputs"] = f"{name}={value}" + ("@mimeType=application/json" if name == "workflow" else ";dims=time")
        environ = EnvironBuilder(method=method, path="/wps", query_string=query).get_environ()
    else:
        body = xml_execute(identifier, [(name, "ComplexData" if name == "workflow" else "LiteralData", value)])
        environ = EnvironBuilder(method=method, path="/wps", data=body, content_type="text/xml", query_string="keep=unchanged").get_environ()
    environ["HTTP_X_TEST"] = "preserved"
    environ["HTTP_CONNECTION"] = "keep-alive, X-Remove"
    environ["HTTP_X_REMOVE"] = "hop only"
    raw_query = environ["QUERY_STRING"]
    response = client.open(environ)
    assert response.status_code == 200
    assert response.data == EXECUTE_RESPONSE
    assert b'statusLocation="http://remote.test/outputs/job.xml"' in response.data
    assert response.headers["X-Remote"] == "yes"
    assert response.headers["Content-Type"] == "text/xml"
    assert len(forwarding) == 1
    sent_method, url, kwargs = forwarding[0]
    assert sent_method == method
    assert url == f"{REMOTE}?{raw_query}"
    assert kwargs["data"] == body
    assert kwargs["timeout"] == 7
    assert kwargs["allow_redirects"] is False
    assert kwargs["headers"][FORWARDED_HEADER] == "1"
    assert kwargs["headers"]["X-Test"] == "preserved"
    assert not {key.lower() for key in kwargs["headers"]} & {"host", "connection", "content-length", "x-remove"}


@pytest.mark.parametrize("identifier", ["subset", "average"])
def test_collection_extraction(identifier):
    assert extract_datasets(identifier, {"collection": ["dataset.one"], "dims": ["time"], "dataset": ["ignored"]}) == {"dataset.one"}


def test_workflow_uses_inputs_not_step_references():
    assert extract_datasets("orchestrate", {"workflow": [json.dumps(WORKFLOW)]}) == {"remote.tas", "remote.pr"}


@pytest.mark.parametrize("workflow", ["{broken", "[]", '{"steps": []}', '{"inputs": {"tas": {"unknown": "remote.tas"}}}'])
def test_unreadable_workflows_stay_local(workflow, forwarding):
    client = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE}))
    response = client.post("/wps", data=xml_execute("orchestrate", [("workflow", "ComplexData", workflow)]))
    assert response.data == b"local response"
    assert forwarding == []


@pytest.mark.parametrize("operation", ["GetCapabilities", "DescribeProcess"])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_service_metadata_stays_local(forwarding, operation, method):
    client = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE}))
    if method == "GET":
        response = client.get("/wps", query_string={"request": operation, "identifier": "subset", "DataInputs": "collection=remote.tas"})
    else:
        body = xml_execute("subset", [("collection", "LiteralData", "remote.tas")]).replace(b"Execute", operation.encode())
        response = client.post("/wps", data=body)
    assert response.headers["X-Local"] == "yes"
    assert forwarding == []


@pytest.mark.parametrize("destination", [None, "http://localhost/wps"])
def test_local_routes_preserve_request(forwarding, destination):
    body = xml_execute("subset", [("collection", "LiteralData", "local.tas")])
    environ = EnvironBuilder(method="POST", path="/wps", data=body).get_environ()
    original = environ.copy()
    result = BytesIO(b"original response")

    def app(received, start_response):
        assert received is environ
        assert received["wsgi.input"].read() == body
        assert {k: v for k, v in received.items() if k != "wsgi.input"} == {k: v for k, v in original.items() if k != "wsgi.input"}
        return result

    assert Cuckoo(app, routes={"local.tas": destination})(environ, lambda *args: None) is result
    assert forwarding == []


@pytest.mark.parametrize("route", [{}, {"unrelated.tas": REMOTE}])
def test_unmapped_datasets_stay_local(forwarding, route):
    response = Client(Cuckoo(local_app, routes=route)).get("/wps?request=Execute&identifier=subset&DataInputs=collection=local.tas")
    assert response.data == b"local response"
    assert forwarding == []


@pytest.mark.parametrize("second_destination", [None, "http://other.test/wps"])
def test_conflicting_workflow_routes_are_rejected(forwarding, second_destination):
    client = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE, "remote.pr": second_destination}))
    response = client.post("/wps", data=xml_execute("orchestrate", [("workflow", "ComplexData", json.dumps(WORKFLOW))]))
    assert response.status_code == 400
    assert forwarding == []


@pytest.mark.parametrize("error", [requests.ConnectionError, requests.Timeout, requests.ReadTimeout])
def test_remote_failure_is_not_executed_locally(monkeypatch, error):
    def send(*args, **kwargs):
        raise error("remote failed")

    monkeypatch.setattr("cuckoo.forwarding.requests.request", send)
    client = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE}))
    response = client.get("/wps?request=Execute&identifier=subset&DataInputs=collection=remote.tas")
    assert response.status_code == (504 if issubclass(error, requests.Timeout) else 502)
    assert "X-Local" not in response.headers


def test_response_body_timeout_returns_gateway_timeout(monkeypatch):
    remote = requests.Response()
    remote.status_code = 200
    remote.raw = Mock()
    remote.raw.stream.side_effect = ReadTimeoutError(None, REMOTE, "response body timed out")
    monkeypatch.setattr("cuckoo.forwarding.requests.request", lambda *args, **kwargs: remote)

    response = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE})).get("/wps?request=Execute&identifier=subset&DataInputs=collection=remote.tas")

    assert response.status_code == 504
    assert response.data == b"Cuckoo: remote WPS timed out.\n"
    assert "X-Local" not in response.headers
    remote.raw.stream.assert_called_once()
    remote.raw.close.assert_called_once()


@pytest.mark.parametrize("status", [202, 302, 400, 500])
def test_remote_status_and_body_are_preserved(monkeypatch, status):
    def send(*args, **kwargs):
        return remote_response(
            b"original remote body",
            status,
            {
                "Location": "http://remote.test/redirect",
                "content-encoding": "gzip",
                "Content-Length": "999",
                "Connection": "X-Remove",
                "X-Remove": "hop",
            },
        )

    monkeypatch.setattr("cuckoo.forwarding.requests.request", send)
    response = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE})).get("/wps?request=Execute&identifier=subset&DataInputs=collection=remote.tas")
    assert response.status_code == status
    assert response.data == b"original remote body"
    assert response.headers["Location"] == "http://remote.test/redirect"
    assert int(response.headers["Content-Length"]) == len(response.data)
    assert "Content-Encoding" not in response.headers
    assert "X-Remove" not in response.headers


@pytest.mark.parametrize("remote_route", [None, "http://localhost/wps"])
def test_one_hop_and_loop_prevention(monkeypatch, remote_route):
    calls = []
    destination = Client(Cuckoo(local_app, routes={"remote.tas": remote_route}))

    def send(method, url, **kwargs):
        calls.append(url)
        response = destination.open(url, base_url="http://remote.test", method=method, headers=kwargs["headers"], data=kwargs["data"])
        return remote_response(response.data, response.status_code, dict(response.headers))

    monkeypatch.setattr("cuckoo.forwarding.requests.request", send)
    response = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE})).get("/wps?request=Execute&identifier=subset&DataInputs=collection=remote.tas")
    assert response.status_code == (200 if remote_route is None else 508)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "routes", [[], {"dataset": "file:///tmp/wps"}, {"dataset": "http://remote.test/wps?request=Execute"}, {"dataset": 1}, {"": REMOTE}]
)
def test_invalid_routes(routes):
    with pytest.raises(ValueError):
        Cuckoo(local_app, routes=routes)


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf")])
def test_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        Cuckoo(local_app, timeout=timeout)


def test_unknown_process_stays_local(forwarding):
    response = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE})).get(
        "/wps?request=Execute&identifier=unknown&DataInputs=collection=remote.tas"
    )
    assert response.data == b"local response"
    assert forwarding == []


def test_reference_workflow_is_not_fetched(forwarding):
    body = xml_execute("orchestrate", []).replace(
        b"</wps:DataInputs>",
        b'<wps:Input><ows:Identifier>workflow</ows:Identifier><wps:Reference xmlns:xlink="http://www.w3.org/1999/xlink" '
        b'xlink:href="http://elsewhere.test/workflow.json"/></wps:Input></wps:DataInputs>',
    )
    response = Client(Cuckoo(local_app, routes={"remote.tas": REMOTE})).post("/wps", data=body)
    assert response.data == b"local response"
    assert forwarding == []


def test_kvp_encoded_dataset():
    request = Request(EnvironBuilder(query_string="request=Execute&identifier=subset&DataInputs=collection%3Ddataset%252Fone").get_environ())
    _, identifier, inputs, _ = inspect_request(request)
    assert extract_datasets(identifier, inputs) == {"dataset/one"}
