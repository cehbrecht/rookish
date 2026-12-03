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

``subset`` and ``average`` also accept the compatibility flags
``pre_checked`` and ``apply_fixes``. All inputs are ignored after WPS input
validation: collections need not exist, no climate data is opened, and no
workflow steps, subsetting, or averaging are performed.

Every execution generates a real NetCDF4 file containing ``tas(time, lat, lon)``
with shape ``(2, 2, 3)`` and constant temperature 280 K. Coordinates cover
2000-01-01/2000-01-02, latitudes 50/51, and longitudes 0/1/2. Metadata explicitly
marks the data as synthetic and records the process identifier.

The Rook-style outputs are ``output`` (a Metalink v4 document containing a
download URL for the NetCDF file), ``prov`` (dummy PROV-JSON), and ``prov_plot``
(a fixed one-pixel PNG placeholder). Stored asynchronous execution is supported.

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
      --data-urlencode 'DataInputs=workflow={"steps": []}@mimeType=application/json'

Follow the ``output`` reference in the Execute response, then the NetCDF URL
inside that Metalink document. Each execution has its own output location.

Cuckoo request inspection
-------------------------

Cuckoo is a transparent WSGI broker middleware, enabled by default for the demo.
Run ``rookish start`` to use it. To disable it, add this section to a PyWPS
configuration file (for example,
``cuckoo.cfg``)::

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
namespace-qualified WPS requests. Only top-level process identifiers are logged;
input values and full request bodies are not logged.

XML bodies are buffered in memory and replayed byte-for-byte to PyWPS.
Malformed or unsafe XML is passed through for PyWPS to handle. Requests,
response status, headers, and streamed response bodies retain their existing
behavior, including asynchronous execution and the Rooki notebooks.
This milestone performs no routing, remote forwarding, or dataset discovery.

The standalone ``cuckoo`` module depends only on Python, Werkzeug, and
defusedxml. It can wrap any WSGI application with ``Cuckoo(app)``; outside
Rookish it uses the standard Python logger named ``cuckoo``.

Documentation
-------------

Rooki demo notebooks for ``subset``, ``average``, and ``orchestrate`` are in
`notebooks <notebooks/README.rst>`_. Each shows a request,
Metalink inspection, a NetCDF download, and opening the synthetic result with
xarray. Create their separate environment and launch JupyterLab from the
repository root::

    cd notebooks
    conda env create -f environment.yml
    conda activate rookish-notebooks
    jupyter lab

Keep ``rookish start`` running in the ``rookish`` environment in another terminal.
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
