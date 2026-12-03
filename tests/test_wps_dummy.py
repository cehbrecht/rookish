import json
from pathlib import Path
import time
from urllib.parse import urlparse
from xml.etree import ElementTree  # noqa: S405 - parses only locally generated test outputs

import pytest
from lxml import etree
from netCDF4 import Dataset
from pywps import Service
from pywps.tests import WpsClient, WpsTestResponse, assert_response_success
from werkzeug.middleware.shared_data import SharedDataMiddleware

import rookish
from rookish.processes.wps_average import Average
from rookish.processes.wps_orchestrate import Orchestrate
from rookish.processes.wps_subset import Subset

from .common import get_output


@pytest.fixture
def dummy_client(tmp_path):
    outputpath = tmp_path / "outputs"
    outputpath.mkdir()
    config = tmp_path / "pywps.cfg"
    config.write_text(
        f"[server]\noutputpath = {outputpath}\noutputurl = http://localhost/outputs\n"
        f"workdir = {tmp_path}\n[logging]\ndatabase = sqlite:///{tmp_path / 'logs.sqlite'}\n",
        encoding="utf-8",
    )
    default_config = Path(rookish.__file__).with_name("default.cfg")
    service = Service(processes=[Subset(), Average(), Orchestrate()], cfgfiles=[str(default_config), str(config)])
    return WpsClient(SharedDataMiddleware(service, {"/outputs": str(outputpath)}), WpsTestResponse)


def _assert_execute_and_download(dummy_client, identifier, inputs, asynchronous=False):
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
        assert dataset.variables["tas"].shape == (2, 2, 3)
        assert (dataset.variables["tas"][:] == 280.0).all()
        assert dataset.variables["tas"].units == "K"

    provenance = dummy_client.get(urlparse(outputs["prov"]).path)
    assert provenance.status_code == 200
    assert "ignored" in json.loads(provenance.data)["activity"]["rookish:dummy"]["prov:label"]
    plot = dummy_client.get(urlparse(outputs["prov_plot"]).path)
    assert plot.status_code == 200
    assert plot.data.startswith(b"\x89PNG\r\n\x1a\n")


def test_wps_subset(dummy_client):
    _assert_execute_and_download(
        dummy_client,
        "subset",
        "collection=does.not.exist;time=1900/2100;time_components=month:01,02;area=0,0,1,1;level=1000;"
        "original_files=true;pre_checked=true;apply_fixes=false",
    )


@pytest.mark.parametrize(
    ("identifier", "inputs"),
    [
        ("subset", "collection=dummy;time=2000-01-01/2000-01-02"),
        ("average", "collection=dummy;dims=time"),
        ("orchestrate", 'workflow={"steps": []}@mimeType=application/json'),
    ],
)
def test_async_execute_and_download(dummy_client, identifier, inputs):
    _assert_execute_and_download(dummy_client, identifier, inputs, asynchronous=True)


def test_wps_subset_collection_only(dummy_client):
    _assert_execute_and_download(dummy_client, "subset", "collection=does.not.exist")


def test_wps_average(dummy_client):
    _assert_execute_and_download(
        dummy_client, "average", "collection=does.not.exist;dims=time;dims=latitude;pre_checked=true;apply_fixes=false"
    )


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


def test_wps_orchestrate(dummy_client):
    workflow = json.dumps({"steps": [{"operator": "subset", "collection": "missing.collection"}, {"operator": "average", "dims": ["time"]}]})
    _assert_execute_and_download(dummy_client, "orchestrate", f"workflow={workflow}@mimeType=application/json")


def test_orchestrate_post(dummy_client):
    response = dummy_client.post(
        "/wps",
        content_type="text/xml",
        data='''<wps:Execute service="WPS" version="1.0.0"
          xmlns:wps="http://www.opengis.net/wps/1.0.0" xmlns:ows="http://www.opengis.net/ows/1.1">
          <ows:Identifier>orchestrate</ows:Identifier>
          <wps:DataInputs><wps:Input><ows:Identifier>workflow</ows:Identifier>
          <wps:Data><wps:ComplexData mimeType="application/json"><![CDATA[
          {"steps": [{"operator": "subset", "collection": "missing.collection"}]}
          ]]></wps:ComplexData></wps:Data></wps:Input></wps:DataInputs>
        </wps:Execute>''',
    )
    assert_response_success(response)


@pytest.mark.parametrize(("identifier", "inputs"), [("subset", ""), ("average", "collection=dummy"), ("orchestrate", "")])
def test_required_inputs(dummy_client, identifier, inputs):
    response = dummy_client.get(
        "/wps",
        query_string={"service": "WPS", "version": "1.0.0", "request": "Execute", "identifier": identifier, "DataInputs": inputs},
    )
    assert response.status_code == 400
    assert b'MissingParameterValue' in response.data
