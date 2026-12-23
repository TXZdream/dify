FROM langgenius/dify-plugin-daemon:0.6.17-local@sha256:3dab8af5bfe6182f7f79b96e7014ba34b0f7814ddc134247b85aa37a7a24d57f AS upstream

# Copy the final filesystem once: upstream's recursive chown duplicates the binaries.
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
