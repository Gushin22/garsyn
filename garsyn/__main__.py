"""python -m garsyn  → desktop app
python -m garsyn video ... → CLI generator
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def build_video_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m garsyn video",
        description="Generate MiniMax-H3-uncensored video through XiuAI and save it locally.",
    )
    parser.add_argument(
        "prompt_words",
        nargs="*",
        help="Prompt text. Prefer --prompt when the text has spaces or quotes.",
    )
    parser.add_argument(
        "-p",
        "--prompt",
        help="Prompt text. Overrides positional prompt words when set.",
    )
    parser.add_argument(
        "-i",
        "--image",
        action="append",
        default=[],
        metavar="PATH",
        help="Local image attachment. Repeat for multiple reference images.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="output.mp4",
        help="Local path for the downloaded video (default: output.mp4).",
    )
    parser.add_argument("--duration", type=int, default=5)
    parser.add_argument("--resolution", default="768P")
    parser.add_argument("--ratio", default="9:16")
    parser.add_argument(
        "--image-role",
        default="reference_image",
        choices=("reference_image", "first_frame", "last_frame"),
    )
    parser.add_argument("--no-audio", action="store_true")
    parser.add_argument("--poll-interval", type=float, default=5.0)
    parser.add_argument("--poll-timeout", type=float, default=600.0)
    return parser


def run_video(argv: list[str]) -> int:
    from garsyn.minimax import MiniMaxError, generate_video

    parser = build_video_parser()
    args = parser.parse_args(argv)
    prompt = (args.prompt or " ".join(args.prompt_words)).strip()
    if not prompt:
        parser.print_help(sys.stderr)
        print("\nerror: prompt is required", file=sys.stderr)
        return 2

    images = [Path(path) for path in args.image]
    missing = [str(path) for path in images if not path.expanduser().is_file()]
    if missing:
        print("missing images: " + ", ".join(missing), file=sys.stderr)
        return 2

    try:
        result = generate_video(
            prompt,
            images,
            output=args.output,
            duration=args.duration,
            resolution=args.resolution,
            ratio=args.ratio,
            generate_audio=not args.no_audio,
            image_role=args.image_role,
            poll_interval=args.poll_interval,
            poll_timeout=args.poll_timeout,
        )
    except MiniMaxError as error:
        print(error, file=sys.stderr)
        return 1

    print(f"task_id: {result['task_id']}")
    print(f"status: {result['status']}")
    print(f"output: {result['output']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        from garsyn.desktop import main as desktop_main

        return desktop_main([])

    command = args[0]
    if command in {"desktop", "app", "ui"}:
        from garsyn.desktop import main as desktop_main

        return desktop_main(args[1:])
    if command in {"web", "serve"}:
        from garsyn.web import main as web_main

        return web_main(args[1:])
    if command == "video":
        return run_video(args[1:])
    if command in {"-h", "--help", "help"}:
        print(
            "usage:\n"
            "  python -m garsyn              # one-click desktop app\n"
            "  python -m garsyn desktop      # same\n"
            "  python -m garsyn web          # browser server only\n"
            "  python -m garsyn video -p ..  # CLI generator\n"
        )
        return 0

    # Backward compatible: treat old CLI flags as video mode.
    if args[0].startswith("-") or args[0] not in {"desktop", "web", "video"}:
        return run_video(args)

    print(f"unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
