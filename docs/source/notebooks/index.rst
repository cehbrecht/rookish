========
Examples
========

These notebooks use rooki to call each of rookish's three processes, inspect
the Metalink response, download the NetCDF result, and open it with xarray.
The orchestrate example builds a subset + average workflow with rooki operators.

Rookish generates temperature data with spatial and seasonal variation, then
uses xarray for subsetting and averaging. Collection IDs do not resolve external
files. Orchestrate always executes a fixed subset and spatial average; submitted
workflow steps are ignored. Each operation pauses for one second by default,
configurable through ``[rookish] operation_delay``.

.. toctree::
   :maxdepth: 1

   README
   subset
   average
   orchestrate
   example
