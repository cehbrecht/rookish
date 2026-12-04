"""Fixed synthetic subset and average workflow for Rook clients."""

from pywps import FORMATS, ComplexInput

from .dummy import DummyProcess


class Orchestrate(DummyProcess):
    """Use the workflow input dataset ID and execute the fixed demo pipeline.

    Submitted steps are ignored. The pipeline selects 2000-01-01/2000-01-02
    and area 0,50,10,55, then averages latitude and longitude.
    """

    def __init__(self):
        super().__init__(
            "orchestrate",
            "Orchestrate (fixed synthetic pipeline)",
            [ComplexInput("workflow", "Workflow", supported_formats=[FORMATS.JSON], min_occurs=1, max_occurs=1)],
        )
