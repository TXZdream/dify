FROM langgenius/dify-plugin-daemon:0.6.17-local@sha256:3dab8af5bfe6182f7f79b96e7014ba34b0f7814ddc134247b85aa37a7a24d57f AS upstream

# Only target the pinned OpenAI Compatible plugin. Keep Python venv, uv and git.
USER root
RUN apt-mark manual python3.12 python3.12-venv python3-pip tini ca-certificates curl git \
    && DEBIAN_FRONTEND=noninteractive apt-get purge -y --auto-remove \
       ffmpeg build-essential gcc g++ make cmake pkg-config python3.12-dev \
       libcairo2-dev libjpeg-dev libgif-dev \
    && apt-get clean

# Export the runtime alone, excluding removed packages and duplicate ownership layers.
FROM scratch
COPY --from=upstream / /
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    TIKTOKEN_CACHE_DIR=/app/.tiktoken \
    UV_PATH=/usr/local/bin/uv \
    PLATFORM=local \
    GIN_MODE=release \
    HOME=/home/dify
WORKDIR /app
COPY --chmod=755 gate /gate
USER dify
ENTRYPOINT ["/usr/bin/tini", "-g", "--"]
CMD ["/gate"]
