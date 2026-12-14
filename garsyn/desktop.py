"""One-click desktop app: starts the UI and opens a native window."""

from __future__ import annotations

import argparse
import sys
import traceback
import webbrowser

from garsyn.config import apply_saved_key, key_ready
from garsyn.web import start_background_server


def open_window(url: str, title: str = "garsyn · MiniMax H3") -> None:
    try:
        import webview
    except Exception:
        webbrowser.open(url)
        print(f"Opened browser at {url}")
        print("Press Ctrl+C to quit.")
        try:
            while True:
                import time

                time.sleep(1)
        except KeyboardInterrupt:
            return
        return

    window = webview.create_window(
        title,
        url=url,
        width=1080,
        height=860,
        min_size=(720, 640),
    )
    webview.start(window)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Launch the garsyn desktop app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0, help="0 picks a free port")
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Force system browser instead of a native window",
    )
    args = parser.parse_args(argv)

    apply_saved_key()
    port = None if args.port in (0, None) else args.port
    try:
        url, chosen = start_background_server(host=args.host, port=port)
    except Exception as error:  # noqa: BLE001
        print(f"failed to start app: {error}", file=sys.stderr)
        traceback.print_exc()
        return 1

    print(f"garsyn ready → {url}")
    print(f"XIUAI_API_KEY → {'set' if key_ready() else 'set it inside the app'}")

    if args.browser:
        webbrowser.open(url)
        print("Press Ctrl+C to quit.")
        try:
            while True:
                import time

                time.sleep(1)
        except KeyboardInterrupt:
            return 0
        return 0

    open_window(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
