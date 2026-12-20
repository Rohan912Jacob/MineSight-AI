import json
import shutil
import subprocess
import time

from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError


OLLAMA_URL = "http://127.0.0.1:11434/api/tags"


def get_installed_models():
    """Return installed models or None if Ollama is unavailable."""

    try:
        with urlopen(OLLAMA_URL, timeout=2) as response:

            data = json.load(response)

            return [
                model["name"]
                for model in data["models"]
            ]

    except (URLError, TimeoutError, ConnectionError):
        return None


def ensure_ollama_running(model_name, timeout=30):
    """Start Ollama automatically if required."""

    models = get_installed_models()

    if models is None:

        print("Ollama is offline. Starting server...")

        executable = shutil.which("ollama")

        if executable is None:
            raise RuntimeError(
                "Ollama executable could not be found."
            )

        log_path = Path("logs/ollama.log")
        log_path.parent.mkdir(parents=True, exist_ok=True)

        with open(log_path, "a", encoding="utf-8") as log:

            subprocess.Popen(
                [executable, "serve"],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                creationflags=getattr(
                    subprocess,
                    "CREATE_NO_WINDOW",
                    0
                )
            )

        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:

            time.sleep(1)

            models = get_installed_models()

            if models is not None:
                break

        if models is None:
            raise RuntimeError(
                "Ollama failed to start. Check logs/ollama.log"
            )

    print("Ollama server is running.")

    if model_name not in models:
        raise RuntimeError(
            f"Model unavailable. Run: ollama pull {model_name}"
        )

    print(f"Model available: {model_name}")

    return True