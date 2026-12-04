"""Shared synthetic results for the Rook-compatible process interfaces."""

import base64
import json
from pathlib import Path

from pywps import FORMATS, ComplexOutput, Format, LiteralInput, Process
from pywps.app.exceptions import ProcessError
from pywps.exceptions import InvalidParameterValue
from pywps.inout.outputs import MetaFile, MetaLink4  # codespell:ignore inout

from .synthetic import average, orchestrate, subset, temperature_dataset


def collection_input():
    """Return a required collection identifier, accepted without resolving it.

    Returns
    -------
    pywps.LiteralInput
        Required collection input for the dummy process.
    """
    return LiteralInput("collection", "Collection", data_type="string", abstract="Any dataset identifier; uses generated synthetic temperature data.")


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
    """Write the generated temperature dataset marked as synthetic.

    Parameters
    ----------
    path : str or pathlib.Path
        Destination for the generated NetCDF file.
    process : str
        Process identifier recorded in the dataset metadata.
    """
    dataset = temperature_dataset()
    dataset.attrs["rookish_process"] = process
    dataset.to_netcdf(path, engine="netcdf4")


class DummyProcess(Process):
    """Expose Rook-style outputs for operations on generated synthetic data.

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
            abstract=(
                "Synthetic climate data for testing; subset and average use xarray. "
                "Collection IDs are not resolved; orchestrate runs a fixed subset and average pipeline."
            ),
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

    def _handler(self, request, response):
        workdir = Path(self.workdir)
        result = workdir / f"{self.identifier}-dummy.nc"
        dataset = temperature_dataset()
        parameters = {name: [item.data for item in values] for name, values in request.inputs.items() if values}
        try:
            if self.identifier == "subset":
                dataset = subset(dataset, {name: values[0] for name, values in parameters.items()})
            elif self.identifier == "average":
                dataset = average(dataset, parameters["dims"])
            elif self.identifier == "orchestrate":
                dataset = orchestrate(dataset, parameters["workflow"][0])
        except InvalidParameterValue as error:
            # PyWPS preserves ProcessError messages in failed Execute responses.
            raise ProcessError(f"{error.locator}: {error.description}") from error
        dataset.attrs["rookish_process"] = self.identifier
        dataset.attrs["history"] = f"Rookish {self.identifier} on generated synthetic temperature"
        dataset.to_netcdf(result, engine="netcdf4")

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
                    "activity": {
                        "rookish:dummy": {
                            "prov:label": f"Synthetic {self.identifier}",
                            "rookish:parameters": parameters,
                            "rookish:workflow_executed": self.identifier == "orchestrate",
                            "rookish:dataset_id": dataset.attrs.get("rookish_dataset_id"),
                            "rookish:executed_steps": json.loads(dataset.attrs.get("rookish_pipeline", "[]")),
                        }
                    },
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
