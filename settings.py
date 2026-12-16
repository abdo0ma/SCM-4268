import json
from pathlib import Path

CONFIG = json.loads(Path(__file__).with_name("assignment-config.json").read_text())
LIMIT = CONFIG["max_seats_per_booking"]
