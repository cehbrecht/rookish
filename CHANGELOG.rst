=========
Changelog
=========


`Unreleased <https://github.com/cehbrecht/rookish>`_ (latest)
-------------------------------------------------------------

Changes
^^^^^^^
* Generate reproducible daily temperature data for 2000 with spatial and seasonal
  variation on a global 5-degree grid.
* Apply time and area subsets and unweighted dimension averages with xarray.
* Execute a fixed subset and spatial average pipeline for ``orchestrate``, using
  the workflow input dataset ID and recording the executed steps in provenance.
* Simulate processing time with a configurable one-second delay per operation;
  set ``[rookish] operation_delay = 0`` to disable it.
* Keep WPS process definitions separate from operators, synthetic data generation,
  and shared process helpers.
* Use ``rookish.wsgi:application`` as the explicit service entry point. Importing
  ``rookish``, its operators, or its data generator does not initialize WSGI.

Fixes
^^^^^
* Report invalid operator inputs and empty selections with dataset coordinate
  ranges through client-visible WPS process failures.

.. _changes_0.1.0:

`v0.1.0 <https://github.com/cehbrecht/rookish/tree/0.1.0>`_
-----------------------------------------------------------

Contributors: Carsten Ehbrecht (:user:`cehbrecht`).

Changes
^^^^^^^
* First release on PyPI.
