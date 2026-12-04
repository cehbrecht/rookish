import logging

import pytest
import requests
from werkzeug.test import Client, EnvironBuilder
from werkzeug.wrappers import Request

from cuckoo import Cuckoo
from cuckoo.catalog import LocalCatalog
from cuckoo.exceptions import CatalogError, ConfigurationError, RemoteConnectionError, RemoteTimeoutError
from cuckoo.forwarding import forward_request


def test_catalog_load_error_preserves_cause(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{broken")
    with pytest.raises(ConfigurationError) as raised:
        LocalCatalog(path)
    assert isinstance(raised.value, ValueError)
    assert isinstance(raised.value.__cause__, ValueError)
    with pytest.raises(ConfigurationError) as missing:
        LocalCatalog(tmp_path / "missing.json")
    assert isinstance(missing.value.__cause__, OSError)


@pytest.mark.parametrize("transport, expected", [(requests.Timeout, RemoteTimeoutError), (requests.ConnectionError, RemoteConnectionError)])
def test_transport_raises_typed_error_with_cause(monkeypatch, transport, expected):
    cause = transport("internal connection details")

    def fail(*args, **kwargs):
        raise cause

    monkeypatch.setattr("cuckoo.forwarding.requests.request", fail)
    request = Request(EnvironBuilder().get_environ())
    with pytest.raises(expected) as raised:
        forward_request(request, "http://remote.test/wps", None, timeout=1, logger=logging.getLogger("test"))
    assert raised.value.__cause__ is cause


def test_catalog_error_subclass_has_safe_response():
    class BackendUnavailableError(CatalogError):
        pass

    class UnavailableCatalog:
        def find_nodes(self, dataset_id):
            raise BackendUnavailableError("database password=secret")

    client = Client(Cuckoo(None, catalog=UnavailableCatalog(), local_node="ceda"))
    response = client.get("/wps?request=Execute&identifier=subset&DataInputs=collection=tas")
    assert response.status_code == 503
    assert b"Cuckoo: catalog unavailable." in response.data
    assert b"secret" not in response.data


def test_unexpected_catalog_errors_propagate():
    class BrokenCatalog:
        def find_nodes(self, dataset_id):
            raise RuntimeError("programming error")

    client = Client(Cuckoo(None, catalog=BrokenCatalog(), local_node="ceda"))
    with pytest.raises(RuntimeError, match="programming error"):
        client.get("/wps?request=Execute&identifier=subset&DataInputs=collection=tas")


def test_local_application_errors_are_not_broker_errors():
    def app(environ, start):
        raise CatalogError("application failure")

    with pytest.raises(CatalogError, match="application failure"):
        Client(Cuckoo(app)).get("/wps?request=GetCapabilities")
