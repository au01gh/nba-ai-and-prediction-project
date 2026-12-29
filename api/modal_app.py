"""deploy with: modal deploy api/modal_app.py"""

import modal

image = (
    modal.Image.debian_slim(python_version = "3.11")
    .pip_install_from_requirements("api/requirements.txt")
    .add_local_python_source("main", "agent", "db", "limits", "tools")
    .add_local_file("api/limits.yaml", "/root/limits.yaml")
    .add_local_file("data/features.py", "/root/features.py")
)
app = modal.App("nba-ai-and-prediction-project", image = image)
# public by design
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = (
    "sb_publishable_EsTKy5nidQ3hPEVAMopuTg_HYCKQCz5"  # gitleaks:allow
)

# loaded into the memory snapshot
with image.imports():
    from main import app as web_app


# one container, always warm and never more, to cap the cost
@app.function(
    secrets = [
        modal.Secret.from_name("secrets"),
        modal.Secret.from_dict(
            {
                "SUPABASE_URL": "https://ewwrtxdjhgyblvqocyfw.supabase.co",
                "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
                # used when Groq is rate limited
                "FALLBACK_MODEL_NAME": "cloudflare/@cf/openai/gpt-oss-120b",
            }
        ),
    ],
    min_containers = 1,
    max_containers = 1,
    enable_memory_snapshot = True,
    routing_region = "us-west",
    # next to Supabase
    region = "us-west",
)
@modal.concurrent(max_inputs = 20)
@modal.asgi_app(label = "api")
def api():
    import os

    import sentry_sdk

    # started after the snapshot is restored
    if os.environ.get("SENTRY_DSN"):
        sentry_sdk.init(
            dsn = os.environ["SENTRY_DSN"],
            traces_sample_rate = 0.1,
            # keep visitors' questions, answers, and IP addresses out of Sentry
            data_collection = {
                "user_info": False,
                "http_bodies": [],
                "gen_ai": {"inputs": False, "outputs": False},
                "stack_frame_variables": False,
            },
        )
    return web_app
