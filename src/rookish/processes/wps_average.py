"""Synthetic implementation of Rook's average process."""

from pywps import LiteralInput, Process
from pywps.app.exceptions import ProcessError
from pywps.exceptions import InvalidParameterValue

from .common import collection_input, compatibility_inputs, process_outputs, write_outputs
from .synthetic import temperature_dataset


class Average(Process):
    """Average generated temperature data over requested dimensions with xarray."""

    def __init__(self):
        inputs = [
            collection_input(),
            LiteralInput(
                "dims",
                "Dimensions",
                data_type="string",
                allowed_values=["time", "level", "latitude", "longitude", "realization"],
                min_occurs=1,
                max_occurs=4,
            ),
            *compatibility_inputs(),
        ]
        super().__init__(
            self._handler,
            identifier="average",
            title="Average by Dimensions (synthetic)",
            abstract="Compute unweighted means of generated temperature over requested dimensions.",
            version="1.0",
            inputs=inputs,
            outputs=process_outputs(),
            store_supported=True,
            status_supported=True,
        )

    def _handler(self, request, response):
        parameters = {name: [item.data for item in values] for name, values in request.inputs.items() if values}
        dataset = temperature_dataset()
        try:
            dataset = average(dataset, parameters["dims"])
        except InvalidParameterValue as error:
            raise ProcessError(f"{error.locator}: {error.description}") from error
        return write_outputs(dataset, response, workdir=self.workdir, identifier=self.identifier, parameters=parameters)


def average(dataset, dimensions):
    """Compute an unweighted arithmetic mean over requested Rook dimensions.

    Parameters
    ----------
    dataset : xarray.Dataset
        Generated source data.
    dimensions : list of str
        Rook dimension names; latitude and longitude map to lat and lon.

    Returns
    -------
    xarray.Dataset
        Mean temperature with reduced dimensions removed and metadata retained.
    """
    names = list(dict.fromkeys({"latitude": "lat", "longitude": "lon"}.get(name, name) for name in dimensions))
    missing = [name for name in names if name not in dataset.dims]
    if missing:
        raise InvalidParameterValue(f"Dimensions absent from synthetic data: {', '.join(missing)}.", "dims")
    result = dataset.mean(dim=names, keep_attrs=True)
    result.tas.attrs["cell_methods"] = " ".join(f"{name}: mean" for name in names)
    return result
