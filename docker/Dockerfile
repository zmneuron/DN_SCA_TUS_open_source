FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG NEST_VERSION=3.9.0
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates cmake curl git libboost-dev libgsl-dev \
    libhdf5-dev libltdl-dev libopenmpi-dev libreadline-dev ninja-build \
    openmpi-bin python3.10 python3.10-dev python3-pip \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL "https://github.com/nest/nest-simulator/archive/refs/tags/v${NEST_VERSION}.tar.gz" \
    | tar -xz -C /tmp && \
    cmake -S "/tmp/nest-simulator-${NEST_VERSION}" -B /tmp/nest-build -G Ninja \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/nest \
      -Dwith-python=ON -Dwith-mpi=ON -Dwith-openmp=ON && \
    cmake --build /tmp/nest-build --parallel && \
    cmake --install /tmp/nest-build && \
    rm -rf "/tmp/nest-simulator-${NEST_VERSION}" /tmp/nest-build

ENV PATH=/opt/nest/bin:${PATH} \
    PYTHONPATH=/opt/nest/lib/python3.10/site-packages \
    LD_LIBRARY_PATH=/opt/nest/lib:/opt/nest/lib/nest

WORKDIR /opt/dn-sca-tus
COPY requirements-lock.txt pyproject.toml README.md ./
COPY src ./src
COPY models ./models
COPY assets ./assets
COPY legacy_runtime ./legacy_runtime
COPY third_party ./third_party
COPY scripts ./scripts
RUN python3.10 -m pip install --no-cache-dir -r requirements-lock.txt && \
    python3.10 -m pip install --no-cache-dir --no-deps . && \
    python3.10 -c "import nest; assert nest.__version__ == '${NEST_VERSION}'" && \
    python3.10 scripts/build_nest_module.py && \
    HDF5_USE_FILE_LOCKING=FALSE DNSCA_PACKAGE_ROOT=/opt/dn-sca-tus dnsca doctor

RUN useradd --create-home --uid 10001 dnsca && mkdir -p /runs && chown -R dnsca:dnsca /runs /opt/dn-sca-tus
USER dnsca
ENV HDF5_USE_FILE_LOCKING=FALSE DNSCA_PACKAGE_ROOT=/opt/dn-sca-tus
VOLUME ["/runs"]
ENTRYPOINT ["dnsca"]
