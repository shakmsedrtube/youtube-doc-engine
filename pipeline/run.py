"""Entry point.

    python -m pipeline.run --channel blackfile --step all
    python -m pipeline.run --channel midnight --step script --topic "The Dyatlov Pass incident"

Steps: script, media, voice, render, all
"""

import argparse
import os

from .common import log
from .config import CHANNELS
from .gemini import GeminiError


def main() -> int:
    p = argparse.ArgumentParser(description="youtube-doc-engine pipeline")
    p.add_argument("--channel", required=True, choices=sorted(CHANNELS))
    p.add_argument("--step", default="all", choices=["script", "media", "voice", "render", "all"])
    p.add_argument("--topic", default=os.environ.get("TOPIC", ""))
    args = p.parse_args()

    steps = ["script", "media", "voice", "render"] if args.step == "all" else [args.step]
    try:
        for step in steps:
            if step == "script":
                from . import script
                script.run(args.channel, args.topic)
            elif step == "media":
                from . import media
                media.run(args.channel)
            elif step == "voice":
                from . import voice
                voice.run(args.channel)
            elif step == "render":
                from . import render
                render.run(args.channel)
    except GeminiError as e:
        log(f"ERROR: Gemini: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
