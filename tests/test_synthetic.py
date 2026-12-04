import json

import numpy as np
import pytest
import xarray as xr

from rookish.operators import OperatorError, average, subset
from rookish.synthetic import temperature_dataset
from rookish.processes.wps_orchestrate import orchestrate


def test_generated_temperature():
    dataset = temperature_dataset()
    xr.testing.assert_identical(dataset, temperature_dataset())
    assert dict(dataset.sizes) == {"time": 366, "lat": 37, "lon": 72}
    assert str(dataset.time.values[-1])[:10] == "2000-12-31"
    assert dataset.tas.attrs["units"] == "K"
    # Equatorial temperatures are warm, and hemispheres have opposite seasons.
    assert dataset.tas.sel(time="2000-07-19", lat=0, lon=0).item() == 305
    assert dataset.tas.sel(time="2000-07-19", lat=90, lon=0).item() == 267
    assert dataset.tas.sel(time="2000-07-19", lat=-90, lon=0).item() == 243
    assert dataset.tas.sel(lat=45).std("time").min().item() > 5
    assert dataset.tas.sel(lat=0).std("lon").min().item() > 2
    assert dataset.tas.mean(("lat", "lon")).std().item() > 0.5


def test_subset_coordinates_and_values():
    source = temperature_dataset()
    result = subset(source, {"time": "2000-02-28/2000-03-01", "area": "0,50,10,55"})
    assert result.tas.shape == (3, 2, 3)
    np.testing.assert_array_equal(result.lat, [50, 55])
    np.testing.assert_array_equal(result.lon, [0, 5, 10])
    np.testing.assert_array_equal(result.tas, source.tas.values[58:61, 28:30, 36:39])


def test_subset_crosses_antimeridian():
    result = subset(temperature_dataset(), {"area": "175,-5,-175,5"})
    np.testing.assert_array_equal(result.lon, [-180, -175, 175])
    assert result.sizes["lat"] == 3


@pytest.mark.parametrize(
    "parameters",
    [
        {"time": "1999/1999"},
        {"time": "2000-02-01/2000-01-01"},
        {"time": "invalid"},
        {"time": "/2000"},
        {"area": "0,51,1,52"},
        {"area": "0,60,10,50"},
        {"area": "0,0,nan,10"},
        {"area": "bad"},
        {"area": "0,0,500,50"},
        {"level": "1000"},
        {"time_components": "month:01"},
    ],
)
def test_invalid_subset(parameters):
    with pytest.raises(OperatorError) as caught:
        subset(temperature_dataset(), parameters)
    assert caught.value.parameter == next(iter(parameters))


def test_empty_selection_reports_supplied_coordinates():
    source = xr.Dataset(
        coords={
            "time": np.array(["2012-06-01", "2012-06-02"], dtype="datetime64[ns]"),
            "lat": [51.25, 51.5],
            "lon": [7.25, 7.5],
        }
    )
    with pytest.raises(OperatorError) as caught:
        subset(source, {"time": "2011/2011"})
    assert caught.value.parameter == "time"
    assert "2012-06-01" in str(caught.value)
    assert "2012-06-02" in str(caught.value)
    assert "2000" not in str(caught.value)

    with pytest.raises(OperatorError) as caught:
        subset(source, {"area": "0,0,1,1"})
    assert caught.value.parameter == "area"
    assert "latitude range: 51.25 to 51.5" in str(caught.value)
    assert "longitude range: 7.25 to 7.5" in str(caught.value)
    assert "5-degree" not in str(caught.value)


def test_empty_source_reports_empty_coordinate():
    source = xr.Dataset(coords={"time": np.array([], dtype="datetime64[ns]")})
    with pytest.raises(OperatorError, match="available range: empty"):
        subset(source, {"time": "2012/2012"})


def test_average_values_and_metadata():
    source = xr.Dataset(
        {"tas": (("time", "lat", "lon"), [[[1.0, 3.0], [5.0, 7.0]], [[9.0, 11.0], [13.0, 15.0]]])},
        coords={"time": [0, 1], "lat": [0, 5], "lon": [0, 5]},
    )
    source.tas.attrs["units"] = "K"
    result = average(source, ["time", "latitude"])
    assert result.tas.dims == ("lon",)
    np.testing.assert_array_equal(result.tas, [7, 9])
    assert result.tas.attrs == {"units": "K", "cell_methods": "time: mean lat: mean"}
    assert average(source, ["time", "latitude", "longitude"]).tas.item() == 8


@pytest.mark.parametrize("dimension", ["level", "realization"])
def test_absent_average_dimension(dimension):
    with pytest.raises(OperatorError):
        average(temperature_dataset(), [dimension])


@pytest.mark.parametrize("dataset_id", ["dummy.tas", "other.tas"])
def test_fixed_orchestrate(dataset_id):
    source = temperature_dataset()
    workflow = {"inputs": {"tas": [dataset_id]}, "steps": {"ignored": {"operator": "unsupported"}}}
    result = orchestrate(source, json.dumps(workflow))
    assert result.tas.dims == ("time",)
    np.testing.assert_array_equal(result.time, source.time[:2])
    np.testing.assert_allclose(result.tas, source.tas.values[:2, 28:30, 36:39].mean(axis=(1, 2)), rtol=1e-6)
    assert result.attrs["rookish_dataset_id"] == dataset_id
    assert json.loads(result.attrs["rookish_pipeline"]) == [
        {"operator": "subset", "time": "2000-01-01/2000-01-02", "area": "0,50,10,55"},
        {"operator": "average", "dims": ["latitude", "longitude"]},
    ]


@pytest.mark.parametrize(
    "workflow",
    [
        "invalid",
        "[]",
        "{}",
        '{"inputs": {}}',
        '{"inputs": {"tas": []}}',
        '{"inputs": {"tas": ["a", "b"]}}',
        '{"inputs": {"tas": [null]}}',
        '{"inputs": {"tas": " "}}',
    ],
)
def test_invalid_orchestrate(workflow):
    with pytest.raises(OperatorError):
        orchestrate(temperature_dataset(), workflow)
