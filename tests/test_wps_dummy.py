import json
import time
from urllib.parse import urlparse
from xml.etree import ElementTree  # noqa: S405 - parses only locally generated test outputs

import numpy as np
import pytest
from lxml import etree
from netCDF4 import Dataset
from pywps import configuration
from pywps.tests import WpsClient, WpsTestResponse, assert_response_success
from werkzeug.middleware.shared_data import SharedDataMiddleware

from rookish.wsgi import create_app
from rookish.synthetic import temperature_dataset

from .common import get_output


@pytest.fixture(params=[False, True], ids=["direct", "cuckoo"])
def dummy_client(tmp_path, request):
    outputpath = tmp_path / "outputs"
    outputpath.mkdir()
    config = tmp_path / "pywps.cfg"
    config.write_text(
        f"[server]\noutputpath = {outputpath}\noutputurl = http://localhost/outputs\n"
        f"workdir = {tmp_path}\n[logging]\ndatabase = sqlite:///{tmp_path / 'logs.sqlite'}\n"
        f"[cuckoo]\nenabled = {request.param}\n[rookish]\noperation_delay = 0\n",
        encoding="utf-8",
    )
    service = create_app([str(config)])
    return WpsClient(SharedDataMiddleware(service, {"/outputs": str(outputpath)}), WpsTestResponse)


def _assert_execute_and_download(dummy_client, identifier, inputs, asynchronous=False, shape=(366, 37, 72)):
    query = {"service": "WPS", "version": "1.0.0", "request": "Execute", "identifier": identifier, "DataInputs": inputs}
    if asynchronous:
        query.update(storeExecuteResponse="true", status="true")
    response = dummy_client.get(
        "/wps",
        query_string=query,
    )
    if asynchronous:
        assert response.status_code == 200
        status_url = response.xml.attrib["statusLocation"]
        assert status_url
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            response = dummy_client.get(urlparse(status_url).path)
            if response.status_code == 200 and (b"ProcessSucceeded" in response.data or b"ProcessFailed" in response.data):
                break
            time.sleep(0.05)
        assert response.status_code == 200
        document = etree.fromstring(response.data)  # noqa: S320 - locally generated status document
        assert document.find("{http://www.opengis.net/wps/1.0.0}Status/{http://www.opengis.net/wps/1.0.0}ProcessSucceeded") is not None
    else:
        assert_response_success(response)
        document = response.xml
    outputs = get_output(document)
    assert set(outputs) == {"output", "prov", "prov_plot"}

    metalink_response = dummy_client.get(urlparse(outputs["output"]).path)
    assert metalink_response.status_code == 200
    metalink = ElementTree.fromstring(metalink_response.data)  # noqa: S314 - locally generated test output
    urls = metalink.findall(".//{urn:ietf:params:xml:ns:metalink}metaurl")
    assert len(urls) == 1
    netcdf_response = dummy_client.get(urlparse(urls[0].text).path)
    assert netcdf_response.status_code == 200
    with Dataset("dummy.nc", memory=netcdf_response.data) as dataset:
        assert dataset.rookish_process == identifier
        assert "Synthetic" in dataset.source
        assert dataset.variables["tas"].shape == shape
        values = dataset.variables["tas"][:]
        assert np.isfinite(values).all()
        assert values.max() > values.min()
        assert 240 < values.min() < values.max() < 310
        assert dataset.variables["tas"].units == "K"
        if identifier == "orchestrate":
            assert dataset.rookish_dataset_id
            assert [step["operator"] for step in json.loads(dataset.rookish_pipeline)] == ["subset", "average"]

    provenance = dummy_client.get(urlparse(outputs["prov"]).path)
    assert provenance.status_code == 200
    activity = json.loads(provenance.data)["activity"]["rookish:dummy"]
    assert activity["prov:label"] == f"Synthetic {identifier}"
    assert "rookish:parameters" in activity
    if identifier == "orchestrate":
        assert activity["rookish:workflow_executed"] is True
        assert activity["rookish:dataset_id"]
        assert activity["rookish:executed_steps"][1]["dims"] == ["latitude", "longitude"]
    plot = dummy_client.get(urlparse(outputs["prov_plot"]).path)
    assert plot.status_code == 200
    assert plot.data.startswith(b"\x89PNG\r\n\x1a\n")
    return values


def test_wps_subset(dummy_client):
    _assert_execute_and_download(
        dummy_client,
        "subset",
        "collection=does.not.exist;time=2000-01-01/2000-01-02;area=0,50,10,55;original_files=true;pre_checked=true;apply_fixes=false",
        shape=(2, 2, 3),
    )


@pytest.mark.parametrize(
    ("identifier", "inputs"),
    [
        ("subset", "collection=dummy;time=2000-01-01/2000-01-02"),
        ("average", "collection=dummy;dims=time"),
        ("orchestrate", 'workflow={"inputs": {"tas": ["dummy.tas"]}, "steps": []}@mimeType=application/json'),
    ],
)
def test_async_execute_and_download(dummy_client, identifier, inputs):
    _assert_execute_and_download(
        dummy_client,
        identifier,
        inputs,
        asynchronous=True,
        shape={"subset": (2, 37, 72), "average": (37, 72), "orchestrate": (2,)}[identifier],
    )


def test_wps_subset_collection_only(dummy_client):
    _assert_execute_and_download(dummy_client, "subset", "collection=does.not.exist")


def test_wps_average(dummy_client):
    result = _assert_execute_and_download(
        dummy_client, "average", "collection=does.not.exist;dims=time;dims=latitude;pre_checked=true;apply_fixes=false", shape=(72,)
    )
    np.testing.assert_allclose(result, temperature_dataset().tas.values.mean(axis=(0, 1)), rtol=1e-6)


@pytest.mark.parametrize("delay", [0, 0.25, 1])
@pytest.mark.parametrize(
    ("identifier", "inputs", "shape", "operations"),
    [
        ("subset", "collection=dummy", (366, 37, 72), 1),
        ("average", "collection=dummy;dims=time", (37, 72), 1),
        ("orchestrate", 'workflow={"inputs":{"tas":["dummy"]}}@mimeType=application/json', (2,), 2),
    ],
)
def test_configured_operation_delay(dummy_client, monkeypatch, delay, identifier, inputs, shape, operations):
    pauses = []
    monkeypatch.setattr("rookish.operators.sleep", pauses.append)
    monkeypatch.setitem(configuration.CONFIG["rookish"], "operation_delay", str(delay))
    _assert_execute_and_download(dummy_client, identifier, inputs, shape=shape)
    assert pauses == ([delay] * operations if delay else [])


@pytest.mark.parametrize("delay", ["-1", "nan", "inf", "invalid"])
def test_invalid_operation_delay(dummy_client, monkeypatch, delay):
    monkeypatch.setitem(configuration.CONFIG["rookish"], "operation_delay", delay)
    response = dummy_client.get(
        "/wps",
        query_string={
            "service": "WPS",
            "version": "1.0.0",
            "request": "Execute",
            "identifier": "subset",
            "DataInputs": "collection=dummy",
        },
    )
    assert b"ProcessFailed" in response.data
    assert b"delay" in response.data


@pytest.mark.parametrize(
    ("identifier", "inputs", "locator"),
    [
        ("subset", "collection=dummy;time=1900/1901", "time"),
        ("subset", "collection=dummy;area=bad", "area"),
        ("subset", "collection=dummy;level=1000", "level"),
        ("average", "collection=dummy;dims=level", "dims"),
        ("orchestrate", "workflow={}@mimeType=application/json", "workflow"),
    ],
)
def test_unsupported_or_empty_selection(dummy_client, identifier, inputs, locator):
    response = dummy_client.get(
        "/wps",
        query_string={
            "service": "WPS",
            "version": "1.0.0",
            "request": "Execute",
            "identifier": identifier,
            "DataInputs": inputs,
        },
    )
    assert b"ProcessFailed" in response.data
    assert f"{locator}: ".encode() in response.data


def test_wps_average_invalid_dimension(dummy_client):
    response = dummy_client.get(
        "/wps",
        query_string={
            "service": "WPS",
            "version": "1.0.0",
            "request": "Execute",
            "identifier": "average",
            "DataInputs": "collection=dummy;dims=invalid_dimension",
        },
    )
    assert response.status_code == 400
    assert b"InvalidParameterValue" in response.data


@pytest.mark.parametrize("dataset_id", ["missing.collection", "another.collection"])
def test_wps_orchestrate(dummy_client, dataset_id):
    workflow = json.dumps({"inputs": {"tas": [dataset_id]}, "steps": [{"operator": "unsupported", "dims": ["level"]}]})
    result = _assert_execute_and_download(dummy_client, "orchestrate", f"workflow={workflow}@mimeType=application/json", shape=(2,))
    expected = temperature_dataset().tas.values[:2, 28:30, 36:39].mean(axis=(1, 2))
    np.testing.assert_allclose(result, expected, rtol=1e-6)


def test_orchestrate_post(dummy_client):
    response = dummy_client.post(
        "/wps",
        content_type="text/xml",
        data="""<wps:Execute service="WPS" version="1.0.0"
          xmlns:wps="http://www.opengis.net/wps/1.0.0" xmlns:ows="http://www.opengis.net/ows/1.1">
          <ows:Identifier>orchestrate</ows:Identifier>
          <wps:DataInputs><wps:Input><ows:Identifier>workflow</ows:Identifier>
          <wps:Data><wps:ComplexData mimeType="application/json"><![CDATA[
          {"inputs": {"tas": ["missing.collection"]}, "steps": []}
          ]]></wps:ComplexData></wps:Data></wps:Input></wps:DataInputs>
        </wps:Execute>""",
    )
    assert_response_success(response)


@pytest.mark.parametrize(("identifier", "inputs"), [("subset", ""), ("average", "collection=dummy"), ("orchestrate", "")])
def test_required_inputs(dummy_client, identifier, inputs):
    response = dummy_client.get(
        "/wps",
        query_string={"service": "WPS", "version": "1.0.0", "request": "Execute", "identifier": identifier, "DataInputs": inputs},
    )
    assert response.status_code == 400
    assert b"MissingParameterValue" in response.data
