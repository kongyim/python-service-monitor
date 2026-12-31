import json
from time import sleep

import httpx

LAMBDA_URL = "http://127.0.0.1:9000/2015-03-31/functions/function/invocations"

INTERVAL_SECONDS = 15
MAX_INVOCATIONS = 3


def main() -> None:
    with httpx.Client(timeout=60.0) as client:
        for index in range(1, MAX_INVOCATIONS + 1):
            print(f"\nInvocation #{index}")

            response = client.post(
                LAMBDA_URL,
                json={
                    "source": "local.scheduler",
                    "trigger": "scheduled",
                },
            )

            response.raise_for_status()

            result = response.json()

            print(json.dumps(result, indent=2))

            if result.get("status") not in (
                "completed",
                "skipped",
            ):
                raise RuntimeError("Lambda execution failed")

            if index < MAX_INVOCATIONS:
                print(f"Waiting {INTERVAL_SECONDS} seconds...")
                sleep(INTERVAL_SECONDS)

    print("\nAll scheduled invocations completed")


if __name__ == "__main__":
    main()
