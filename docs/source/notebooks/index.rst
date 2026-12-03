========
Examples
========

These notebooks use rooki to call each of rookish's three processes, inspect
the Metalink response, download the NetCDF result, and open it with xarray.
The orchestrate example builds a subset + average workflow with rooki operators.

Rookish always returns fixed synthetic data: it does not read collections,
subset data, compute averages, or execute workflow steps.

.. toctree::
   :maxdepth: 1

   README
   subset
   average
   orchestrate
   example
