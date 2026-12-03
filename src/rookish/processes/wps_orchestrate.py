"""Dummy implementation of Rook's orchestrate process."""

from pywps import FORMATS, ComplexInput

from .dummy import DummyProcess


class Orchestrate(DummyProcess):
    """Accept a workflow document without executing any of its steps."""

    def __init__(self):
        super().__init__(
            "orchestrate",
            "Orchestrate (dummy)",
            [ComplexInput("workflow", "Workflow", supported_formats=[FORMATS.JSON], min_occurs=1, max_occurs=1)],
        )
