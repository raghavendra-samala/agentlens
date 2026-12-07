"""Check the live Compose API, worker and PostgreSQL state after seeding."""

import json
import subprocess
import time
from urllib.request import urlopen


def main():
    with urlopen("http://127.0.0.1:8000/health/ready", timeout=5) as response:
        assert json.load(response) == {"status": "ok"}
    for _ in range(30):
        result = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "web",
                "python",
                "manage.py",
                "shell",
                "-c",
                "from lab.models import Run,Alert; assert Run.objects.filter(status='complete').count() >= 2 and Alert.objects.exists()",
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return
        time.sleep(1)
    raise SystemExit("Seeded evaluations or alert did not complete: " + result.stderr)


if __name__ == "__main__":
    main()
