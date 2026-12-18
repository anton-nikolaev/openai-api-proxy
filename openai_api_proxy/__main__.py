"""CLI entry point."""

import argparse
import logging
import sys

from .config import ConfigError, load_config
from .server import make_server


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="OpenAI-compatible model proxy")
    parser.add_argument("--config", required=True, help="path to external YAML configuration")
    parser.add_argument("--check-config", action="store_true", help="validate configuration without binding a port")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    if args.check_config:
        print("configuration ok")
        return 0

    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        server = make_server(config)
    except OSError as exc:
        logging.error("listener_start_failed error_type=%s", type(exc).__name__)
        return 1
    logging.info("listener_started")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())