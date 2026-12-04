"""Shared WPS input definitions and result serialization."""

import base64
import json
from pathlib import Path

from pywps import FORMATS, ComplexOutput, Format, LiteralInput, configuration
from pywps.app.exceptions import ProcessError
from pywps.inout.outputs import MetaFile, MetaLink4  # codespell:ignore inout


def operation_delay():
    """Read the simulated processing time per operator from service configuration.

    Returns
    -------
    float
        Delay in seconds, defaulting to one second per operation.
    """
    try:
        return configuration.CONFIG.getfloat("rookish", "operation_delay", fallback=1)
    except ValueError as error:
        raise ProcessError("rookish.operation_delay must be a number of seconds.") from error


def collection_input():
    """Return a required collection identifier, accepted without resolving it.

    Returns
    -------
    pywps.LiteralInput
        Required collection input for a synthetic process.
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


def process_outputs():
    """Return fresh Rook-style Metalink, provenance and plot output definitions.

    Returns
    -------
    list of pywps.ComplexOutput
        Output definitions for one process instance.
    """
    return [
        ComplexOutput("output", "METALINK v4 output", supported_formats=[FORMATS.META4], as_reference=True),
        ComplexOutput("prov", "Dummy provenance", supported_formats=[FORMATS.JSON], as_reference=True),
        ComplexOutput(
            "prov_plot",
            "Dummy provenance placeholder (1 pixel)",
            supported_formats=[Format("image/png", extension=".png", encoding="base64")],
            as_reference=True,
        ),
    ]


def write_outputs(dataset, response, *, workdir, identifier, parameters):
    """Write NetCDF and provenance artifacts and populate the WPS response.

    Parameters
    ----------
    dataset : xarray.Dataset
        Processed synthetic data.
    response : pywps.response.execute.ExecuteResponse
        Response whose output references will be populated.
    workdir : str or pathlib.Path
        Process working directory.
    identifier : str
        Process identifier for result metadata.
    parameters : dict
        Submitted WPS inputs recorded in provenance.

    Returns
    -------
    pywps.response.execute.ExecuteResponse
        Response containing Metalink, provenance and plot references.
    """
    workdir = Path(workdir)
    result = workdir / f"{identifier}-dummy.nc"
    dataset.attrs["rookish_process"] = identifier
    dataset.attrs["history"] = f"Rookish {identifier} on generated synthetic temperature"
    dataset.to_netcdf(result, engine="netcdf4")

    metalink = MetaLink4(f"{identifier}-result", "Synthetic NetCDF test data", workdir=str(workdir))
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
                        "prov:label": f"Synthetic {identifier}",
                        "rookish:parameters": parameters,
                        "rookish:workflow_executed": identifier == "orchestrate",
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
