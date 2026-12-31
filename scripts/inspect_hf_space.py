"""Inspect live Hugging Face Space Gradio API endpoints for ACE-Step."""
from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from gradio_client import Client


def main() -> None:
    load_dotenv()
    space_id = sys.argv[1] if len(sys.argv) > 1 else os.getenv("HF_SPACE_ID", "ACE-Music/Ace-Step-v1.5")
    token = os.getenv("HF_TOKEN") or None
    print(f"Inspecting Space: {space_id}")
    client = Client(space_id, token=token) if token else Client(space_id)
    client.view_api()


if __name__ == "__main__":
    main()
