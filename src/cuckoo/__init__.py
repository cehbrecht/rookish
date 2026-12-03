"""Independent WSGI broker for WPS inspection and static dataset routing."""

from .middleware import Cuckoo


__all__ = ["Cuckoo"]
