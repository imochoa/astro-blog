# Astro dev container.
#
# Deliberately NOT using devcontainer "features" — every tool is installed with
# normal container instructions so the image is portable and buildable with any
# OCI builder (docker or podman).
#
# Use an even-numbered Node release (Astro only supports even Node majors).
# Node stays the runtime for Astro and the scripts; Bun is the package
# manager and script runner.
FROM docker.io/library/node:26-bookworm

ENV DEBIAN_FRONTEND=noninteractive

# OS tooling: Python for pre-commit, Java and Graphviz for local PlantUML
# rendering, and curl for the just installer and pinned PlantUML JAR.
ARG PLANTUML_VERSION=1.2026.6
ARG PLANTUML_SHA256=89948f14c93756c7a3fb7b69078ff37e8489fd79dd430c582b931e2f65358690
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        default-jre-headless \
        git \
        graphviz \
        pipx \
        python3 \
    && mkdir -p /opt/plantuml \
    && curl --proto '=https' --tlsv1.2 -fsSL \
        "https://github.com/plantuml/plantuml/releases/download/v${PLANTUML_VERSION}/plantuml.jar" \
        -o /opt/plantuml/plantuml.jar \
    && echo "${PLANTUML_SHA256}  /opt/plantuml/plantuml.jar" | sha256sum -c - \
    && rm -rf /var/lib/apt/lists/*

ENV PLANTUML_JAR=/opt/plantuml/plantuml.jar

# just — task runner. A pinned release archive checked against its SHA-256,
# not the unpinned install script. Update the version and both sums together
# from the release's SHA256SUMS file.
ARG JUST_VERSION=1.60.0
ARG JUST_SHA256_X86_64=c8f0c3c43a4ad4061857a491dce23427f2828f24cff2ebb6dd8d8024ba79a131
ARG JUST_SHA256_AARCH64=0f87f3faa0b6de4316e75e599543d9011476299702015191ad085870466125ca
RUN arch="$(uname -m)" \
    && case "${arch}" in \
        x86_64) sha="${JUST_SHA256_X86_64}" ;; \
        aarch64) sha="${JUST_SHA256_AARCH64}" ;; \
        *) echo "No pinned just build for ${arch}" >&2; exit 1 ;; \
    esac \
    && curl --proto '=https' --tlsv1.2 -fsSL \
        "https://github.com/casey/just/releases/download/${JUST_VERSION}/just-${JUST_VERSION}-${arch}-unknown-linux-musl.tar.gz" \
        -o /tmp/just.tar.gz \
    && echo "${sha}  /tmp/just.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/just.tar.gz -C /usr/local/bin just \
    && rm /tmp/just.tar.gz \
    && just --version

# pre-commit — installed globally via pipx so it is on PATH for every user.
ENV PIPX_HOME=/opt/pipx \
    PIPX_BIN_DIR=/usr/local/bin
RUN pipx install pre-commit \
    && pre-commit --version

# Bun — package manager and script runner, copied from the official image.
COPY --from=docker.io/oven/bun:1.5.0 /usr/local/bin/bun /usr/local/bin/bun
RUN ln -s bun /usr/local/bin/bunx \
    && bun --version

# Named volumes mounted here by devcontainer.json inherit writable ownership on
# first use. They preserve tool caches and shell history across container rebuilds.
RUN mkdir -p /home/node/.cache /commandhistory \
    && chown -R node:node /home/node/.cache /commandhistory

# Everything below runs as the unprivileged "node" user (uid 1000) that ships
# with the base image. Combined with podman's --userns=keep-id (see
# devcontainer.json) this makes bind-mounted files owned by the host user.
USER node

# Keep Bun's package cache in the named cache volume so it survives rebuilds.
ENV BUN_INSTALL_CACHE_DIR=/home/node/.cache/bun

WORKDIR /workspace
