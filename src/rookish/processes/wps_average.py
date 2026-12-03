"""Dummy implementation of Rook's average process."""

from pywps import LiteralInput

from .dummy import DummyProcess, collection_input, compatibility_inputs


class Average(DummyProcess):
    """Accept averaging dimensions and return fixed synthetic data."""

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
        super().__init__("average", "Average by Dimensions (dummy)", inputs)
