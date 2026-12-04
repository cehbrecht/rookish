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

Start the service
-----------------

In a separate terminal, activate the environment where rookish is installed
and start the service::

   conda activate rookish
   rookish start

Leave this terminal running. The default WPS endpoint is
``http://localhost:5000/wps``.

Create the notebook environment
-------------------------------

From the repository root, enter this folder and create the environment::

   cd notebooks
   conda env create -f environment.yml
   conda activate rookish-notebooks
   jupyter lab

The local ``environment.yml`` defines a separate ``rookish-notebooks``
environment with rooki, JupyterLab, a Python kernel, xarray, and NetCDF support.
It connects to the service running in the other terminal.

Run the demos
-------------

Open one of these notebooks in JupyterLab:

* ``subset.ipynb``: submit a subset request with time and area parameters.
* ``average.ipynb``: submit an average request with spatial dimensions.
* ``orchestrate.ipynb``: build and submit a subset + average operator workflow.

Select the Python kernel from ``rookish-notebooks`` and run all cells from
the top. Each demo inspects the Metalink response, downloads the NetCDF file,
opens it with xarray, and displays provenance references. The final cell closes
the dataset and removes the temporary local downloads.

Each notebook sets ``ROOK_URL`` before importing rooki. Edit that value for
another deployment and rerun from the first cell. The demos use asynchronous
execution with the default detached processing backend in rookish.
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
