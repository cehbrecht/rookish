"""Small, reproducible climate fields for demos."""

import numpy as np
import xarray as xr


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
