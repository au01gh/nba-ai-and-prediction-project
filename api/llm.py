import os

import litellm
from dotenv import load_dotenv

load_dotenv()


def ask(messages):
    """Yield the reply as text chunks."""
    stream = litellm.completion(
        model=os.environ["MODEL_NAME"], messages=messages, stream=True, timeout=60
    )
    for chunk in stream:
        if text := chunk.choices[0].delta.content:
            yield text
