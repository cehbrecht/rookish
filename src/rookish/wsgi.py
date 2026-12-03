"""Web Service Gateway Interface for PyWPS processes."""

import os
import logging
import json
from pathlib import Path

from pywps.app.Service import Service
from pywps import configuration

from cuckoo import Cuckoo

from .processes import processes


def create_app(cfgfiles: list[str] | None = None) -> Service | Cuckoo:
    """
    Create PyWPS application.

    Parameters
    ----------
    cfgfiles : list of str, optional
        Configuration files to use.

    Returns
    -------
    pywps.app.Service.Service or cuckoo.Cuckoo
        PyWPS application, optionally wrapped with request inspection.
    """
    config_files = [Path(__file__).parent.joinpath("default.cfg")]
    if cfgfiles:
        config_files.extend(cfgfiles)
    if "PYWPS_CFG" in os.environ:
        config_files.append(os.environ["PYWPS_CFG"])
    service = Service(processes=processes, cfgfiles=config_files)
    if configuration.CONFIG.getboolean("cuckoo", "enabled", fallback=False):
        return Cuckoo(
            service,
            logger=logging.getLogger("PYWPS.cuckoo"),
            routes=json.loads(configuration.CONFIG.get("cuckoo", "routes", raw=True, fallback="{}")),
            timeout=configuration.CONFIG.getfloat("cuckoo", "timeout", fallback=30),
        )
    return service


application = create_app()
