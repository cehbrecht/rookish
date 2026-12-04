"""Xarray subset and average operators used by the WPS processes."""

from math import isfinite
from time import sleep


class OperatorError(ValueError):
    """Invalid operator input, independent of the WPS interface.

    Parameters
    ----------
    message : str
        Explanation of the invalid input.
    parameter : str
        Name of the input responsible for the error.
    """

    def __init__(self, message, parameter):
        super().__init__(message)
        self.parameter = parameter


def _coordinate_extent(coordinate):
    if not coordinate.size:
        return "empty"
    return f"{coordinate.min().values} to {coordinate.max().values}"


def _pause(delay):
    if not isfinite(delay) or delay < 0:
        raise OperatorError("Processing delay must be a finite, nonnegative number of seconds.", "delay")
    if delay:
        sleep(delay)


def subset(dataset, parameters, *, delay=0):
    """Apply inclusive time and bounding-box selections to a dataset.

    Parameters
    ----------
    dataset : xarray.Dataset
        Source data with time, lat and lon coordinates.
    parameters : dict
        Optional time and west,south,east,north area selections.
    delay : float, optional
        Simulated processing time in seconds; defaults to zero.

    Returns
    -------
    xarray.Dataset
        Selected grid cells.
    """
    for name in ("level", "time_components"):
        if parameters.get(name):
            raise OperatorError(f"Subset does not support {name}.", name)
    if parameters.get("time"):
        time_extent = _coordinate_extent(dataset.time)
        try:
            start, end = parameters["time"].split("/")
            if not start or not end:
                raise ValueError("Both time bounds are required")
            dataset = dataset.sel(time=slice(start, end))
        except (ValueError, KeyError, TypeError) as error:
            raise OperatorError("Expected time=start/end with valid date bounds.", "time") from error
        if not dataset.sizes["time"]:
            raise OperatorError(f"Time selection contains no data (available range: {time_extent}).", "time")
    if parameters.get("area"):
        try:
            west, south, east, north = map(float, parameters["area"].split(","))
            if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= north <= 90):
                raise ValueError("Invalid bounds")
        except (ValueError, TypeError) as error:
            raise OperatorError("Expected area=west,south,east,north in -180..180 and -90..90.", "area") from error
        lat_extent = _coordinate_extent(dataset.lat)
        lon_extent = _coordinate_extent(dataset.lon)
        longitude = (dataset.lon >= west) & (dataset.lon <= east)
        if west > east:
            longitude = (dataset.lon >= west) | (dataset.lon <= east)
        dataset = dataset.sel(lat=slice(south, north)).isel(lon=longitude)
        if not dataset.sizes["lat"] or not dataset.sizes["lon"]:
            raise OperatorError(f"Area selection contains no grid cells (latitude range: {lat_extent}; longitude range: {lon_extent}).", "area")
    _pause(delay)
    return dataset


def average(dataset, dimensions, *, delay=0):
    """Compute an unweighted arithmetic mean over requested Rook dimensions.

    Parameters
    ----------
    dataset : xarray.Dataset
        Source temperature data.
    dimensions : list of str
        Rook dimension names; latitude and longitude map to lat and lon.
    delay : float, optional
        Simulated processing time in seconds; defaults to zero.

    Returns
    -------
    xarray.Dataset
        Mean temperature with reduced dimensions removed and metadata retained.
    """
    names = list(dict.fromkeys({"latitude": "lat", "longitude": "lon"}.get(name, name) for name in dimensions))
    missing = [name for name in names if name not in dataset.dims]
    if missing:
        raise OperatorError(f"Dimensions absent from dataset: {', '.join(missing)}.", "dims")
    result = dataset.mean(dim=names, keep_attrs=True)
    result.tas.attrs["cell_methods"] = " ".join(f"{name}: mean" for name in names)
    _pause(delay)
    return result
