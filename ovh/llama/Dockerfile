# llama-server en conteneur, piloté par l'orchestrateur (réveil à la demande).
# Image minimale : le binaire llama.cpp (build b9682, avec ses .so) et les modèles GGUF sont montés en lecture seule
# depuis l'hôte (voir docker-compose.yml) ; changer de build = changer le chemin monté, sans reconstruire.
# ubuntu:24.04 (LTS) : binaire vérifié sur OVH le 2026-12-08 (« version: 9682 »), seule libgomp1 manque à l'image nue.
FROM ubuntu:24.04

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

USER ubuntu

ENTRYPOINT ["/llama/llama-server"]
