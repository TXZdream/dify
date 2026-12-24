"""FC HTTP surface for synchronous published-workflow requests only."""
import os
import time

start = time.monotonic()
print("fc_start phase=worker role=runtime", flush=True)
if os.environ.get("DIFY_FC_ROLE") != "runtime" or os.environ.get("MIGRATION_ENABLED") != "false":
    raise RuntimeError("Invalid workflow runtime configuration")

import controllers
import extensions

controllers.__path__.insert(0, "/code/fc_workflow/controllers")
extensions.__path__.insert(0, "/code/fc_workflow/extensions")

from app import flask_app
from flask import request
from werkzeug.wrappers import Response


@flask_app.before_request
def require_blocking():
    if request.path == "/v1/workflows/run":
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get("response_mode") != "blocking":
            return {"message": "Explicit blocking mode required"}, 400


def application(environ, start_response):
    # Restrict the surface before dispatch, including Socket.IO and static files.
    route = (environ.get("REQUEST_METHOD"), environ.get("PATH_INFO"))
    if route not in {("POST", "/v1/workflows/run"), ("GET", "/health")}:
        return Response(status=404)(environ, start_response)
    return flask_app(environ, start_response)


print(f"fc_start phase=app_ready worker_ms={int((time.monotonic()-start)*1000)} role=runtime", flush=True)
