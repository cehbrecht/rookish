"""Catalog query contract and a local JSON implementation."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Protocol

from .exceptions import CatalogError as CatalogError
from .exceptions import ConfigurationError
from .routing import validate_routes


@dataclass(frozen=True)
class Node:
    """Processing node identified by a stable ID and an absolute WPS endpoint."""

    id: str
    endpoint: str


class Catalog(Protocol):
    """Dataset discovery interface, independent of the catalog's storage."""

    def find_nodes(self, dataset_id: str) -> frozenset[Node]:
        """Return all nodes holding this exact ID; empty means not found.

        Implementations raise CatalogError when discovery is unavailable.
        Node IDs and endpoints must be stable across queries, with validated
        absolute HTTP(S) endpoints. Results describe availability, not health.

        Parameters
        ----------
        dataset_id : str
            Exact, case-sensitive dataset identifier to look up.

        Returns
        -------
        frozenset of Node
            All nodes holding the dataset, or an empty set if none advertise it.

        Raises
        ------
        CatalogError
            If the catalog query cannot be completed.
        """
        ...


class LocalCatalog:
    """Query an inventory loaded from a local JSON snapshot.

    Parameters
    ----------
    path : str or pathlib.Path
        JSON file containing ``nodes`` and ``datasets`` entries. Repeated
        dataset IDs on different nodes represent replicas.

    Raises
    ------
    ConfigurationError
        If the file cannot be read or its inventory is invalid.
    """

    def __init__(self, path: str | Path) -> None:
        try:
            with Path(path).open(encoding="utf-8") as stream:
                catalog = json.load(stream)
        except (OSError, ValueError) as error:
            raise ConfigurationError(f"Cannot load Cuckoo catalog: {path}") from error
        if not isinstance(catalog, dict) or not isinstance(catalog.get("nodes"), dict) or not isinstance(catalog.get("datasets"), list):
            raise ConfigurationError("Cuckoo catalog requires nodes and datasets")
        endpoints = validate_routes(catalog["nodes"])
        if any(endpoint is None for endpoint in endpoints.values()):
            raise ConfigurationError("Cuckoo catalog requires node endpoints")
        self.nodes = {name: Node(name, endpoint) for name, endpoint in endpoints.items() if endpoint is not None}
        self._datasets: dict[str, set[Node]] = {}
        for row in catalog["datasets"]:
            if not isinstance(row, dict) or not isinstance(row.get("ds_id"), str) or not row["ds_id"]:
                raise ConfigurationError("Cuckoo catalog datasets require nonempty ds_id strings")
            dataset, node_id = row["ds_id"], row.get("node")
            if not isinstance(node_id, str) or node_id not in self.nodes:
                raise ConfigurationError(f"Cuckoo catalog dataset {dataset!r} has an unknown node")
            owners = self._datasets.setdefault(dataset, set())
            node = self.nodes[node_id]
            if node in owners:
                raise ConfigurationError(f"Cuckoo catalog has duplicate dataset/node pair {dataset!r}, {node_id!r}")
            owners.add(node)

    def find_nodes(self, dataset_id: str) -> frozenset[Node]:
        """Return nodes advertising an exact, case-sensitive dataset ID.

        Parameters
        ----------
        dataset_id : str
            Exact, case-sensitive dataset identifier to look up.

        Returns
        -------
        frozenset of Node
            Nodes advertising the dataset in the snapshot, or an empty set
            if the identifier is absent.
        """
        return frozenset(self._datasets.get(dataset_id, ()))
