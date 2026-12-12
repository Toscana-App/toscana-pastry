"""Fail when the compose `db` service is reachable beyond the loopback interface.

Reads the normalized output of `docker compose config --format json` (a file
path, or stdin when no path is given) so every port syntax is already expanded.
"""

import json
import sys

DB_SERVICE = "db"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1"})


def violations(config: dict) -> list[str]:
    service = config.get("services", {}).get(DB_SERVICE)
    if service is None:
        return [f"no existe el servicio `{DB_SERVICE}` en el compose"]
    problems = []
    if service.get("network_mode") == "host":
        problems.append(
            f"`{DB_SERVICE}` usa network_mode: host y queda expuesto en todas las interfaces"
        )
    for port in service.get("ports") or []:
        host_ip = port.get("host_ip") or "0.0.0.0"
        if host_ip not in LOOPBACK_HOSTS:
            problems.append(
                f"`{DB_SERVICE}` publica el puerto {port.get('target')} en {host_ip}; "
                "solo se permite 127.0.0.1 o ::1"
            )
    return problems


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8") as handle:
            config = json.load(handle)
    else:
        config = json.load(sys.stdin)
    problems = violations(config)
    for problem in problems:
        print(f"ERROR: {problem}", file=sys.stderr)
    if not problems:
        print(f"OK: `{DB_SERVICE}` solo es alcanzable por loopback")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
