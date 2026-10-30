"""One C8-only low-current LED-on comparison window; not a dark-current test.

Uses the unchanged firmware stream command and shared safe host acquisition.
"""

import argparse
from pathlib import Path

from capture_dark import capture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--led", type=int, choices=(1, 2, 3), required=True)
    parser.add_argument("--seconds", type=int, choices=(2, 60), required=True)
    parser.add_argument("--output-prefix", type=Path, required=True)
    args = parser.parse_args()
    return capture(args.seconds, args.output_prefix, led=args.led)


if __name__ == "__main__":
    raise SystemExit(main())
