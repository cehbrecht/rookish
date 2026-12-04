"""Extract dataset IDs and validate the static endpoint mapping."""

from collections.abc import Mapping
import json
from urllib.parse import urlsplit

from .exceptions import ConfigurationError


def extract_datasets(identifier: str | None, inputs: dict[str, list[str]]) -> set[str]:
    """Extract collection IDs or Rooki workflow input dataset IDs.

    Parameters
    ----------
    identifier : str or None
        WPS process identifier.
    inputs : dict of str to list of str
        Inline input values extracted from the WPS request.

    Returns
    -------
    set of str
        Exact dataset IDs, or an empty set when none can be extracted.
    """
    if identifier in ("subset", "average"):
        return set(inputs.get("collection", []))
    if identifier != "orchestrate" or len(inputs.get("workflow", [])) != 1:
        return set()
    try:
        workflow = json.loads(inputs["workflow"][0])
    except (ValueError, RecursionError):
        return set()
    if not isinstance(workflow, dict) or not isinstance(workflow.get("inputs"), dict):
        return set()
    datasets = set()
    for value in workflow["inputs"].values():
        values = value if isinstance(value, list) else [value]
        if not all(isinstance(dataset, str) for dataset in values):
            return set()
        datasets.update(values)
    return datasets


def validate_routes(routes: Mapping[str, str | None] | None) -> dict[str, str | None]:
    """Copy and validate exact dataset-to-endpoint routes.

    Parameters
    ----------
    routes : mapping or None
        Dataset IDs mapped to HTTP(S) endpoints, or None for local execution.

    Returns
    -------
    dict
        Validated mapping; an omitted mapping becomes an empty dictionary.

    Raises
    ------
    ConfigurationError
        If the mapping, dataset IDs, or endpoint URLs are invalid.
    """
    if routes is not None and not isinstance(routes, Mapping):
        raise ConfigurationError("Cuckoo routes must be a dataset-to-endpoint mapping")
    validated = dict(routes or {})
    for dataset, endpoint in validated.items():
        if not isinstance(dataset, str) or not dataset:
            raise ConfigurationError("Cuckoo dataset IDs must be nonempty strings")
        if endpoint is not None:
            if not isinstance(endpoint, str):
                raise ConfigurationError("Cuckoo endpoints must be HTTP(S) URLs or null")
            url = urlsplit(endpoint)
            if url.scheme not in ("http", "https") or not url.hostname or url.query or url.fragment or url.username or url.password:
                raise ConfigurationError("Cuckoo endpoints must be absolute HTTP(S) URLs without query, fragment or credentials")
    return validated
