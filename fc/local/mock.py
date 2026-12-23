import http.server
import json
import time


class Mock(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        stream = data.get("stream", False)
        if self.path == "/v1/responses":
            if not data.get("input"):
                return self.send_error(400)
            return self.send_responses_api(data, stream)
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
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

    def send_responses_api(self, data, stream):
        self.send_response(200)
        self.send_header(
            "Content-Type", "text/event-stream" if stream else "application/json"
        )
        self.end_headers()
        item = dict(
            id="msg_probe",
            type="message",
            role="assistant",
            status="completed",
            content=[dict(type="output_text", text="mock-ok", annotations=[])],
        )
        body = dict(
            id="resp_probe",
            object="response",
            model=data["model"],
            status="completed",
            created_at=int(time.time()),
            output=[item],
            usage=dict(input_tokens=1, output_tokens=1, total_tokens=2),
        )
        if not stream:
            self.wfile.write(json.dumps(body).encode())
            return
        events = [
            dict(
                type="response.output_text.delta",
                item_id=item["id"],
                content_index=0,
                output_index=0,
                delta="mock-ok",
                logprobs=[],
            ),
            dict(type="response.completed", response=body),
        ]
        for n, event in enumerate(events):
            event["sequence_number"] = n
            self.wfile.write(
                (
                    "event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n"
                ).encode()
            )


http.server.HTTPServer(("", 8888), Mock).serve_forever()
