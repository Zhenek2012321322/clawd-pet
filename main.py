"""Main CLI & GUI entry point for Clawd Desktop Pet."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from clawd_pet import config as cfg
from clawd_pet.pet_window import ClawdWindow
from clawd_pet.tray import ClawdTray


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="clawd-pet",
        description="Lightweight interactive pixel-art Clawd desktop pet for Windows.",
    )
    parser.add_argument(
        "--scale",
        choices=list(cfg.SCALE_PRESETS.keys()),
        default=cfg.DEFAULT_SCALE,
        help="Initial pixel scale preset (small, medium, large).",
    )
    parser.add_argument(
        "--no-window-dock",
        action="store_true",
        help="Start with window-edge docking disabled (taskbar only).",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run a quick self-check of rendering, physics, and window creation, then exit.",
    )
    return parser.parse_args(argv)


def run_app(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Clawd Pet")
    app.setQuitOnLastWindowClosed(False)

    window = ClawdWindow(scale_key=args.scale)
    if args.no_window_dock:
        window.set_dock_to_windows(False)

    tray = ClawdTray(window)
    window.quit_requested.connect(app.quit)

    window.show()
    tray.show()

    if args.smoke_test:
        def _finish_smoke() -> None:
            # Exercise key mandatory states quickly to verify zero runtime errors
            ctrl = window.controller
            for test_state in (
                "idle",
                "walk",
                "roam",
                "curious_approach",
                "climb_edge",
                "window_hop",
                "grabbed",
                "falling",
                "parachute",
                "landing",
                "coding",
                "sleep",
                "coffee",
                "terminal",
                "error_fix",
                "bug_hunt",
                "sunglasses",
                "headphones",
                "dance",
                "rain_umbrella",
                "love",
                "angry",
                "confused",
                "shy",
                "excited",
                "yawn",
                "laugh",
                "dizzy",
                "startled",
                "pizza",
                "gaming",
                "reading",
                "juggle",
                "fishing",
                "rocket",
                "mischief_type",
                "mischief_click",
                "mischief_close",
                "hop_react",
                "wave_react",
            ):
                ctrl.state = test_state
                ctrl.state_time = 1.0
                ctrl.state_duration = 4.0
                window._on_tick()
            tray.hide()
            window.close()
            app.quit()

        QTimer.singleShot(350, _finish_smoke)

    exit_code = app.exec()
    tray.hide()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run_app())
