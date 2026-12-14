"""python -m garsyn <prompt>"""

from __future__ import annotations

import sys

from garsyn.minimax import MiniMaxError, create_response, video_urls


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print("usage: python -m garsyn <prompt>", file=sys.stderr)
        return 2
    prompt = " ".join(args)
    try:
        result = create_response(prompt)
    except MiniMaxError as error:
        print(error, file=sys.stderr)
        return 1

    metadata = result.get("metadata") or {}
    print(f"status: {result.get('status')}")
    task_id = metadata.get("task_id")
    if task_id:
        print(f"task_id: {task_id}")
    urls = video_urls(result)
    if not urls:
        print("no video url in response", file=sys.stderr)
        return 1
    for url in urls:
        print(f"video: {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
