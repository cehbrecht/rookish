"""Small, reproducible climate fields and xarray operations for demos."""

import json

import numpy as np
import xarray as xr
from pywps.exceptions import InvalidParameterValue


def temperature_dataset():
    """Return daily synthetic air temperature for 2000 on a global 5-degree grid.

    Returns
    -------
    xarray.Dataset
        Temperature in kelvin with latitude, longitude and seasonal variation.
    """
    time = np.arange("2000-01-01", "2001-01-01", dtype="datetime64[D]").astype("datetime64[ns]")
    lat = np.arange(-90.0, 91.0, 5.0)
    lon = np.arange(-180.0, 180.0, 5.0)
    latitude = np.deg2rad(lat)[None, :, None]
    longitude = np.deg2rad(lon)[None, None, :]
    season = np.cos(2 * np.pi * (np.arange(len(time)) - 200) / len(time))[:, None, None]
    values = (
        300 - 45 * np.sin(latitude) ** 2 + (12 * np.sin(latitude) + 2 * np.cos(latitude) ** 2) * season + 3 * np.cos(latitude) * np.cos(longitude)
    )
    dataset = xr.Dataset(
        {
            "tas": (
                ("time", "lat", "lon"),
                values.astype("float32"),
                {"units": "K", "standard_name": "air_temperature", "long_name": "Synthetic near-surface air temperature"},
            )
        },
        coords={"time": time, "lat": lat, "lon": lon},
        attrs={
            "Conventions": "CF-1.8",
            "title": "Rookish synthetic temperature",
            "source": "Synthetic test data; no external climate data was read.",
        },
    )
    for name, standard_name, axis in [("time", "time", "T"), ("lat", "latitude", "Y"), ("lon", "longitude", "X")]:
        dataset[name].attrs.update(standard_name=standard_name, axis=axis)
    dataset.lat.attrs["units"] = "degrees_north"
    dataset.lon.attrs["units"] = "degrees_east"
    dataset.time.encoding.update(units="days since 2000-01-01 00:00:00", calendar="standard")
    return dataset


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


def orchestrate(dataset, workflow):
    """Run the fixed demo pipeline using the workflow's single input dataset ID.

    Parameters
    ----------
    dataset : xarray.Dataset
        Generated source data.
    workflow : str
        Rooki workflow JSON; only dataset IDs from inputs are used.

    Returns
    -------
    xarray.Dataset
        Two daily spatial means with the dataset ID and executed steps recorded.
    """
    try:
        document = json.loads(workflow)
    except (ValueError, TypeError, RecursionError) as error:
        raise InvalidParameterValue("Expected a JSON workflow object.", "workflow") from error
    inputs = document.get("inputs") if isinstance(document, dict) else None
    if not isinstance(inputs, dict) or not inputs:
        raise InvalidParameterValue("Provide one dataset ID in workflow.inputs, for example {'tas': ['dummy.tas']}.", "workflow")
    dataset_ids = []
    for value in inputs.values():
        values = value if isinstance(value, list) else [value]
        if not values or any(not isinstance(value, str) or not value.strip() for value in values):
            raise InvalidParameterValue("Workflow inputs must contain nonempty dataset ID strings.", "workflow")
        dataset_ids.extend(values)
    if len(set(dataset_ids)) != 1:
        raise InvalidParameterValue("The fixed demo pipeline requires exactly one input dataset ID.", "workflow")
    selection = {"time": "2000-01-01/2000-01-02", "area": "0,50,10,55"}
    dimensions = ["latitude", "longitude"]
    result = average(subset(dataset, selection), dimensions)
    result.attrs["rookish_dataset_id"] = dataset_ids[0]
    result.attrs["rookish_pipeline"] = json.dumps(
        [
            {"operator": "subset", **selection},
            {"operator": "average", "dims": dimensions},
        ]
    )
    return result
