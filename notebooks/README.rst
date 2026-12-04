Notebook setup and usage
========================

These demos use rooki to call the rookish ``subset``, ``average``, and
``orchestrate`` processes. Rookish generates reproducible temperature data with
spatial and seasonal variation. Subset and average use xarray to process that
data; collection IDs do not resolve external climate files. Orchestrate always
runs a fixed subset and spatial average, using the submitted input dataset ID
and ignoring submitted workflow steps.

Each subset or average operation pauses for one second by default. Orchestrate
adds two seconds across its two operations. Set ``operation_delay`` in the
``[rookish]`` service configuration to adjust the seconds per operation, or to
``0`` to disable the pause.

Start the Compose demo
----------------------

From the repository root, start the demo stack::

   cp .env.example .env
   docker compose up --build -d --wait

If you already have a ``.env`` file, keep your existing settings. The example
configuration exposes the WPS endpoint at ``http://localhost:8080/wps``.
See the repository README for Compose configuration details.

Create the notebook environment
-------------------------------

From the repository root, enter this folder and create the environment::

   cd notebooks
   conda env create -f environment.yml
   conda activate rookish-notebooks
   jupyter lab

The local ``environment.yml`` defines a separate ``rookish-notebooks``
environment with rooki, JupyterLab, a Python kernel, xarray, and NetCDF support.
It connects to the running Compose stack.

Run the demos
-------------

Open one of these notebooks in JupyterLab:

* ``subset.ipynb``: subset a DKRZ dataset by time and area.
* ``average.ipynb``: average a CEDA dataset over spatial dimensions.
* ``orchestrate.ipynb``: submit a subset + average workflow for an IPSL dataset.
* ``subset-services.ipynb``: see the three nginx backends and subset results
  produced by CEDA, DKRZ, and IPSL through the same public endpoint.
* ``errors.ipynb``: inspect HTTP status codes and XML error reports for unknown
  datasets, workflows with no common node, the forwarding-loop guard, and
  invalid WPS requests. It also lists Cuckoo's catalog and transport errors.

The successful requests use exact dataset IDs from ``etc/compose/catalog.json``. Cuckoo routes
the request to the owning node, regardless of which node receives it first.
The catalog models data placement; outputs remain synthetic daily temperature
data for 2000, even though the catalog IDs describe monthly climate data.

Select the Python kernel from ``rookish-notebooks`` and run all cells from
the top. The process demos display the response and download URLs, download the
NetCDF file, and open it with xarray. They close the datasets after inspection.
Rooki stores downloads in a local temporary directory.

The service comparison and error notebooks require all three Compose backends.
The error examples use ``requests`` to show the original HTTP response without
raising client exceptions. They leave the stack running normally.

Each notebook sets ``ROOK_URL`` before importing rooki, defaulting to
``http://localhost:8080/wps``. To use another deployment, set ``ROOK_URL`` to
its full WPS endpoint before launching JupyterLab, for example::

   ROOK_URL=http://localhost:8081/wps jupyter lab

Restart the kernel and run from the first cell after changing the endpoint.
For a standalone ``rookish start`` service, use
``ROOK_URL=http://localhost:5000/wps``. The notebook test runner can also set
``WPS_URL`` to the service base URL (without ``/wps``).
The demos use asynchronous execution with the default detached processing backend.
Documentation builds display them without sending service requests.

Update the environment
----------------------

After changing dependencies or pulling an updated environment file, run these
commands from this notebooks folder::

   conda activate rookish-notebooks
   conda env update -f environment.yml

Restart JupyterLab and its notebook kernels after the update. For subsequent
sessions, activate the existing environment and launch JupyterLab from this
folder; you only need to create the environment once.

Alternative pip setup
---------------------

From the repository root, install the matching dependency group into your
chosen Python environment::

   python -m pip install --group notebooks
   jupyter lab notebooks
