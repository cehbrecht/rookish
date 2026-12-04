========
Examples
========

These notebooks use rooki with the Docker Compose demo and dataset IDs from
``etc/compose/catalog.json``. They display the response, download the NetCDF
result, and open it with xarray.
The orchestrate example builds a subset + average workflow with rooki operators.
The service comparison shows responses from CEDA, DKRZ, and IPSL. The error
notebook displays WPS and Cuckoo HTTP status codes and XML exception reports.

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
   subset-services
   errors
   example
