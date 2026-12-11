#!/bin/bash

#
# Copyright (C) 2023 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Terminate on error
set -e

# Prepare variables for later use
images=()
# The image will be pushed to GitHub container registry
repobase="${REPOBASE:-ghcr.io/nethserver}"
# Configure the image name
reponame="parsedmarc"
# Node.js 25+ no longer ships Corepack, install it from npm
# renovate: datasource=npm packageName=corepack
corepack_version=0.36.0

# Create a new empty container image
container=$(buildah from scratch)

# Reuse existing nodebuilder-parsedmarc container, to speed up builds
if ! buildah containers --format "{{.ContainerName}}" | grep -q nodebuilder-parsedmarc; then
    echo "Pulling NodeJS runtime..."
    buildah from --name nodebuilder-parsedmarc -v "${PWD}:/usr/src:Z" docker.io/library/node:26.13.0-slim
    buildah run nodebuilder-parsedmarc sh -c "npm install -g corepack@${corepack_version} && corepack enable"
fi

echo "Build static UI files with node..."
buildah run \
    --workingdir=/usr/src/ui \
    --env="NODE_OPTIONS=--openssl-legacy-provider" \
    nodebuilder-parsedmarc \
    sh -c "yarn install && yarn build"

# Add imageroot directory to the container image
buildah add "${container}" imageroot /imageroot
buildah add "${container}" ui/dist /ui
# Labels:
# - traefik@node:routeadm: routes of Dashboards and Grafana
# - 3 TCP ports: Dashboards, OpenSearch (loopback, helpers), Grafana
# - images: parsedmarc, the bundled OpenSearch, Dashboards and Grafana.
#   Grafana stays on 12.x: 13 no longer bundles the Elasticsearch datasource
#   (see renovate.json)
buildah config --entrypoint=/ \
    --label="org.nethserver.authorizations=traefik@node:routeadm dnshelper@cluster:dnswriter" \
    --label="org.nethserver.tcp-ports-demand=3" \
    --label="org.nethserver.rootfull=0" \
    --label="org.nethserver.min-core=3.20.1" \
    --label="org.nethserver.volumes=opensearch-data opensearch-snapshots" \
    --label="org.nethserver.images=ghcr.io/domainaware/parsedmarc:11.3.0 docker.io/opensearchproject/opensearch:3.10.1 docker.io/opensearchproject/opensearch-dashboards:3.10.0 docker.io/grafana/grafana:12.4.17" \
    "${container}"
# Commit the image
buildah commit "${container}" "${repobase}/${reponame}"

# Append the image URL to the images array
images+=("${repobase}/${reponame}")

#
# NOTICE:
#
# It is possible to build and publish multiple images.
#
# 1. create another buildah container
# 2. add things to it and commit it
# 3. append the image url to the images array
#

#
# Setup CI when pushing to Github. 
# Warning! docker::// protocol expects lowercase letters (,,)
if [[ -n "${CI}" ]]; then
    # Set output value for Github Actions
    printf "images=%s\n" "${images[*],,}" >> "${GITHUB_OUTPUT}"
else
    # Just print info for manual push
    printf "Publish the images with:\n\n"
    for image in "${images[@],,}"; do printf "  buildah push %s docker://%s:%s\n" "${image}" "${image}" "${IMAGETAG:-latest}" ; done
    printf "\n"
fi
