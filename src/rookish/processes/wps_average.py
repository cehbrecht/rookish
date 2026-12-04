"""Synthetic implementation of Rook's average process."""

from pywps import LiteralInput

from .dummy import DummyProcess, collection_input, compatibility_inputs


class Average(DummyProcess):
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
        super().__init__("average", "Average by Dimensions (synthetic)", inputs)
