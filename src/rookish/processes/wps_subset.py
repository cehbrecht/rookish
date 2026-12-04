"""Synthetic implementation of Rook's subset process."""

from pywps import LiteralInput, Process
from pywps.app.exceptions import ProcessError
from pywps.exceptions import InvalidParameterValue

from .common import collection_input, compatibility_inputs, process_outputs, write_outputs
from .synthetic import temperature_dataset


class Subset(Process):
    """Subset generated temperature data by time and area with xarray."""

    def __init__(self):
        inputs = [collection_input()]
        inputs.extend(
            LiteralInput(name, title, data_type="string", min_occurs=0)
            for name, title in [("time", "Time Period"), ("time_components", "Time Components"), ("area", "Area"), ("level", "Level")]
        )
        inputs.extend(compatibility_inputs())
        inputs.append(LiteralInput("original_files", "Original Files", data_type="boolean", default="0"))
        super().__init__(
            self._handler,
            identifier="subset",
            title="Subset (synthetic)",
            abstract="Subset generated temperature by time and area. Collection IDs use synthetic source data.",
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
            dataset = subset(dataset, {name: values[0] for name, values in parameters.items()})
        except InvalidParameterValue as error:
            raise ProcessError(f"{error.locator}: {error.description}") from error
        return write_outputs(dataset, response, workdir=self.workdir, identifier=self.identifier, parameters=parameters)


def subset(dataset, parameters):
    """Apply inclusive time and bounding-box selections to generated data.

    Parameters
    ----------
    dataset : xarray.Dataset
        Generated source data.
    parameters : dict
        WPS literal values, including optional time and west,south,east,north area.

    Returns
    -------
    xarray.Dataset
        Selected grid cells.
    """
    for name in ("level", "time_components"):
        if parameters.get(name):
            raise InvalidParameterValue(f"Synthetic subset does not support {name}.", name)
    if parameters.get("time"):
        try:
            start, end = parameters["time"].split("/")
            if not start or not end:
                raise ValueError("Both time bounds are required")
            dataset = dataset.sel(time=slice(start, end))
        except (ValueError, KeyError, TypeError) as error:
            raise InvalidParameterValue("Expected time=start/end with valid date bounds.", "time") from error
        if not dataset.sizes["time"]:
            raise InvalidParameterValue("Time selection contains no synthetic data (available year: 2000).", "time")
    if parameters.get("area"):
        try:
            west, south, east, north = map(float, parameters["area"].split(","))
            if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= north <= 90):
                raise ValueError("Invalid bounds")
        except (ValueError, TypeError) as error:
            raise InvalidParameterValue("Expected area=west,south,east,north in -180..180 and -90..90.", "area") from error
        longitude = (dataset.lon >= west) & (dataset.lon <= east)
        if west > east:
            longitude = (dataset.lon >= west) | (dataset.lon <= east)
        dataset = dataset.sel(lat=slice(south, north)).isel(lon=longitude)
        if not dataset.sizes["lat"] or not dataset.sizes["lon"]:
            raise InvalidParameterValue("Area selection contains no synthetic grid cells (5-degree spacing).", "area")
    return dataset
