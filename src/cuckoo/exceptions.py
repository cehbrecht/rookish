"""Domain exceptions raised by Cuckoo discovery, routing and transport."""


class CuckooError(Exception):
    """Base class for expected Cuckoo failures."""


class ConfigurationError(CuckooError, ValueError):
    """The broker configuration or catalog inventory is invalid."""


class CatalogError(CuckooError):
    """A catalog query could not be completed."""


class DatasetNotFoundError(CuckooError):
    """An exact dataset ID is absent from the catalog.

    Parameters
    ----------
    dataset_id : str
        Dataset identifier that could not be located.
    """

    def __init__(self, dataset_id: str) -> None:
        self.dataset_id = dataset_id
        super().__init__(f"Dataset not found in catalog: {dataset_id}")


class NoCommonNodeError(CuckooError):
    """No single node holds every dataset requested by a workflow."""


class ConflictingRoutesError(CuckooError):
    """Static dataset routes resolve to different WPS endpoints."""


class ForwardingLoopError(CuckooError):
    """A forwarded request would require another forwarding hop."""


class RemoteConnectionError(CuckooError):
    """The remote WPS request failed during transport."""


class RemoteTimeoutError(RemoteConnectionError):
    """The remote WPS request exceeded its connection or read timeout."""
