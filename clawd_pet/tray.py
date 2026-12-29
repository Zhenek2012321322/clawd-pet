"""Windows system tray icon and control menu for Clawd Pet."""

from __future__ import annotations

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QMessageBox, QSystemTrayIcon

from . import config as cfg
from .pet_window import ClawdWindow
from .sprites import create_tray_icon


class ClawdTray(QSystemTrayIcon):
    """System tray icon with Pause, Size, Roaming, Docking, Opt-In Chaos, and Exit."""

    def __init__(self, window: ClawdWindow) -> None:
        super().__init__(create_tray_icon(), window)
        self._window = window
        self.setToolTip("Clawd Pet")

        self._menu = QMenu()
        self._size_actions: dict[str, QAction] = {}
        self._build_menu()
        self.setContextMenu(self._menu)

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

        # Opt-in experimental dangerous mischief submenu (STRICTLY OFF by default)
        danger_menu = self._menu.addMenu("Шалости (опасно)")

        self._type_action = QAction("Печатать в полях ввода (опасно)", danger_menu)
        self._type_action.setCheckable(True)
        self._type_action.setChecked(False)
        self._type_action.triggered.connect(self._on_toggle_typing)
        danger_menu.addAction(self._type_action)

        self._click_action = QAction("Нажимать на кнопки (опасно)", danger_menu)
        self._click_action.setCheckable(True)
        self._click_action.setChecked(False)
        self._click_action.triggered.connect(self._on_toggle_clicking)
        danger_menu.addAction(self._click_action)

        self._close_action = QAction("Закрывать окна (опасно)", danger_menu)
        self._close_action.setCheckable(True)
        self._close_action.setChecked(False)
        self._close_action.triggered.connect(self._on_toggle_close_windows)
        danger_menu.addAction(self._close_action)

        self._menu.addSeparator()

        act_reset = QAction("Вернуть на панель задач", self._menu)
        act_reset.triggered.connect(self._window.reset_to_taskbar)
        self._menu.addAction(act_reset)

        act_quit = QAction("Выход", self._menu)
        act_quit.triggered.connect(self._window.quit_requested.emit)
        self._menu.addAction(act_quit)

    def _confirm_dangerous(self, title: str, body: str) -> bool:
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(body)
        btn_ok = box.addButton("Включить", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec()
        return box.clickedButton() == btn_ok

    def _on_toggle_typing(self, checked: bool) -> None:
        if checked:
            ok = self._confirm_dangerous(
                "Опасная настройка: ввод текста",
                "Clawd сможет иногда (не всегда) впечатывать короткие шуточные фразы "
                "(например, ':3' или '>_ hi') в активные поля ввода, если стоит рядом.\n\n"
                "Он никогда не нажимает Enter или горячие клавиши, но всё равно может "
                "дописать текст в документ или код. Включить?",
            )
            if not ok:
                self._type_action.setChecked(False)
                self._window.set_allow_typing(False)
                return
        self._window.set_allow_typing(checked)

    def _on_toggle_clicking(self, checked: bool) -> None:
        if checked:
            ok = self._confirm_dangerous(
                "Опасная настройка: нажатия на кнопки",
                "Clawd сможет иногда (не всегда) нажимать левой кнопкой мыши на кнопки "
                "в активном окне рядом с собой (зона закрытия окна [X] исключена).\n\n"
                "Это может случайно нажать элемент интерфейса в ваших программах. Включить?",
            )
            if not ok:
                self._click_action.setChecked(False)
                self._window.set_allow_clicking(False)
                return
        self._window.set_allow_clicking(checked)

    def _on_toggle_close_windows(self, checked: bool) -> None:
        if checked:
            ok = self._confirm_dangerous(
                "Опасная настройка: закрытие окон",
                "Clawd сможет иногда (редко и не всегда) подбегать к крестику [X] "
                "открытых окон и вежливо закрывать их через WM_CLOSE (как обычное нажатие [X]).\n\n"
                "Программы с несохранёнными данными обычно спросят о сохранении, но окна "
                "браузера или проводника могут закрыться сразу. Включить?",
            )
            if not ok:
                self._close_action.setChecked(False)
                self._window.set_allow_close_windows(False)
                return
        self._window.set_allow_close_windows(checked)

    def _on_scale_changed(self, scale_key: str) -> None:
        act = self._size_actions.get(scale_key)
        if act is not None and not act.isChecked():
            act.setChecked(True)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._window.reset_to_taskbar()
