import time
from requests import HTTPError
from probe import call, edge, node, run, save, start, sys

prov = "langgenius/openai_api_compatible/openai_api_compatible"
prefix = "/workspaces/current"
models = prefix + "/model-providers/" + prov + "/models"
pr = prefix + "/plugin"
if "install" in sys.argv:
    res = call(pr + "/upload/pkg", files={"pkg": open("openai.difypkg", "rb")})
    install = call(
        pr + "/install/pkg", {"plugin_unique_identifiers": [res["unique_identifier"]]}
    )
    if not install["all_installed"]:
        for _ in range(120):
            task = call(pr + "/tasks/" + install["task_id"])["task"]
            if task["status"] == "success":
                print("Plugin installation completed")
                break
            if task["status"] == "failed":
                raise RuntimeError("Plugin installation failed")
            time.sleep(1)
        else:
            raise TimeoutError("Plugin installation")
responses = "responses" in sys.argv
model_name = "probe-responses" if responses else "probe"
if "bind" in sys.argv:
    creds = dict(
        api_key="mock",
        endpoint_url="http://mock:8888/v1",
        mode="chat",
        context_size="4096",
        max_tokens_to_sample="512",
    )
    if responses:
        creds["api_type"] = "responses"
    try:
        call(
            models + "/credentials",
            dict(model=model_name, model_type="llm", credentials=creds),
        )
    except HTTPError as exc:
        print("Mock binding failed", model_name, exc.response.text[:400])
        raise
if "llm" in sys.argv:
    llm = node(
        "3",
        "llm",
        model=dict(provider=prov, name=model_name, mode="chat", completion_params={}),
        prompt_template=[dict(role="user", text="{{#1.text#}}")],
        context={"enabled": False, "variable_selector": []},
        vision={"enabled": False},
    )
    save(
        [
            start,
            llm,
            node(
                "2",
                "end",
                outputs=[dict(variable="result", value_selector=["3", "text"])],
            ),
        ],
        [edge("1", "3"), edge("3", "2")],
    )
    run()
