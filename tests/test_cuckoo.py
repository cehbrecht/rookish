from io import BytesIO
import logging

import pytest
from werkzeug.test import EnvironBuilder

from cuckoo import Cuckoo


@pytest.mark.parametrize(
    ("method", "query", "body", "operation", "identifier"),
    [
        ("GET", "SERVICE=WPS&ReQuEsT=Execute&IDENTIFIER=subset", b"", "Execute", "subset"),
        ("GET", "request=GetCapabilities", b"", "GetCapabilities", None),
        ("GET", "request=DescribeProcess&identifier=subset%2Caverage", b"", "DescribeProcess", "subset,average"),
        (
            "POST",
            "",
            b'<wps:Execute xmlns:wps="http://www.opengis.net/wps/1.0.0" xmlns:o="http://www.opengis.net/ows/1.1">'
            b"<o:Identifier>orchestrate</o:Identifier><wps:DataInputs><o:Identifier>workflow</o:Identifier>"
            b"</wps:DataInputs></wps:Execute>",
            "Execute",
            "orchestrate",
        ),
        ("POST", "", b'<GetCapabilities xmlns="http://www.opengis.net/wps/1.0.0"/>', "GetCapabilities", None),
        (
            "POST",
            "",
            b'<DescribeProcess xmlns="http://www.opengis.net/wps/1.0.0" xmlns:o="http://www.opengis.net/ows/1.1">'
            b"<o:Identifier>subset</o:Identifier><o:Identifier>average</o:Identifier></DescribeProcess>",
            "DescribeProcess",
            "subset,average",
        ),
        ("POST", "", b"<broken", None, None),
        ("POST", "", b'<!DOCTYPE Execute [<!ENTITY x SYSTEM "file:///etc/passwd">]><Execute>&x;</Execute>', None, None),
        ("POST", "", b"not XML\x00\xff", None, None),
        ("POST", "", b"", None, None),
        ("PUT", "", b"untouched", None, None),
    ],
)
def test_inspection_is_transparent(caplog, method, query, body, operation, identifier):
    environ = EnvironBuilder(method=method, query_string=query, data=body, content_type="text/xml").get_environ()
    original = environ.copy()
    headers = [("Content-Type", "application/octet-stream"), ("X-Test", "one"), ("X-Test", "two")]
    response = BytesIO(b"streamed response")
    calls = []

    def start_response(status, response_headers, exc_info=None):
        calls.append((status, response_headers, exc_info))

    def app(received, start):
        assert received is environ
        assert {k: v for k, v in received.items() if k != "wsgi.input"} == {k: v for k, v in original.items() if k != "wsgi.input"}
        assert received["wsgi.input"].read() == body
        assert start is start_response
        start("207 Multi-Status", headers)
        return response

    with caplog.at_level(logging.INFO, logger="cuckoo"):
        result = Cuckoo(app)(environ, start_response)

    assert result is response
    assert calls == [("207 Multi-Status", headers, None)]
    assert caplog.records[-1].args == (method, operation, identifier)
    assert result.read() == b"streamed response"
    result.close()
    assert response.closed


@pytest.mark.parametrize("terminated", [False, True])
def test_post_without_content_length(caplog, terminated):
    body = b"<Execute><Identifier>subset</Identifier></Execute>"
    environ = EnvironBuilder(method="POST").get_environ()
    environ.pop("CONTENT_LENGTH", None)
    environ["wsgi.input"] = BytesIO(body)
    if terminated:
        environ["wsgi.input_terminated"] = True

    def app(received, start):
        assert received["wsgi.input"].read() == body
        return []

    with caplog.at_level(logging.INFO, logger="cuckoo"):
        Cuckoo(app)(environ, lambda *args: None)
    assert caplog.records[-1].args == ("POST", "Execute" if terminated else None, "subset" if terminated else None)


def test_short_post_body_is_replayed():
    body = b"<broken"
    environ = EnvironBuilder(method="POST", data=body).get_environ()
    environ["CONTENT_LENGTH"] = "100"

    def app(received, start):
        assert received["CONTENT_LENGTH"] == "100"
        assert received["wsgi.input"].read() == body
        return []

    Cuckoo(app)(environ, lambda *args: None)


def test_factory_configuration(tmp_path, monkeypatch):
    from pywps import Service
    from rookish.wsgi import create_app

    monkeypatch.delenv("PYWPS_CFG", raising=False)
    config = tmp_path / "cuckoo.cfg"
    config.write_text('[cuckoo]\nenabled = true\nroutes = {"Remote.Dataset": "http://remote.test/wps"}\ntimeout = 2.5\n')
    assert isinstance(create_app(), Cuckoo)
    app = create_app([str(config)])
    assert isinstance(app, Cuckoo)
    assert isinstance(app.app, Service)
    assert app.logger.name == "PYWPS.cuckoo"
    assert app.routes == {"Remote.Dataset": "http://remote.test/wps"}
    assert app.timeout == 2.5
    override = tmp_path / "override.cfg"
    override.write_text("[cuckoo]\nenabled = false\n")
    assert isinstance(create_app([str(config), str(override)]), Service)
    monkeypatch.setenv("PYWPS_CFG", str(override))
    assert isinstance(create_app([str(config)]), Service)
    monkeypatch.setenv("PYWPS_CFG", str(config))
    assert isinstance(create_app(), Cuckoo)
