"""Synthetic implementation of Rook's subset process."""

from pywps import LiteralInput, Process
from pywps.app.exceptions import ProcessError
from pywps.exceptions import InvalidParameterValue

from rookish.helpers.putils import collection_input, compatibility_inputs, process_outputs, write_outputs

from rookish.operators import subset
from rookish.synthetic import temperature_dataset


class Subset(Process):
    """Subset generated temperature data by time and area with xarray."""

    def __init__(self):
        inputs = [collection_input()]
        inputs.extend(
            LiteralInput(name, title, data_type="string", min_occurs=0)
            for name, title in [("time", "Time Period"), ("time_components", "Time Components"), ("area", "Area"), ("level", "Level")]
        )
        inputs.extend(compatibility_inputs())
        inputs.append(LiteralInput("original_files", "Original Files", data_type="boolean", default="0"))
        super().__init__(
            self._handler,
            identifier="subset",
            title="Subset (synthetic)",
            abstract="Subset generated temperature by time and area. Collection IDs use synthetic source data.",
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
            dataset = subset(dataset, {name: values[0] for name, values in parameters.items()})
        except InvalidParameterValue as error:
            raise ProcessError(f"{error.locator}: {error.description}") from error
        return write_outputs(dataset, response, workdir=self.workdir, identifier=self.identifier, parameters=parameters)
