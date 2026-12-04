=======
Rookish
=======


+----------------------------+-----------------------------------------------------+
| Versions                   | |pypi| |conda| |versions|                           |
+----------------------------+-----------------------------------------------------+
| Documentation and Support  | |docs| |gitter|                                     |
+----------------------------+-----------------------------------------------------+
| Open Source                | |license|                                           |
+----------------------------+-----------------------------------------------------+
| Coding Standards           | |ruff| |prek| |pre-commit-ci| |zizmor|              |
+----------------------------+-----------------------------------------------------+
| Development Status         | |status| |build|                                    |
+----------------------------+-----------------------------------------------------+

Rookish (the bird)
  *Rookish is a bird ...*

A WPS that looks like Rook but for testing only.

Dummy processes
---------------

Rookish exposes three Rook-style WPS 1.0.0 processes:

* ``subset`` accepts a required ``collection`` and optional ``time``,
  ``time_components``, ``area``, ``level``, and ``original_files``.
* ``average`` accepts a required ``collection`` and one to four ``dims``
  values (``time``, ``level``, ``latitude``, ``longitude``, ``realization``).
* ``orchestrate`` accepts a required ``workflow`` JSON document.

``subset`` and ``average`` use xarray on generated data. Collection IDs need
not exist and do not select different source data. The compatibility flags
``pre_checked``, ``apply_fixes``, and ``original_files`` have no effect.

The reproducible source contains daily ``tas(time, lat, lon)`` for the leap year
2000 on a global 5-degree grid: 366 times, 37 latitudes (-90 to 90), and 72
longitudes (-180 to 175). Temperatures in kelvin vary smoothly by latitude,
longitude, and season, with opposite seasons in the two hemispheres. Metadata
marks the data as synthetic; no external climate data is read.

``subset`` applies inclusive ``time=start/end`` and ``area=west,south,east,north``
selections. Longitudes use -180..180; west greater than east crosses the
antimeridian. Empty selections and malformed bounds return input errors.
``level`` and ``time_components`` currently return unsupported-input errors.
``average`` computes unweighted arithmetic means over the requested dimensions,
mapping ``latitude``/``longitude`` to ``lat``/``lon``. Reduced dimensions are
removed; units and mean cell-method metadata are preserved. ``level`` and
``realization`` return errors because the source has neither dimension.

``orchestrate`` always executes the same xarray pipeline: subset time
``2000-01-01/2000-01-02`` and area ``0,50,10,55``, then average over latitude
and longitude. The result is a two-day temperature series. Only the single
dataset ID in ``workflow.inputs`` varies (for example,
``{"inputs": {"tas": ["dummy.tas"]}}``); submitted steps and their parameters
are ignored. Missing or multiple distinct dataset IDs return errors. IDs are
recorded in output metadata and provenance; all IDs still use the same generated
source data. Provenance also records the two steps actually executed.

The Rook-style outputs are ``output`` (a Metalink v4 document containing a
download URL for the NetCDF file), ``prov`` (minimal PROV-JSON recording the
process and input parameters), and ``prov_plot`` (a fixed one-pixel PNG
placeholder). Stored asynchronous execution is supported.

Each subset or average operation simulates processing time with a one-second
pause by default; orchestrate adds two seconds across its two operations.
Set ``operation_delay`` in the ``[rookish]`` configuration section to adjust
the seconds per operation, or to ``0`` to disable the pause.

Python modules
--------------

``rookish.operators`` exposes the xarray ``subset`` and ``average`` functions.
Invalid inputs raise ``OperatorError`` (a ``ValueError``) with a ``parameter``
attribute identifying the input. WPS handlers translate these errors into
client-visible process failures. Empty selections report the supplied dataset's
coordinate ranges.

``rookish.synthetic.temperature_dataset`` generates the demo source. Importing
``rookish``, ``rookish.operators``, or ``rookish.synthetic`` does not initialize
the WPS service. The service entry point is ``rookish.wsgi:application``;
application factories are available as ``rookish.wsgi.create_app``.

Running locally
---------------

Run locally using the existing environment::

    conda activate rookish
    rookish start

Example requests::

    curl -G 'http://localhost:5000/wps' \
      --data-urlencode 'service=WPS' \
      --data-urlencode 'version=1.0.0' \
      --data-urlencode 'request=Execute' \
      --data-urlencode 'identifier=subset' \
      --data-urlencode 'DataInputs=collection=dummy;time=2000-01-01/2000-01-02'

    curl -G 'http://localhost:5000/wps' \
      --data-urlencode 'service=WPS' \
      --data-urlencode 'version=1.0.0' \
      --data-urlencode 'request=Execute' \
      --data-urlencode 'identifier=average' \
      --data-urlencode 'DataInputs=collection=dummy;dims=time'

    curl -G 'http://localhost:5000/wps' \
      --data-urlencode 'service=WPS' \
      --data-urlencode 'version=1.0.0' \
      --data-urlencode 'request=Execute' \
      --data-urlencode 'identifier=orchestrate' \
      --data-urlencode 'DataInputs=workflow={"inputs": {"tas": ["dummy.tas"]}, "steps": []}@mimeType=application/json'

Follow the ``output`` reference in the Execute response, then the NetCDF URL
inside that Metalink document. Each execution has its own output location.

Cuckoo inspection and static routing
------------------------------------

Cuckoo is a transparent WSGI broker middleware, enabled by default for the demo.
Run ``rookish start`` to use it. To disable it, add this section to a PyWPS
configuration file (for example, ``cuckoo.cfg``)::

    [cuckoo]
    enabled = false

Start Rookish with that file::

    rookish start --config cuckoo.cfg

Alternatively set ``PYWPS_CFG`` to the configuration file path. It takes
precedence over files passed to ``create_app`` or ``--config``. Set
``enabled = true`` to re-enable inspection.

Cuckoo logs the HTTP method, WPS request type, and process identifier at INFO
level through ``PYWPS.cuckoo``, using the existing PyWPS logging configuration.
For example: ``WPS request method=GET request='Execute' identifier='subset'``.
It inspects GET parameters case-insensitively and XML POST bodies, including
namespace-qualified WPS requests. Routing also logs the dataset IDs and chosen
endpoint. Full request bodies and other input values are not logged.

XML bodies are buffered in memory and replayed byte-for-byte to PyWPS.
Malformed or unsafe XML is passed through for PyWPS to handle. Local requests
and responses retain their existing behavior, including asynchronous execution
and the Rooki notebooks.

The standalone ``cuckoo`` package depends only on Python, requests, urllib3,
Werkzeug, and defusedxml. It can wrap any WSGI application with ``Cuckoo(app)``; outside
Rookish it uses the standard Python logger named ``cuckoo``.

The code in ``src/cuckoo/`` is organized into small modules:

* ``middleware.py`` coordinates inspection, local execution, and routing.
* ``inspection.py`` reads GET/XML request metadata and replays POST bodies.
* ``routing.py`` extracts dataset IDs and validates the endpoint mapping.
* ``catalog.py`` defines dataset discovery and a local JSON catalog provider.
* ``forwarding.py`` handles remote HTTP requests, headers, and transport errors.
* ``exceptions.py`` defines typed broker failures.
* ``responses.py`` serializes broker failures as OWS exception reports.

The public import remains ``from cuckoo import Cuckoo``.

Configure static routes
~~~~~~~~~~~~~~~~~~~~~~~

Add an exact, case-sensitive dataset-to-endpoint mapping as a JSON object in
the same configuration file::

    [cuckoo]
    enabled = true
    routes = {"remote.tas": "http://localhost:5002/wps", "local.tas": null}
    timeout = 30

``routes`` defaults to ``{}``: unmapped datasets and ``null`` destinations
stay local. An endpoint matching the incoming WPS URL also stays local.
Endpoint URLs must be absolute HTTP(S) URLs without query strings, fragments,
or credentials. ``timeout`` is a positive number of seconds used for both
connection and read timeouts.

Query a dataset catalog
~~~~~~~~~~~~~~~~~~~~~~~

Cuckoo accepts a ``Catalog`` query provider. For every eligible Execute request,
it calls ``find_nodes(dataset_id)`` for each exact dataset ID extracted from
the inputs. Each result contains all nodes advertising that dataset, expressed
as ``Node(id, endpoint)`` objects. This allows replicated datasets and keeps
storage and discovery separate from request forwarding.

The demo uses a local JSON provider::

    [cuckoo]
    catalog = /etc/rookish/catalog.json
    node = ceda
    routes = {}

The catalog contains ``nodes`` (node names mapped to WPS URLs) and ``datasets``
(a list of objects with ``ds_id`` and ``node``). Repeating an ID on different
nodes represents replicas. See ``etc/compose/catalog.json`` for an example.
The local provider loads a validated snapshot at startup and answers queries
from it; restart workers after editing the file. Paths are relative to the
worker's working directory unless absolute. The configured ``node`` identifies
local ownership explicitly, including behind nginx. Invalid inventories or an
unknown local node fail startup.

Cuckoo intersects the node sets for all requested datasets. It prefers the
local node if available, otherwise selects a common node deterministically
by node ID. An unknown dataset returns HTTP 400; no common node returns
HTTP 400. A provider raising ``CatalogError`` returns HTTP 503. These cases do
not fall back to local execution. Static ``routes`` remain available as a
separate mode and cannot be combined with a catalog.

A production catalog adapter can implement the same contract against a database
or discovery service and be passed to ``Cuckoo`` directly::

    from cuckoo import Cuckoo
    from cuckoo.catalog import CatalogError, Node

    class DatasetCatalog:
        def find_nodes(self, dataset_id: str) -> frozenset[Node]:
            # Query exact dataset availability in your catalog here.
            # Return validated node IDs/endpoints, or an empty set if absent.
            # Raise CatalogError if the query cannot be completed.
            ...

    application = Cuckoo(wps_app, catalog=DatasetCatalog(), local_node="ceda")

Providers must return stable node IDs and validated absolute HTTP(S) endpoints,
without query strings, fragments or credentials. Availability is distinct from
node health: Cuckoo does not probe nodes or retry jobs on another replica.
The bundled provider requires neither Intake nor network access.

Only Execute requests for these process interfaces are eligible for routing:

* ``subset`` and ``average``: dataset IDs come from the ``collection`` input.
* ``orchestrate``: dataset IDs come from the inline JSON ``workflow`` input's
  top-level ``inputs`` mapping. Each value is a dataset string or list of
  dataset strings, as emitted by Rooki. For example,
  ``{"inputs": {"tas": ["remote.tas"]}, "steps": {}, "outputs": {}}``.
  Step references such as ``inputs/tas`` and ``subset_tas_1/output`` are not
  dataset IDs. Referenced workflow documents are not fetched for inspection.

In static route mode, all extracted datasets must resolve to one destination.
A workflow spanning local and remote datasets, or multiple remote endpoints,
returns HTTP 400. In catalog mode, a single node must hold every dataset.
Requests without extractable dataset IDs and unsupported process identifiers
stay local. GetCapabilities and DescribeProcess always stay local.

Remote requests retain their method, query parameters, and XML body. Cuckoo
uses ``requests`` and returns the remote HTTP status and response body,
including the original ExecuteResponse ``statusLocation`` and output URLs.
Hop-by-hop headers are removed; compressed responses are decoded by requests
and their length/encoding headers adjusted. Redirects are returned to the
client without following them.

Forwarded requests carry ``X-Cuckoo-Forwarded: 1``. A receiving Cuckoo may
execute locally, but returns HTTP 508 if another forwarding hop would be
needed. This is a loop guard, not authentication. Connection failures return
HTTP 502 and timeouts return HTTP 504; neither triggers local execution or an
automatic retry. Broker errors use OWS 1.1 ``ExceptionReport`` XML (``text/xml``). There is no STAC
discovery, authentication, workflow splitting, or status URL rewriting.

Expected failures use the exception hierarchy in ``cuckoo.exceptions``:
``CatalogError``, ``DatasetNotFoundError``, ``NoCommonNodeError``,
``ConflictingRoutesError``, ``ForwardingLoopError``, ``RemoteConnectionError``
and ``RemoteTimeoutError`` inherit from ``CuckooError``. Catalog adapters may
subclass ``CatalogError``. The middleware translates these errors into the
HTTP responses described above, without exposing exception details to clients.
Unknown datasets use ``InvalidParameterValue`` (HTTP 400), with ``collection``
or ``workflow`` as the locator. Routing and infrastructure errors use
``NoApplicableCode`` without a locator. Reports declare version ``1.1.0`` and
the ``http://www.opengis.net/ows/1.1`` namespace, as used by WPS 1.0.
They are standalone rejection reports, produced before a job is accepted;
accepted downstream jobs retain their original responses and status documents.
Transport exceptions retain their original cause. Unexpected exceptions and
errors from the wrapped WPS application propagate normally.
``ConfigurationError`` also inherits from ``ValueError`` and fails startup for
invalid configuration or an unreadable/malformed local inventory. The existing
``from cuckoo.catalog import CatalogError`` import remains supported.

Run two Rookish instances
~~~~~~~~~~~~~~~~~~~~~~~~~

The repository includes ``etc/cuckoo-ceda.cfg`` (port 5001, forwarding
``dummy.tas`` to DKRZ) and ``etc/cuckoo-dkrz.cfg`` (port 5002, executing locally).
They use separate work directories, outputs, logs, and databases. From the
repository root, create the directories::

    mkdir -p /tmp/rookish-ceda/outputs /tmp/rookish-ceda/work /tmp/rookish-dkrz/outputs /tmp/rookish-dkrz/work

Activate the Rookish environment in two terminals. Start DKRZ in the first::

    PYWPS_CFG=etc/cuckoo-dkrz.cfg rookish start

Start CEDA in the second::

    PYWPS_CFG=etc/cuckoo-ceda.cfg rookish start

Each command sets ``PYWPS_CFG`` for its own instance, including its initial
logging configuration. Use foreground mode for both instances. Submit an
asynchronous request to CEDA::

    curl -G 'http://localhost:5001/wps' \
      --data-urlencode 'service=WPS' \
      --data-urlencode 'version=1.0.0' \
      --data-urlencode 'request=Execute' \
      --data-urlencode 'identifier=subset' \
      --data-urlencode 'DataInputs=collection=dummy.tas' \
      --data-urlencode 'storeExecuteResponse=true' \
      --data-urlencode 'status=true'

Its ``statusLocation`` points directly to DKRZ at port 5002. Poll that URL until
completion, then follow its output references. Change the collection to
``local.tas`` to execute on CEDA instead. Both instances expose their own local
GetCapabilities and DescribeProcess responses. To run the three Rooki demos
through CEDA, set their ``ROOK_URL`` to ``http://localhost:5001/wps``; their
``dummy.tas`` inputs then execute on DKRZ. In a deployment, use endpoint and
output URLs that the broker and clients can reach directly.

Run the Cuckoo demo with Docker Compose
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Start nginx and three Rookish instances (CEDA, DKRZ and IPSL) from the repository root::

    cp .env.example .env
    docker compose up --build -d --wait

Compose automatically loads ``ROOKISH_PORT`` and ``ROOKISH_PUBLIC_URL`` from
``.env``. The example uses port 8080; edit it for your deployment. The local
``.env`` file is ignored by Git; ``.env.example`` contains the shared defaults.

The public endpoint is ``http://localhost:8080/wps``. nginx distributes WPS
requests round robin across the three instances. Each runs Gunicorn with one
worker and Cuckoo enabled. All three read the same local catalog, mounted
read-only, and route exact dataset IDs to their owner over the Docker network.
Only nginx publishes a host port.

The catalog uses verified dataset IDs from the
`C3S CMIP6 Intake catalog <https://github.com/cp4cds/c3s_34g_manifests/blob/master/intake/catalogs/c3s.yaml>`_,
as used by the linked
`Rooki notebook <https://github.com/roocs/rooki/blob/master/notebooks/demo/demo-intake-catalog.ipynb>`_.
Each node owns historical monthly (``Amon``) ``tas`` and ``pr`` datasets:

* CEDA: MOHC, UKESM1-0-LL, r1i1p1f2, gn, v20190406.
* DKRZ: MPI-M, MPI-ESM1-2-LR, r1i1p1f1, gn, v20190710.
* IPSL: IPSL, IPSL-CM6A-LR, r1i1p1f1, gr, v20180803.
* CEDA and DKRZ: NCAR, CESM2, r1i1p1f1, gn; ``tas`` v20190308 and ``pr`` v20190401.

The NCAR group demonstrates replicas: the same exact dataset IDs are listed
on both CEDA and DKRZ. Requests arriving at CEDA or DKRZ execute locally; requests arriving
at IPSL forward to CEDA under the current deterministic selection policy. For example,
``c3s-cmip6.CMIP.NCAR.CESM2.historical.r1i1p1f1.Amon.tas.gn.v20190308``
is available on CEDA and DKRZ.

For example, DKRZ owns
``c3s-cmip6.CMIP.MPI-M.MPI-ESM1-2-LR.historical.r1i1p1f1.Amon.tas.gn.v20190710``.
The catalog records its source snapshot URL. These IDs model data placement;
Rookish still produces synthetic outputs and does not download the climate data.

Gunicorn serves WPS requests. nginx serves status XML and output files from
one named volume, ``outputs``, shared by all three Rookish instances and
mounted read-only into nginx. Docker manages this shared disk directly. A
small ``init-storage`` container creates the instance directories once and
exits before the Rookish instances start; it does not run a storage server.
Each instance writes to its own
subdirectory (``/srv/outputs/ceda``, ``dkrz`` or ``ipsl``) and advertises
its own prefix: ``/outputs/ceda``, ``/outputs/dkrz`` or ``/outputs/ipsl``. Status polling
and downloads bypass the WPS upstream, so they always reach the correct
files. No Werkzeug development server or sticky sessions are needed.
Each instance has its own temporary work directory, log and SQLite database.
Keep one Gunicorn worker per instance for this demo; add instances to scale
it rather than creating independent PyWPS scheduling state within a container.

Submit the asynchronous request above to ``http://localhost:8080/wps``.
Use the full DKRZ dataset ID above as the collection; ``statusLocation`` points to
``http://localhost:8080/outputs/dkrz/...``, including when CEDA or IPSL received the
request. Unknown collections return HTTP 400 in catalog mode. The
``X-Rookish-Upstream`` response header identifies the initial Gunicorn backend.
The demo notebooks use this endpoint and full catalog IDs by default:
subset routes to DKRZ, average to CEDA, and orchestrate to IPSL.

With a Rookish Python environment activated, verify round robin, forwarding,
async completion and output downloads (including NetCDF) for all three
processes::

    python scripts/check-compose.py http://localhost:8080

To use a different host port or advertise an address reachable from another
machine, edit both values in ``.env`` (no trailing slash on the URL). Shell
variables can override the file for a single command::

    ROOKISH_PORT=8081 ROOKISH_PUBLIC_URL=http://localhost:8081 docker compose up -d --wait
    python scripts/check-compose.py http://localhost:8081

Inspect logs and stop the stack with::

    docker compose logs -f
    docker compose down

The output volume survives ``down``; ``docker compose down -v`` deletes the demo
outputs. Work directories and SQLite state are temporary, so stop the stack
after jobs finish. The configuration is in ``etc/compose/``. It uses three
fixed backends; do not use ``--scale`` without giving additional instances
their own output prefixes and subdirectories and updating the nginx upstream.

Documentation
-------------

Rooki demo notebooks for ``subset``, ``average``, and ``orchestrate`` are in
`notebooks <notebooks/README.rst>`_. Additional demos compare subset responses
from the three services and show WPS and Cuckoo errors. The process demos show a request,
result inspection, a NetCDF download, and opening the synthetic result with
xarray. They use catalog dataset IDs with the Docker Compose demo. Create
their separate environment and launch JupyterLab from the
repository root::

    cd notebooks
    conda env create -f environment.yml
    conda activate rookish-notebooks
    jupyter lab

Keep the Docker Compose demo running in another terminal.
See the notebook README for setup and environment update instructions.

Learn more about Rookish in its official documentation at https://rookish.readthedocs.io.

Submit bug reports, questions and feature requests at https://github.com/cehbrecht/rookish/issues

Contributing
------------

You can find information about contributing in our `Developer Guide`_.

Please use bump-my-version_ to release a new version.


License
-------

* Free software: Apache Software License 2.0
* Documentation: https://rookish.readthedocs.io.


Credits
-------

This package was created with Cookiecutter_ and the `bird-house/cookiecutter-birdhouse`_ project template.

.. _Cookiecutter: https://github.com/audreyr/cookiecutter
.. _`bird-house/cookiecutter-birdhouse`: https://github.com/bird-house/cookiecutter-birdhouse
.. _`Developer Guide`: https://rookish.readthedocs.io/en/latest/dev_guide.html
.. _bump-my-version: https://rookish.readthedocs.io/en/latest/dev_guide.html#bump-a-new-version

.. |build| image:: https://github.com/cehbrecht/rookish/actions/workflows/main.yml/badge.svg
        :target: https://github.com/cehbrecht/rookish/actions/workflows/main.yml
        :alt: Build Status

.. |conda| image:: https://img.shields.io/conda/vn/conda-forge/rookish.svg
        :target: https://anaconda.org/conda-forge/rookish
        :alt: Conda-forge Build Version

.. |docs| image:: https://readthedocs.org/projects/rookish/badge/?version=latest
        :target: https://rookish.readthedocs.io/en/latest/?version=latest
        :alt: Documentation Status

.. |gitter| image:: https://badges.gitter.im/bird-house/birdhouse.svg
        :target: https://gitter.im/bird-house/birdhouse
        :alt: Bird-house Gitter Chat

.. |license| image:: https://img.shields.io/github/license/cehbrecht/rookish.svg
        :target: https://github.com/cehbrecht/rookish/blob/main/LICENSE.txt
        :alt: License

.. |pypi| image:: https://img.shields.io/pypi/v/rookish.svg
        :target: https://pypi.python.org/pypi/rookish
        :alt: Python Package Index Build

.. |pre-commit-ci| image:: https://results.pre-commit.ci/badge/github/cehbrecht/rookish/main.svg
        :target: https://results.pre-commit.ci/latest/github/cehbrecht/rookish/main
        :alt: pre-commit.ci status

.. |prek| image:: https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/j178/prek/master/docs/assets/badge-v0.json
        :target: https://github.com/j178/prek
        :alt: prek

.. |ruff| image:: https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json
        :target: https://github.com/astral-sh/ruff
        :alt: Ruff

.. |status| image:: https://www.repostatus.org/badges/latest/wip.svg
        :alt: Project Status: WIP – Initial development is in progress, but there has not yet been a stable, usable release suitable for the public.
        :target: https://www.repostatus.org/#wip

.. |versions| image:: https://img.shields.io/pypi/pyversions/rookish.svg
        :target: https://pypi.python.org/pypi/rookish
        :alt: Supported Python Versions

.. |zizmor| image:: https://img.shields.io/badge/%F0%9F%8C%88-zizmor-white?labelColor=white
        :target: https://zizmor.sh/
        :alt: zizmor
