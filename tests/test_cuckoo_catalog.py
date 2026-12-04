import json
from pathlib import Path

import pytest
from werkzeug.test import Client

from cuckoo import Cuckoo
from cuckoo.catalog import CatalogError, LocalCatalog, Node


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

    owners = {}
    for row in catalog["datasets"]:
        owners.setdefault(row["ds_id"], set()).add(row["node"])
    for node in catalog["nodes"]:
        client = Client(Cuckoo(local, catalog=LocalCatalog(CATALOG), local_node=node))
        for dataset, nodes in owners.items():
            response = client.get("/wps", query_string={"request": "Execute", "identifier": "subset", "DataInputs": f"collection={dataset}"})
            assert response.status_code == 200
            if node in nodes:
                assert response.data == b"local"
            else:
                assert response.data == b"remote"
                assert forwarded[-1] == catalog["nodes"][min(nodes)]
        # A workflow cannot be forwarded as a unit when it spans institutes.
        workflow = {"inputs": {"tas": [row["ds_id"] for row in catalog["datasets"]]}}
        response = client.get(
            "/wps", query_string={"request": "Execute", "identifier": "orchestrate", "DataInputs": f"workflow={json.dumps(workflow)}"}
        )
        assert response.status_code == 400


@pytest.mark.parametrize("change", ["unknown-owner", "duplicate", "bad-endpoint", "missing-id", "bad-shape"])
def test_invalid_catalog(tmp_path, change):
    catalog = json.loads(CATALOG.read_text())
    if change == "unknown-owner":
        catalog["datasets"][0]["node"] = "missing"
    elif change == "duplicate":
        catalog["datasets"].append(catalog["datasets"][0])
    elif change == "bad-endpoint":
        catalog["nodes"]["ceda"] = "file:///tmp/wps"
    elif change == "missing-id":
        del catalog["datasets"][0]["ds_id"]
    else:
        catalog = []
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog))
    with pytest.raises(ValueError):
        LocalCatalog(path)


def test_catalog_factory(tmp_path, monkeypatch):
    from rookish.wsgi import create_app

    monkeypatch.delenv("PYWPS_CFG", raising=False)
    monkeypatch.setenv("ROOKISH_INSTANCE", "ceda")
    config = tmp_path / "cuckoo.cfg"
    config.write_text(f"[cuckoo]\nenabled = true\ncatalog = {CATALOG}\nnode = ${{ROOKISH_INSTANCE}}\nroutes = {{}}\n")
    app = create_app([str(config)])
    assert isinstance(app.catalog, LocalCatalog)
    assert app.local_node == "ceda"
    assert app.routes == {}


@pytest.mark.parametrize(
    "case, status, expected",
    [("replica", 200, b"local"), ("remote", 200, b"remote"), ("unknown", 400, None), ("failure", 503, None), ("split", 400, None)],
)
def test_catalog_is_queried_per_request(monkeypatch, case, status, expected):
    from werkzeug.wrappers import Response

    queries = []
    local_calls = []
    remote_calls = []
    ceda, dkrz, ipsl = Node("ceda", "http://ceda.test/wps"), Node("dkrz", "http://dkrz.test/wps"), Node("ipsl", "http://ipsl.test/wps")

    class QueryCatalog:
        def find_nodes(self, dataset_id):
            queries.append(dataset_id)
            if case == "failure":
                raise CatalogError("offline")
            if case == "unknown":
                return frozenset()
            if case == "split":
                return frozenset([dkrz if dataset_id == "tas" else ipsl])
            return frozenset([ceda, dkrz] if case == "replica" else [dkrz, ipsl])

    def local(environ, start):
        local_calls.append(True)
        return Response("local")(environ, start)

    def forward(request, endpoint, body, **kwargs):
        remote_calls.append(endpoint)
        return Response("remote")

    monkeypatch.setattr("cuckoo.middleware.forward_request", forward)
    client = Client(Cuckoo(local, catalog=QueryCatalog(), local_node="ceda"))
    workflow = json.dumps({"inputs": {"temperature": "tas", "precipitation": "pr"}})
    for _ in range(2):
        response = client.get("/wps", query_string={"request": "Execute", "identifier": "orchestrate", "DataInputs": f"workflow={workflow}"})
        assert response.status_code == status
        if expected is not None:
            assert response.data == expected
    assert queries == (["pr"] * 2 if case in ("failure", "unknown") else ["pr", "tas"] * 2)
    assert len(local_calls) == (2 if case == "replica" else 0)
    assert remote_calls == ([dkrz.endpoint] * 2 if case == "remote" else [])


def test_local_catalog_replicas(tmp_path):
    catalog = json.loads(CATALOG.read_text())
    row = catalog["datasets"][0]
    catalog["datasets"].append({**row, "node": "dkrz"})
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog))
    inventory = LocalCatalog(path)
    assert {node.id for node in inventory.find_nodes(row["ds_id"])} == {"ceda", "dkrz"}
    assert inventory.find_nodes("unknown") == frozenset()
    assert inventory.find_nodes(row["ds_id"].upper()) == frozenset()


def test_catalog_requires_identity_and_excludes_static_overrides():
    with pytest.raises(ValueError, match="local node ID"):
        Cuckoo(None, catalog=LocalCatalog(CATALOG))
    with pytest.raises(ValueError, match="not both"):
        Cuckoo(None, catalog=LocalCatalog(CATALOG), local_node="ceda", routes={"tas": None})
