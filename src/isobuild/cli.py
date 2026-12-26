"""Command-line interface for isobuild."""

from __future__ import annotations

import argparse
import json
import sys

from isobuild import __version__
from isobuild.presets import PRESET_INFO, PRESET_NAMES


def parse_resolution(value: str) -> tuple[int, int]:
    try:
        w, h = value.lower().split("x")
        return int(w), int(h)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"resolution must look like 1280x720, got {value!r}") from exc


def unit_float(value: str) -> float:
    v = float(value)
    if not 0.0 <= v <= 1.0:
        raise argparse.ArgumentTypeError(f"expected a value between 0 and 1, got {value!r}")
    return v


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="isobuild",
        description="Procedural isometric architecture, monument and city-block diorama renderer (CPU-only).",
    )
    parser.add_argument("--version", action="version", version=f"isobuild {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    r = sub.add_parser("render", help="render a still (PNG) or animation (GIF/MP4)")
    r.add_argument("-p", "--preset", default="roman-basilica", choices=PRESET_NAMES)
    r.add_argument("-o", "--output", default="diorama.png", help="output path (.png, .gif or .mp4)")
    r.add_argument("-f", "--format", choices=("png", "gif", "mp4"), help="override format from extension")
    r.add_argument("--seed", type=int, default=None)
    r.add_argument("--tod", type=unit_float, default=None,
                   help="time of day 0..1 (0 = midnight, 0.5 = noon; default: preset hero light)")
    r.add_argument("--build-progress", type=unit_float, default=1.0,
                   help="construction progress 0..1 for stills and animation target")
    r.add_argument("--loop", action="store_true", help="reverse construction at the end")
    r.add_argument("--no-build", action="store_true", help="animations: skip the construction phase")
    r.add_argument("--no-sweep", action="store_true", help="animations: keep the lighting fixed")
    r.add_argument("--duration", type=float, default=8.0, help="animation length in seconds")
    r.add_argument("--fps", type=float, default=24.0)
    r.add_argument("--resolution", type=parse_resolution, default=(1280, 720), help="WxH, e.g. 1920x1080")
    r.add_argument("--supersample", type=int, default=None, help="anti-aliasing factor (default 3 for PNG, 2 else)")
    r.add_argument("--progress", action="store_true", help="print frame progress to stderr")
    r.add_argument("--json", action="store_true", help="print a JSON report")

    s = sub.add_parser("sheet", help="render the 6-preset architectural proof sheet")
    s.add_argument("-o", "--output", default="proof-sheet.png")
    s.add_argument("--cell-width", type=int, default=800)
    s.add_argument("--seed", type=int, default=None)
    s.add_argument("--tod", type=unit_float, default=None)

    d = sub.add_parser("demo", help="render the animated demo montage GIF")
    d.add_argument("-o", "--output", default="demo.gif")
    d.add_argument("--width", type=int, default=480)
    d.add_argument("--fps", type=int, default=12)

    st = sub.add_parser("studio", help="launch the local dark-mode Web UI")
    st.add_argument("--host", default="127.0.0.1")
    st.add_argument("--port", type=int, default=8765)
    st.add_argument("--open", action="store_true", help="open the browser automatically")

    sub.add_parser("list", help="list presets")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "render":
            from isobuild.export import render_to_file

            w, h = args.resolution

            def on_frame(i: int, n: int) -> None:
                if args.progress:
                    print(f"\rframe {i}/{n}", end="", file=sys.stderr, flush=True)

            report = render_to_file(
                args.output, args.preset, fmt=args.format, width=w, height=h, duration=args.duration,
                fps=args.fps, seed=args.seed, tod=args.tod, progress=args.build_progress,
                loop=args.loop, build=not args.no_build, sweep=not args.no_sweep, supersample=args.supersample,
                on_frame=on_frame,
            )
            if args.progress:
                print(file=sys.stderr)
            if args.json:
                print(json.dumps(report, indent=2))
            else:
                print(f"wrote {report['output']} ({report['format']}, {report['resolution']}, "
                      f"{report['frames']} frame(s), {report['seconds']} s)")
        elif args.command == "sheet":
            from isobuild.sheet import build_proof_sheet

            out = build_proof_sheet(args.output, cell_width=args.cell_width, seed=args.seed, tod=args.tod)
            print(f"wrote {out}")
        elif args.command == "demo":
            from isobuild.sheet import build_demo_gif

            out = build_demo_gif(args.output, width=args.width, fps=args.fps)
            print(f"wrote {out}")
        elif args.command == "studio":
            from isobuild.studio import serve

            serve(args.host, args.port, open_browser=args.open)
        elif args.command == "list":
            for name in PRESET_NAMES:
                info = PRESET_INFO[name]
                print(f"{name:<18} {info['title']} — {info['subtitle']}")
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"isobuild: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
