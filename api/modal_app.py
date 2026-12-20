"""Deploy with: modal deploy api/modal_app.py"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install_from_requirements("api/requirements.txt")
    .add_local_python_source("main", "agent", "db", "tools")
)
app = modal.App("nba-ai-and-prediction-project", image=image)


# One container at most, so traffic on the public URL cannot run up a bill.
@app.function(
    secrets=[modal.Secret.from_name("nba-secrets")],
    max_containers=1,
    routing_region="us-west",
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label="api")
def api():
    from main import app

    return app
