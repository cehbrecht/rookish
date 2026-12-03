# vim:set ft=dockerfile:
FROM condaforge/miniforge3:26.9.4-2
ARG DEBIAN_FRONTEND=noninteractive
ENV PIP_ROOT_USER_ACTION=ignore
LABEL org.opencontainers.image.authors="Birdhouse"
LABEL org.opencontainers.image.created="2000-01-02T03:04:05Z"
LABEL org.opencontainers.image.description="Rookish WPS"
LABEL org.opencontainers.image.licenses="Apache-2.0"
LABEL org.opencontainers.image.source="https://github.com/cehbrecht/rookish"
LABEL org.opencontainers.image.title="RookishWPS"
LABEL org.opencontainers.image.vendor="Birdhouse"
LABEL org.opencontainers.image.version="0.1.0"

# Set the working directory to /code
WORKDIR /code

# Create conda environment
COPY environment.yml .
RUN conda env create -n Rookish -f environment.yml && \
    conda install --yes -n Rookish gunicorn && \
    conda clean --all --yes

# Add the project conda environment to the path
ENV PATH="/opt/conda/envs/Rookish/bin:$PATH"

# Copy WPS project
COPY . /code

# Install WPS project
RUN pip install . --no-deps

# Start WPS service on port 5000 on 0.0.0.0
EXPOSE 5000

CMD ["gunicorn", "--bind=0.0.0.0:5000", "--workers=1", "--timeout=120", "--access-logfile=-", "--error-logfile=-", "rookish.wsgi:application"]

# docker build -t cehbrecht/rookish .
# docker run -p 5000:5000 cehbrecht/rookish
# http://localhost:5000/wps?request=GetCapabilities&service=WPS
# http://localhost:5000/wps?request=DescribeProcess&service=WPS&identifier=all&version=1.0.0
