"""Command line for the same Hide and Reveal actions as the window."""

from __future__ import annotations

import argparse
import sys

from stegovault.engine import HideError, RevealError, hide, reveal


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stegovault",
        description="Hide a short message in a picture, or read it back with the password.",
    )
    sub = parser.add_subparsers(dest="command")

    hide_cmd = sub.add_parser("hide", help="Encrypt a message and hide it in a new picture.")
    hide_cmd.add_argument("--cover", required=True, help="Picture that will carry the message.")
    hide_cmd.add_argument("--output", required=True, help="New picture file. The cover is not changed.")
    hide_cmd.add_argument("--message", required=True)
    hide_cmd.add_argument("--password", required=True)
    hide_cmd.add_argument("--format", default="png", help="png, webp, or jpg.")

    reveal_cmd = sub.add_parser("reveal", help="Read the message back from a picture.")
    reveal_cmd.add_argument("--image", required=True)
    reveal_cmd.add_argument("--password", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        from stegovault.gui import run_app

        run_app()
        return 0
    try:
        if args.command == "hide":
            report = hide(args.cover, args.output, args.message, args.password, args.format)
            print(f"Saved {report.output_path}")
            print(
                f"Used {report.bits_used} of {report.bits_available} bits. "
                f"Largest colour change: {report.max_channel_change}."
            )
            if report.lossy:
                print("JPG compression removes the hidden bits. Reveal on this file is expected to fail.")
            return 0
        message = reveal(args.image, args.password)
        print(message)
        return 0
    except (HideError, RevealError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
