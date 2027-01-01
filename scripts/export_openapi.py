"""Export API contracts without opening a database connection."""

import json
from pathlib import Path

from service_monitor.api.app import create_app

if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "frontend" / "openapi.json"
    target.write_text(json.dumps(create_app().openapi(), indent=2) + "\n")
