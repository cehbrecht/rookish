"""Load a local dataset inventory and resolve its owning WPS nodes."""

import json
from pathlib import Path

from .routing import validate_routes


def load_catalog(path: str | Path, local_node: str) -> dict[str, str | None]:
    """Read exact dataset routes from a JSON catalog at application startup.

    Parameters
    ----------
    path : str or pathlib.Path
        Local JSON file with ``nodes`` and ``datasets`` entries.
    local_node : str
        Node whose datasets should execute in the wrapped application.

    Returns
    -------
    dict
        Dataset IDs mapped to remote endpoints or None for local ownership.

    Raises
    ------
    ValueError
        If nodes, dataset IDs, endpoints or ownership are invalid.
    """
    with Path(path).open(encoding="utf-8") as stream:
        catalog = json.load(stream)
    if not isinstance(catalog, dict) or not isinstance(catalog.get("nodes"), dict) or not isinstance(catalog.get("datasets"), list):
        raise ValueError("Cuckoo catalog requires nodes and datasets")
    nodes = validate_routes(catalog["nodes"])
    if any(endpoint is None for endpoint in nodes.values()) or local_node not in nodes:
        raise ValueError("Cuckoo catalog requires node endpoints and a known local node")
    routes = {}
    for row in catalog["datasets"]:
        if not isinstance(row, dict) or not isinstance(row.get("ds_id"), str) or not row["ds_id"]:
            raise ValueError("Cuckoo catalog datasets require nonempty ds_id strings")
        dataset, node = row["ds_id"], row.get("node")
        if not isinstance(node, str) or node not in nodes:
            raise ValueError(f"Cuckoo catalog dataset {dataset!r} has an unknown node")
        if dataset in routes:
            raise ValueError(f"Cuckoo catalog has duplicate dataset {dataset!r}")
        routes[dataset] = None if node == local_node else nodes[node]
    return routes
