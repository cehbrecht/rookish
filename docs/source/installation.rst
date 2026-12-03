.. _installation:

Installation
============

.. contents::
    :local:
    :depth: 1

Install from GitHub
-------------------

Check out code from the Rookish GitHub repo and start the installation:

.. code-block:: console

    $ git clone https://github.com/cehbrecht/rookish.git
    $ cd rookish

Create Conda environment named `rookish`:

.. code-block:: console

    $ conda env create -f environment.yml
    $ source activate rookish

Install Rookish app:

.. code-block:: console

    $ pip install -e .
    # or
    $ make install

For development you can use this command:

.. code-block:: console

    $ pip install -e .[dev]
    # or
    $ make develop

Start Rookish PyWPS service
---------------------------

After successful installation you can start the service using the ``rookish`` command-line.

.. code-block:: console

    $ rookish --help # show help
    $ rookish start  # start service with default configuration

    # or

    $ rookish start --daemon # start service as daemon
    loading configuration
    forked process id: 42

The deployed WPS service is by default available on:

http://localhost:5000/wps?service=WPS&version=1.0.0&request=GetCapabilities.

.. NOTE:: Remember the process ID (PID) so you can stop the service with ``kill PID``.

You can find which process uses a given port using the following command (here for port 5000):

.. code-block:: console

    $ netstat -nlp | grep :5000

Check the log files for errors:

.. code-block:: console

    $ tail -f pywps.log

... or do it the lazy way
+++++++++++++++++++++++++

You can also use the ``Makefile`` to start and stop the service:

.. code-block:: console

    $ make start
    $ make status
    $ tail -f pywps.log
    $ make stop


Run Rookish as Docker container
-------------------------------

You can also run Rookish as a Docker container.

.. warning::

  TODO: Describe Docker container support.

Use Ansible to deploy Rookish on your System
--------------------------------------------

Use the `Ansible playbook`_ for PyWPS to deploy Rookish on your system.


.. _Ansible playbook: http://ansible-wps-playbook.readthedocs.io/en/latest/index.html
