import base64
import json
import os
import sys
import time

import requests as r

url = "http://127.0.0.1:18761"
c = r.Session()
c.trust_env = False
c.headers.update({"Origin": url, "Referer": url + "/"})


def call(path, body=None, **kw):
    res = c.request(
        "POST" if body is not None or kw else "GET",
        url + "/console/api" + path,
        json=body,
        timeout=24,
        **kw,
    )
    res.raise_for_status()
    return res.json()


creds = dict(email="probe@example.com", password="Aa1" + open("pass").read().strip())
if call("/setup")["step"] != "finished":
    print(call("/setup", dict(**creds, name="Probe", language="en-US")))

creds["password"] = base64.b64encode(creds["password"].encode()).decode()
if not os.path.isfile("cookies"):
    print(list(call("/login", creds)))
    json.dump(c.cookies.get_dict(), open("cookies", "w"))
c.cookies.clear()
c.cookies.update(json.load(open("cookies")))
c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token", "")
if not os.path.isfile("appid"):
    app = call(
        "/apps",
        dict(
            name="FC probe",
            mode="workflow",
            icon_type="emoji",
            icon="A",
            icon_background="#ffffff",
        ),
    )
    open("appid", "w").write(app["id"])
p = "/apps/" + open("appid").read()
w = p + "/workflows"


def save(nodes, edges):
    print(
        call(
            w + "/draft",
            dict(
                graph=dict(nodes=nodes, edges=edges),
                features={},
                force=True,
                hash=None if "init" in sys.argv else call(w + "/draft").get("hash"),
            ),
        )
    )
    print(list(call(w + "/publish", {})))


def node(id, kind, **kw):
    return dict(
        id=id,
        type="custom",
        position=dict(x=int(id) * 350, y=100),
        data=dict(type=kind, title=kind, desc="", **kw),
    )


def edge(a, b):
    return dict(
        id=a + "-" + b, source=a, target=b, sourceHandle="source", targetHandle="target"
    )


start = node(
    "1",
    "start",
    variables=[
        dict(
            type="text-input",
            variable="text",
            label="text",
            required=True,
            max_length=100,
        )
    ],
)
if __name__ == "__main__" and "init" in sys.argv:
    save(
        [
            start,
            node(
                "2",
                "end",
                outputs=[dict(variable="result", value_selector=["1", "text"])],
            ),
        ],
        [edge("1", "2")],
    )
if not os.path.isfile("key"):
    open("key", "w").write(call(p + "/api-keys", {})["token"])


def run(mode="blocking"):
    t = time.time()
    if mode == "draft":
        resp = c.post(
            url + "/console/api" + w + "/draft/run",
            json={"inputs": {"text": "probe"}},
            stream=True,
            timeout=12,
        )
    else:
        resp = c.post(
            url + "/v1/workflows/run",
            headers={"Authorization": "Bearer " + open("key").read()},
            json=dict(inputs={"text": "probe"}, user="test", response_mode=mode),
            stream=True,
            timeout=40,
        )
    print(mode, resp.status_code, round(time.time() - t, 2))
    resp.raise_for_status()
    if mode == "blocking":
        data = resp.json()["data"]
        print(data["status"], data["outputs"])
        assert data["status"] == "succeeded"
        return
    try:
        for l in resp.iter_lines(chunk_size=1):
            if l.startswith(b"data: "):
                j = json.loads(l[6:])
                print(
                    j.get("event"),
                    j.get("data", {}).get("status"),
                    j.get("message", "")[:100],
                )
                if j.get("event") in ("workflow_finished", "error"):
                    assert j.get("data", {}).get("status") == "succeeded"
                    return
            if time.time() - t > 12:
                break
    finally:
        resp.close()
    raise RuntimeError("no completion")


if __name__ == "__main__":
    run("draft" if "draft" in sys.argv else "blocking")
