# Rookish + Cuckoo

**One WPS endpoint. Three services. Requests find the data.**

Rookish is a small, runnable demo of dataset-aware routing for climate processing.
Send a request with a catalog dataset ID, and **Cuckoo** finds the service that
holds it. Use familiar Rooki notebooks to subset, average, download a NetCDF
result, and see what happens when routing fails.

Everything runs locally with Docker Compose. Rookish generates synthetic
temperature data, so you can explore the full request flow without downloading
climate datasets.

## What to show

- **Same endpoint, different services:** subset datasets held by CEDA, DKRZ, and IPSL.
- **Routing by dataset:** a request can arrive at any service; Cuckoo forwards it to a dataset owner.
- **A familiar workflow:** submit with Rooki, follow async status, and open the result with xarray.
- **Useful failures:** inspect unknown datasets, incompatible dataset locations, and WPS errors.

## How Cuckoo works

Cuckoo sits in front of each WPS service as WSGI middleware. It inspects dataset
IDs in `subset`, `average`, and `orchestrate` requests and queries a catalog of
which nodes hold them. It prefers local execution and otherwise forwards once
to a node holding all requested datasets. The WPS response passes back unchanged.

```mermaid
flowchart TD
    request["Client: WPS Execute + dataset IDs"] --> cuckoo["Cuckoo middleware"]
    catalog[("Dataset catalog")] -. "Dataset locations" .-> cuckoo
    cuckoo --> route{"Where can this request run?"}
    route -->|Local| local["Local WPS"]
    route -->|Remote: one forwarding hop| remote["Remote Cuckoo + WPS"]
    route -->|Unknown dataset or no common node| error["OWS exception report"]
    local --> response["Client receives response"]
    remote --> response
    error --> response
```

Capabilities and process descriptions stay local. Dataset replicas are supported;
workflows must have a single node holding all their inputs.

## Run the demo

You need Docker Compose and Conda for the notebook environment.

From the repository root, copy the example settings if you do not already have
a `.env` file, then start the services:

```sh
cp .env.example .env
docker compose up --build -d --wait
```

The public WPS endpoint is **http://localhost:8080/wps**. Create the notebook
environment and launch JupyterLab:

```sh
cd notebooks
conda env create -f environment.yml
conda activate rookish-notebooks
jupyter lab
```

### Notebooks + Docker Compose

The notebooks run on your machine. Compose runs nginx and three Rookish services,
each with Cuckoo enabled. They share a catalog and an output volume. nginx sends
WPS requests round robin; Cuckoo handles any forwarding between services.
Status documents and downloads are served directly from the output volume.

```mermaid
flowchart TD
    notebooks["JupyterLab + Rooki notebooks"] <-->|"WPS requests, status, downloads"| nginx
    subgraph compose["Docker Compose"]
        nginx["nginx: localhost:8080"]
        nginx -->|"/wps: round robin"| ceda["CEDA: Cuckoo + Rookish"]
        nginx -->|"/wps: round robin"| dkrz["DKRZ: Cuckoo + Rookish"]
        nginx -->|"/wps: round robin"| ipsl["IPSL: Cuckoo + Rookish"]
        catalog[("Shared catalog.json")] -.-> ceda
        catalog -.-> dkrz
        catalog -.-> ipsl
        ceda -->|Write results| outputs[("Shared output volume")]
        dkrz -->|Write results| outputs
        ipsl -->|Write results| outputs
        outputs -->|"/outputs: status + files"| nginx
    end
```

## Open a notebook

Start with **subset-services** to show the routing, then **errors** to explore
what can go wrong. Each notebook runs from top to bottom.

| Notebook | What it shows |
| --- | --- |
| [subset-services](notebooks/subset-services.ipynb) | Three backends, three dataset owners, and a subset download from each. |
| [errors](notebooks/errors.ipynb) | Cuckoo error reports, WPS validation errors, and failed processes. |
| [subset](notebooks/subset.ipynb) | Select a time range and area from a DKRZ dataset. |
| [average](notebooks/average.ipynb) | Average a CEDA dataset over latitude and longitude. |
| [orchestrate](notebooks/orchestrate.ipynb) | Submit a subset + average workflow for an IPSL dataset. |

The IDs come from the [demo catalog](etc/compose/catalog.json). They model data
placement; the generated source is daily temperature data for 2000, even when
an ID describes monthly climate data. Orchestration runs a fixed subset + average
pipeline. This keeps the demo small and reproducible.

See [notebook setup](notebooks/README.rst) for environment updates and endpoint
settings. For another port, edit both `ROOKISH_PORT` and `ROOKISH_PUBLIC_URL` in
`.env`, and set the notebooks' `ROOK_URL` to the matching WPS endpoint.

## Check or stop the demo

With Rookish installed in your Python environment, check routing, asynchronous
execution, and downloads:

```sh
python scripts/check-compose.py http://localhost:8080
```

From the repository root, view logs or stop the stack:

```sh
docker compose logs -f
docker compose down
```

Outputs survive `down`. Use `docker compose down -v` to also remove demo outputs.

## More details

- [Technical guide](docs/source/technical-guide.rst): process behavior, catalog routing, errors, and deployment configuration.
- [Documentation](https://rookish.readthedocs.io/)
- [Contributing](CONTRIBUTING.rst) · [Issues](https://github.com/cehbrecht/rookish/issues)

Licensed under [Apache 2.0](LICENSE). Built from the
[Birdhouse Cookiecutter template](https://github.com/bird-house/cookiecutter-birdhouse).
