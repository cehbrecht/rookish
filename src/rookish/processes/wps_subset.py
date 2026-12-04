"""Synthetic implementation of Rook's subset process."""

from pywps import LiteralInput

from .dummy import DummyProcess, collection_input, compatibility_inputs


class Subset(DummyProcess):
    """Subset generated temperature data by time and area with xarray."""

    def __init__(self):
        inputs = [collection_input()]
        inputs.extend(
            LiteralInput(name, title, data_type="string", min_occurs=0)
            for name, title in [("time", "Time Period"), ("time_components", "Time Components"), ("area", "Area"), ("level", "Level")]
        )
        inputs.extend(compatibility_inputs())
        inputs.append(LiteralInput("original_files", "Original Files", data_type="boolean", default="0"))
        super().__init__("subset", "Subset (synthetic)", inputs)
