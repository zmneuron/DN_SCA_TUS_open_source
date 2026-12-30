FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG NEST_VERSION=3.9.0
ARG NEST_TAG=3.9
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates cmake curl git libboost-dev libgsl-dev \
    libhdf5-dev libltdl-dev libopenmpi-dev libreadline-dev ninja-build \
    openmpi-bin python3.10 python3.10-dev python3-pip \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL "https://github.com/nest/nest-simulator/archive/refs/tags/v${NEST_TAG}.tar.gz" \
    | tar -xz -C /tmp && \
    python3.10 -m pip install --no-cache-dir "Cython==3.0.12" && \
    cmake -S "/tmp/nest-simulator-${NEST_TAG}" -B /tmp/nest-build -G Ninja \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/nest \
      -Dwith-python=ON -Dwith-mpi=ON -Dwith-openmp=ON && \
    cmake --build /tmp/nest-build --parallel && \
    cmake --install /tmp/nest-build && \
    rm -rf "/tmp/nest-simulator-${NEST_TAG}" /tmp/nest-build

ENV PATH=/opt/nest/bin:${PATH} \
    PYTHONPATH=/opt/nest/lib/python3.10/site-packages \
    LD_LIBRARY_PATH=/opt/nest/lib:/opt/nest/lib/nest

WORKDIR /opt/dn-sca-tus
COPY requirements-lock.txt pyproject.toml README.md model_registry.yaml ./
COPY src ./src
COPY models ./models
COPY assets ./assets
COPY legacy_runtime ./legacy_runtime
COPY third_party ./third_party
COPY scripts ./scripts
RUN python3.10 -m pip install --no-cache-dir -r requirements-lock.txt && \
    python3.10 -m pip install --no-cache-dir --upgrade "setuptools==80.9.0" "wheel==0.45.1" && \
    python3.10 -m pip install --no-cache-dir --no-build-isolation --no-deps . && \
    python3.10 -c "import nest; assert nest.__version__ == '${NEST_VERSION}'" && \
    python3.10 scripts/build_nest_module.py && \
    python3.10 -c "from scripts.generate_manifests import generate_asset_manifest; generate_asset_manifest()" && \
    HDF5_USE_FILE_LOCKING=FALSE DNSCA_PACKAGE_ROOT=/opt/dn-sca-tus dnsca doctor

RUN useradd --create-home --uid 10001 dnsca && mkdir -p /runs && chown -R dnsca:dnsca /runs /opt/dn-sca-tus
USER dnsca
ENV HDF5_USE_FILE_LOCKING=FALSE DNSCA_PACKAGE_ROOT=/opt/dn-sca-tus
VOLUME ["/runs"]
ENTRYPOINT ["dnsca"]
