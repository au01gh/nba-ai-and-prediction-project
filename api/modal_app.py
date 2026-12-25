"""Deploy with: modal deploy api/modal_app.py"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install_from_requirements("api/requirements.txt")
    .add_local_python_source("main", "agent", "db", "limits", "tools")
    .add_local_file("api/limits.yaml", "/root/limits.yaml")
    # The feature function is shared with training, so it is copied, not rewritten.
    .add_local_file("data/features.py", "/root/features.py")
)
app = modal.App("nba-ai-and-prediction-project", image=image)
# Supabase's publishable key is public by design: the page ships it to every visitor.
SUPABASE_PUBLISHABLE_KEY = "sb_publishable_EsTKy5nidQ3hPEVAMopuTg_HYCKQCz5"  # gitleaks:allow

# Imported here so the memory snapshot holds the loaded libraries and wake-ups skip importing them.
with image.imports():
    from main import app as web_app


# Exactly one container: always warm so no one waits for a cold start (about $11-14 a month of
# Modal's $30 credit, with the us-west multiplier), and never more, so traffic cannot run up a bill.
@app.function(
    secrets=[
        modal.Secret.from_name("secrets"),
        # CLOUDFLARE_API_KEY and CLOUDFLARE_ACCOUNT_ID, for the fallback model below.
        modal.Secret.from_name("cloudflare"),
        # Public values, so they live here and not in the secret.
        modal.Secret.from_dict(
            {
                "SUPABASE_URL": "https://ewwrtxdjhgyblvqocyfw.supabase.co",
                "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": SUPABASE_PUBLISHABLE_KEY,
                # Answers when Groq is rate limited: the same model on Cloudflare's free tier.
                "FALLBACK_MODEL_NAME": "cloudflare/@cf/openai/gpt-oss-120b",
            }
        ),
    ],
    min_containers=1,
    max_containers=1,
    enable_memory_snapshot=True,
    routing_region="us-west",
    # Run next to Supabase (us-west-2). Unpinned, it ran in Singapore: 171 ms per database trip.
    region="us-west",
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label="api")
def api():
    import os

    import sentry_sdk

    # Started here, after the snapshot is restored, so local runs and tests send nothing.
    if os.environ.get("SENTRY_DSN"):
        sentry_sdk.init(
            dsn=os.environ["SENTRY_DSN"],
            traces_sample_rate=0.1,
            # Keep visitors' questions, answers and IP addresses out of Sentry.
            data_collection={
                "user_info": False,
                "http_bodies": [],
                "gen_ai": {"inputs": False, "outputs": False},
                "stack_frame_variables": False,
            },
        )
    return web_app
