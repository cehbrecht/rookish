"""Check round robin, Cuckoo forwarding, async status, and output downloads.

Run against an already started Compose demo: python scripts/check-compose.py
"""

from collections import Counter
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from defusedxml import ElementTree


WPS = "{http://www.opengis.net/wps/1.0.0}"
METALINK = "{urn:ietf:params:xml:ns:metalink}"


def fetch(url):
    """Fetch one response with a bounded timeout.

    Parameters
    ----------
    url : str
        URL to fetch from the running demo.

    Returns
    -------
    bytes
        Response body.
    http.client.HTTPMessage
        Response headers.
    """
    with urlopen(url, timeout=30) as response:  # noqa: S310 - user-selected demo URL
        return response.read(), response.headers


def execute(base, collection, identifier="subset"):
    """Execute asynchronously and download status plus every output.

    Parameters
    ----------
    base : str
        Public demo base URL without a trailing slash.
    collection : str
        Dataset identifier used to exercise Cuckoo routing.
    identifier : str, optional
        WPS process identifier, by default ``"subset"``.

    Returns
    -------
    str
        Address of the initial Gunicorn backend selected by nginx.
    str
        Instance identifier owning the job's output files.
    """
    inputs = f"collection={collection}"
    if identifier == "average":
        inputs += ";dims=time"
    if identifier == "orchestrate":
        workflow = {"inputs": {"tas": [collection]}, "steps": {}, "outputs": {}}
        inputs = f"workflow={json.dumps(workflow)}@mimeType=application/json"
    query = urlencode(
        {
            "service": "WPS",
            "version": "1.0.0",
            "request": "Execute",
            "identifier": identifier,
            "DataInputs": inputs,
            "storeExecuteResponse": "true",
            "status": "true",
        }
    )
    body, headers = fetch(f"{base}/wps?{query}")
    document = ElementTree.fromstring(body)
    status_url = document.attrib["statusLocation"]
    if not status_url.startswith(f"{base}/outputs/"):
        raise RuntimeError(f"Status URL is not publicly reachable through nginx: {status_url}")
    deadline = time.monotonic() + 60
    while True:
        body, _ = fetch(status_url)
        document = ElementTree.fromstring(body)
        if document.find(f"{WPS}Status/{WPS}ProcessFailed") is not None:
            raise RuntimeError(body.decode())
        if document.find(f"{WPS}Status/{WPS}ProcessSucceeded") is not None:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Job timed out: {status_url}")
        time.sleep(0.2)
    check_outputs(base, document)
    owner = status_url.removeprefix(f"{base}/outputs/").split("/", 1)[0]
    upstream = headers["X-Rookish-Upstream"]
    print(f"{identifier} {collection}: upstream={upstream}, output owner={owner}")
    return upstream, owner


def check_outputs(base, document):
    """Download all three outputs and the NetCDF referenced by the Metalink.

    Parameters
    ----------
    base : str
        Public demo base URL without a trailing slash.
    document : xml.etree.ElementTree.Element
        Successful WPS ExecuteResponse containing output references.
    """
    references = document.findall(f"{WPS}ProcessOutputs/{WPS}Output/{WPS}Reference")
    if len(references) != 3:
        raise RuntimeError(f"Expected Metalink, provenance and plot: {ElementTree.tostring(document)!r}")
    for reference in references:
        output_url = reference.attrib["href"]
        if not output_url.startswith(f"{base}/outputs/"):
            raise RuntimeError(f"Output URL bypasses nginx: {output_url}")
        output, _ = fetch(output_url)
        if not output:
            raise RuntimeError(f"Empty output: {output_url}")
        if output.lstrip().startswith(b"<?xml") or b"<metalink" in output[:200]:
            metalink = ElementTree.fromstring(output)
            urls = metalink.findall(f".//{METALINK}metaurl")
            if not urls:
                raise RuntimeError("Metalink has no NetCDF references")
            for url in urls:
                if not url.text.startswith(f"{base}/outputs/"):
                    raise RuntimeError(f"NetCDF URL bypasses nginx: {url.text}")
                netcdf, _ = fetch(url.text)
                if not netcdf.startswith((b"CDF", b"\x89HDF")):
                    raise RuntimeError("Output is not a NetCDF file")


def main():
    """Check all workers and dataset routing through the public endpoint."""
    base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000").rstrip("/")
    upstreams = [fetch(f"{base}/wps?service=WPS&request=GetCapabilities")[1]["X-Rookish-Upstream"] for _ in range(3)]
    if len(set(upstreams)) != 3:
        raise RuntimeError(f"Expected round robin over CEDA, DKRZ and IPSL: {upstreams}")
    catalog = json.loads((Path(__file__).resolve().parents[1] / "etc/compose/catalog.json").read_text())
    owners = {}
    for row in catalog["datasets"]:
        owners.setdefault(row["ds_id"], set()).add(row["node"])
    for dataset, nodes in owners.items():
        routed = [execute(base, dataset) for _ in range(3)]
        # Each replica executes locally; nodes without a copy forward to the
        # first replica by node ID. CEDA/DKRZ replicas therefore produce CEDA, DKRZ, CEDA.
        expected = Counter({node: 1 for node in nodes})
        expected[min(nodes)] += len(catalog["nodes"]) - len(nodes)
        if len({upstream for upstream, _ in routed}) != 3 or Counter(owner for _, owner in routed) != expected:
            raise RuntimeError(f"Expected {dataset} execution counts {expected}: {routed}")
    for identifier in ("average", "orchestrate"):
        for dataset, nodes in owners.items():
            _, owner = execute(base, dataset, identifier)
            if owner not in nodes:
                raise RuntimeError(f"Expected {identifier} to execute on one of {sorted(nodes)}")
    print("Compose demo checks passed.")


if __name__ == "__main__":
    main()
