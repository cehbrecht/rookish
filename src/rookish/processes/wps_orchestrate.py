"""Fixed synthetic subset and average workflow for Rook clients."""

import json

from pywps import FORMATS, ComplexInput, Process
from pywps.app.exceptions import ProcessError

from rookish.helpers.putils import operation_delay, process_outputs, write_outputs

from rookish.operators import OperatorError, average, subset
from rookish.synthetic import temperature_dataset


class Orchestrate(Process):
    """Use the workflow input dataset ID and execute the fixed demo pipeline.

    Submitted steps are ignored. The pipeline selects 2000-01-01/2000-01-02
    and area 0,50,10,55, then averages latitude and longitude.
    """

    def __init__(self):
        inputs = [ComplexInput("workflow", "Workflow", supported_formats=[FORMATS.JSON], min_occurs=1, max_occurs=1)]
        super().__init__(
            self._handler,
            identifier="orchestrate",
            title="Orchestrate (fixed synthetic pipeline)",
            abstract="Run a fixed subset and spatial average using the workflow input dataset ID; submitted steps are ignored.",
            version="1.0",
            inputs=inputs,
            outputs=process_outputs(),
            store_supported=True,
            status_supported=True,
        )

    def _handler(self, request, response):
        parameters = {name: [item.data for item in values] for name, values in request.inputs.items() if values}
        dataset = temperature_dataset()
        try:
            dataset = orchestrate(dataset, parameters["workflow"][0], delay=operation_delay())
        except OperatorError as error:
            raise ProcessError(f"{error.parameter}: {error}") from error
        return write_outputs(dataset, response, workdir=self.workdir, identifier=self.identifier, parameters=parameters)


def orchestrate(dataset, workflow, *, delay=0):
    """Run the fixed demo pipeline using the workflow's single input dataset ID.

    Parameters
    ----------
    dataset : xarray.Dataset
        Generated source data.
    workflow : str
        Rooki workflow JSON; only dataset IDs from inputs are used.
    delay : float, optional
        Simulated processing time in seconds for each of the two operations.

    Returns
    -------
    xarray.Dataset
        Two daily spatial means with the dataset ID and executed steps recorded.
    """
    try:
        document = json.loads(workflow)
    except (ValueError, TypeError, RecursionError) as error:
        raise OperatorError("Expected a JSON workflow object.", "workflow") from error
    inputs = document.get("inputs") if isinstance(document, dict) else None
    if not isinstance(inputs, dict) or not inputs:
        raise OperatorError("Provide one dataset ID in workflow.inputs, for example {'tas': ['dummy.tas']}.", "workflow")
    dataset_ids = []
    for value in inputs.values():
        values = value if isinstance(value, list) else [value]
        if not values or any(not isinstance(value, str) or not value.strip() for value in values):
            raise OperatorError("Workflow inputs must contain nonempty dataset ID strings.", "workflow")
        dataset_ids.extend(values)
    if len(set(dataset_ids)) != 1:
        raise OperatorError("The fixed demo pipeline requires exactly one input dataset ID.", "workflow")
    selection = {"time": "2000-01-01/2000-01-02", "area": "0,50,10,55"}
    dimensions = ["latitude", "longitude"]
    result = average(subset(dataset, selection, delay=delay), dimensions, delay=delay)
    result.attrs["rookish_dataset_id"] = dataset_ids[0]
    result.attrs["rookish_pipeline"] = json.dumps(
        [
            {"operator": "subset", **selection},
            {"operator": "average", "dims": dimensions},
        ]
    )
    return result
