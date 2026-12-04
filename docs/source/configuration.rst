.. _configuration:

Configuration
=============

Simulated processing time
-------------------------

Each successful subset or average operation pauses for one second by default.
The fixed orchestrate pipeline runs both operations, adding two seconds in total.
Override the delay in a custom configuration file::

    [rookish]
    operation_delay = 1

The value is a finite, nonnegative number of seconds. Fractional seconds are
supported; set it to ``0`` to disable the pause. Direct calls to functions in
``rookish.operators`` default to no pause and accept a ``delay`` keyword argument.

Asynchronous execution
----------------------

Rookish uses PyWPS's detached processing backend by default on macOS/Linux::

    [processing]
    mode = detachprocessing

This setting is loaded automatically by ``rookish start`` and the WSGI app.
It avoids pickling PyWPS process objects with Python's spawn/forkserver
multiprocessing start methods. No custom configuration is needed.

Clients request asynchronous execution with ``storeExecuteResponse=true`` and
``status=true``, then poll the returned ``statusLocation`` until completion.
For rooki, set ``ROOK_MODE=async`` before importing the client, as the demo
notebooks do. Synchronous requests remain supported.

Command-line options
--------------------

You can overwrite the default `PyWPS`_ configuration by using command-line options.
See the Rookish help which options are available:

.. code-block:: console

    $ rookish start --help
    --hostname HOSTNAME        hostname in PyWPS configuration.
    --port PORT                port in PyWPS configuration.

Start service with different hostname and port:

.. code-block:: console

    $ rookish start --hostname localhost --port 5001

Use a custom configuration file
-------------------------------

You can overwrite the default `PyWPS`_ configuration by providing your own
PyWPS configuration file (just modify the options you want to change).
Use one of the existing ``sample-*.cfg`` files as example and copy them to ``etc/custom.cfg``.

For example change the hostname (*demo.org*) and logging level:

.. code-block:: console

    $ cd rookish
    $ vim etc/custom.cfg
    $ cat etc/custom.cfg
    [server]
    url = http://demo.org:5000/wps
    outputurl = http://demo.org:5000/outputs

    [logging]
    level = DEBUG

Start the service with your custom configuration:

.. code-block:: console

    # start the service with this configuration
    $ rookish start -c etc/custom.cfg


.. _PyWPS: http://pywps.org/
