"""Windows system tray icon and control menu for Clawd Pet."""

from __future__ import annotations

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import config as cfg
from .pet_window import ClawdWindow
from .sprites import create_tray_icon


class ClawdTray(QSystemTrayIcon):
    """System tray icon with Pause, Size, Window Docking toggle, and Exit."""

    def __init__(self, window: ClawdWindow) -> None:
        super().__init__(create_tray_icon(), window)
        self._window = window
        self.setToolTip("Clawd Pet")

        self._menu = QMenu()
        self._size_actions: dict[str, QAction] = {}
        self._build_menu()
        self.setContextMenu(self._menu)

        # Keep tray checkmarks synchronized if user changes size from RMB menu
        self._window.scale_changed.connect(self._on_scale_changed)
        self.activated.connect(self._on_activated)

    def _build_menu(self) -> None:
        self._pause_action = QAction("Пауза", self._menu)
        self._pause_action.setCheckable(True)
        self._pause_action.setChecked(False)
        self._pause_action.toggled.connect(self._window.set_paused)
        self._menu.addAction(self._pause_action)

        size_menu = self._menu.addMenu("Размер")
        size_group = QActionGroup(size_menu)
        size_group.setExclusive(True)
        for key, preset in cfg.SCALE_PRESETS.items():
            act = QAction(preset.label_ru, size_menu)
            act.setCheckable(True)
            act.setChecked(key == self._window.scale_key)
            act.triggered.connect(lambda _checked, k=key: self._window.set_scale(k))
            size_group.addAction(act)
            size_menu.addAction(act)
            self._size_actions[key] = act

        self._roam_action = QAction("Гулять по всему экрану", self._menu)
        self._roam_action.setCheckable(True)
        self._roam_action.setChecked(True)
        self._roam_action.toggled.connect(self._window.set_free_roam)
        self._menu.addAction(self._roam_action)

        self._dock_action = QAction("Привязка к окнам", self._menu)
        self._dock_action.setCheckable(True)
        self._dock_action.setChecked(True)
        self._dock_action.toggled.connect(self._window.set_dock_to_windows)
        self._menu.addAction(self._dock_action)

        self._menu.addSeparator()

        act_reset = QAction("Вернуть на панель задач", self._menu)
        act_reset.triggered.connect(self._window.reset_to_taskbar)
        self._menu.addAction(act_reset)

        act_quit = QAction("Выход", self._menu)
        act_quit.triggered.connect(self._window.quit_requested.emit)
        self._menu.addAction(act_quit)

    def _on_scale_changed(self, scale_key: str) -> None:
        act = self._size_actions.get(scale_key)
        if act is not None and not act.isChecked():
            act.setChecked(True)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._window.reset_to_taskbar()
