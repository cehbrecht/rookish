"""Shared dummy results for the Rook-compatible process interfaces."""

import base64
import json
from pathlib import Path

from netCDF4 import Dataset
from pywps import FORMATS, ComplexOutput, Format, LiteralInput, Process
from pywps.inout.outputs import MetaFile, MetaLink4  # codespell:ignore inout


def collection_input():
    """Return a required collection identifier, accepted without resolving it.

    Returns
    -------
    pywps.LiteralInput
        Required collection input for the dummy process.
    """
    return LiteralInput("collection", "Collection", data_type="string", abstract="Any dataset identifier; ignored by this dummy service.")


def compatibility_inputs():
    """Return Rook's legacy flags, accepted without affecting results.

    Returns
    -------
    list of pywps.LiteralInput
        Compatibility flags for pre-checking and dataset fixes.
    """
    return [
        LiteralInput("pre_checked", "Pre-Checked", data_type="boolean", default="0"),
        LiteralInput("apply_fixes", "Apply Fixes", data_type="boolean", default="1"),
    ]


def write_dummy_netcdf(path, process):
    """Write a fixed 2 x 2 x 3 temperature dataset marked as synthetic.

    Parameters
    ----------
    path : str or pathlib.Path
        Destination for the generated NetCDF file.
    process : str
        Process identifier recorded in the dataset metadata.
    """
    with Dataset(str(path), "w", format="NETCDF4") as dataset:
        dataset.Conventions = "CF-1.8"
        dataset.title = "Rookish dummy data"
        dataset.source = "Synthetic test data; no input data was read or processed."
        dataset.rookish_process = process
        for name, values, units, standard_name in [
            ("time", [0, 1], "days since 2000-01-01 00:00:00", "time"),
            ("lat", [50, 51], "degrees_north", "latitude"),
            ("lon", [0, 1, 2], "degrees_east", "longitude"),
        ]:
            dataset.createDimension(name, len(values))
            coordinate = dataset.createVariable(name, "f8", (name,))
            coordinate.units = units
            coordinate.standard_name = standard_name
            coordinate[:] = values
        dataset.variables["time"].calendar = "standard"
        temperature = dataset.createVariable("tas", "f4", ("time", "lat", "lon"))
        temperature.units = "K"
        temperature.standard_name = "air_temperature"
        temperature.long_name = "Dummy near-surface air temperature"
        temperature[:] = 280.0


class DummyProcess(Process):
    """Expose Rook-style outputs while always generating the same dummy data.

    Parameters
    ----------
    identifier : str
        WPS process identifier.
    title : str
        Human-readable process title.
    inputs : list of pywps.LiteralInput or pywps.ComplexInput
        Input definitions accepted by the process.
    """

    def __init__(self, identifier, title, inputs):
        super().__init__(
            self._handler,
            identifier=identifier,
            title=title,
            abstract="Dummy process for testing. Inputs are accepted but no climate data or workflow is processed.",
            version="1.0",
            inputs=inputs,
            outputs=[
                ComplexOutput("output", "METALINK v4 output", supported_formats=[FORMATS.META4], as_reference=True),
                ComplexOutput("prov", "Dummy provenance", supported_formats=[FORMATS.JSON], as_reference=True),
                ComplexOutput(
                    "prov_plot",
                    "Dummy provenance placeholder (1 pixel)",
                    supported_formats=[Format("image/png", extension=".png", encoding="base64")],
                    as_reference=True,
                ),
            ],
            store_supported=True,
            status_supported=True,
        )

    def _handler(self, _request, response):
        workdir = Path(self.workdir)
        result = workdir / f"{self.identifier}-dummy.nc"
        write_dummy_netcdf(result, self.identifier)

        metalink = MetaLink4(f"{self.identifier}-result", "Synthetic NetCDF test data", workdir=self.workdir)
        metafile = MetaFile("Dummy NetCDF file", "Synthetic test data", fmt=FORMATS.NETCDF)
        metafile.file = str(result)
        metalink.append(metafile)
        response.outputs["output"].data = metalink.xml

        provenance = workdir / "provenance.json"
        provenance.write_text(
            json.dumps(
                {
                    "prefix": {"rookish": "https://rookish.readthedocs.io/"},
                    "activity": {"rookish:dummy": {"prov:label": f"Dummy {self.identifier}; inputs ignored"}},
                    "entity": {"rookish:result": {"prov:label": result.name}},
                    "wasGeneratedBy": {"_:generation": {"prov:entity": "rookish:result", "prov:activity": "rookish:dummy"}},
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        response.outputs["prov"].file = str(provenance)

        # A fixed PNG is enough for clients expecting this output.
        plot = workdir / "provenance.png"
        plot.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="))
        response.outputs["prov_plot"].file = str(plot)
        return response
