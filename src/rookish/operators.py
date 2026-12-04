"""Xarray subset and average operators used by the WPS processes."""

from pywps.exceptions import InvalidParameterValue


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
