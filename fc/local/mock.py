import http.server
import json
import time


class Mock(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        stream = data.get("stream", False)
        self.send_response(200)
        self.send_header(
            "Content-Type", "text/event-stream" if stream else "application/json"
        )
        self.end_headers()
        body = dict(
            id="chatcmpl-probe",
            created=int(time.time()),
            model="probe",
            object="chat.completion",
            usage=dict(prompt_tokens=1, completion_tokens=1, total_tokens=2),
            choices=[
                dict(
                    index=0,
                    finish_reason="stop",
                    message=dict(
                        role="assistant",
                        content=(
                            "variant-B"
                            if "variant-B" in str(data["messages"])
                            else "mock-ok"
                        ),
                    ),
                )
            ],
        )
        if stream:
            body["object"] = "chat.completion.chunk"
            choice = body["choices"][0]
            choice["delta"] = choice.pop("message")
            choice["finish_reason"] = None
            self.wfile.write(("data: " + json.dumps(body) + "\n\n").encode())
            choice.update(delta={}, finish_reason="stop")
            self.wfile.write(
                ("data: " + json.dumps(body) + "\n\ndata: [DONE]\n\n").encode()
            )
        else:
            self.wfile.write(json.dumps(body).encode())


http.server.HTTPServer(("", 8888), Mock).serve_forever()
