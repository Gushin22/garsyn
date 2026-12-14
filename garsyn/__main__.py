"""python -m garsyn --prompt "..." -i a.jpg -o out.mp4"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from garsyn.minimax import MiniMaxError, generate_video


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m garsyn",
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
    parser.add_argument(
        "--duration",
        type=int,
        default=5,
        help="Video length in seconds, 4-15 (default: 5).",
    )
    parser.add_argument(
        "--resolution",
        default="768P",
        help="Output resolution, e.g. 768P or 2K (default: 768P).",
    )
    parser.add_argument(
        "--ratio",
        default="9:16",
        help="Aspect ratio (default: 9:16).",
    )
    parser.add_argument(
        "--image-role",
        default="reference_image",
        choices=("reference_image", "first_frame", "last_frame"),
        help="Role for attached images (default: reference_image).",
    )
    parser.add_argument(
        "--no-audio",
        action="store_true",
        help="Request a silent video.",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=5.0,
        help="Seconds between status polls (default: 5).",
    )
    parser.add_argument(
        "--poll-timeout",
        type=float,
        default=600.0,
        help="Max seconds to wait for the task (default: 600).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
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


if __name__ == "__main__":
    raise SystemExit(main())
