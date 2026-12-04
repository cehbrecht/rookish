"""Independent WSGI broker for WPS inspection and catalog-based dataset routing."""

from .middleware import Cuckoo


__all__ = ["Cuckoo"]
