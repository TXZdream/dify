FROM langgenius/dify-plugin-daemon:0.6.17-local@sha256:3dab8af5bfe6182f7f79b96e7014ba34b0f7814ddc134247b85aa37a7a24d57f
COPY --chmod=755 gate /gate
# Keep upstream tini -g. Override CMD with the upstream migration command for bootstrap.
CMD ["/gate"]
