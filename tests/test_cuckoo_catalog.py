import json
from pathlib import Path

import pytest
from werkzeug.test import Client

from cuckoo import Cuckoo
from cuckoo.catalog import load_catalog


CATALOG = Path(__file__).resolve().parents[1] / "etc/compose/catalog.json"


def test_catalog_routes_all_institutes(monkeypatch):
    catalog = json.loads(CATALOG.read_text())
    forwarded = []

    def forward(request, endpoint, body, **kwargs):
        from werkzeug.wrappers import Response

        forwarded.append(endpoint)
        return Response("remote")

    monkeypatch.setattr("cuckoo.middleware.forward_request", forward)

    def local(environ, start):
        start("200 OK", [])
        return [b"local"]

    for node in catalog["nodes"]:
        routes = load_catalog(CATALOG, node)
        client = Client(Cuckoo(local, routes=routes))
        for row in catalog["datasets"]:
            response = client.get("/wps", query_string={"request": "Execute", "identifier": "subset", "DataInputs": f"collection={row['ds_id']}"})
            assert response.status_code == 200
            if row["node"] == node:
                assert response.data == b"local"
            else:
                assert response.data == b"remote"
                assert forwarded[-1] == catalog["nodes"][row["node"]]
        # A workflow cannot be forwarded as a unit when it spans institutes.
        workflow = {"inputs": {"tas": [row["ds_id"] for row in catalog["datasets"]]}}
        response = client.get(
            "/wps", query_string={"request": "Execute", "identifier": "orchestrate", "DataInputs": f"workflow={json.dumps(workflow)}"}
        )
        assert response.status_code == 400


@pytest.mark.parametrize("change", ["unknown-local", "unknown-owner", "duplicate", "bad-endpoint", "missing-id", "bad-shape"])
def test_invalid_catalog(tmp_path, change):
    catalog = json.loads(CATALOG.read_text())
    node = "a"
    if change == "unknown-local":
        node = "missing"
    elif change == "unknown-owner":
        catalog["datasets"][0]["node"] = "missing"
    elif change == "duplicate":
        catalog["datasets"].append(catalog["datasets"][0])
    elif change == "bad-endpoint":
        catalog["nodes"]["a"] = "file:///tmp/wps"
    elif change == "missing-id":
        del catalog["datasets"][0]["ds_id"]
    else:
        catalog = []
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog))
    with pytest.raises(ValueError):
        load_catalog(path, node)


def test_catalog_factory(tmp_path, monkeypatch):
    from rookish.wsgi import create_app

    monkeypatch.delenv("PYWPS_CFG", raising=False)
    monkeypatch.setenv("ROOKISH_INSTANCE", "a")
    config = tmp_path / "cuckoo.cfg"
    config.write_text(f'[cuckoo]\nenabled = true\ncatalog = {CATALOG}\nnode = ${{ROOKISH_INSTANCE}}\nroutes = {{"override": null}}\n')
    app = create_app([str(config)])
    assert app.routes == {**load_catalog(CATALOG, "a"), "override": None}
