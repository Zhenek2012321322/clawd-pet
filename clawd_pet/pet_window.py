"""Transparent frameless always-on-top Qt window with pixel-accurate click-through."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QCursor, QMouseEvent, QPainter
from PySide6.QtWidgets import QMenu, QWidget

from . import config as cfg
from .pixel_canvas import PixelCanvas
from .sprites import render_clawd
from .state_machine import PetController


WM_NCHITTEST = 0x0084
HTTRANSPARENT = -1
HTCLIENT = 1


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


def _signed_loword(val: int) -> int:
    v = val & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


def _signed_hiword(val: int) -> int:
    v = (val >> 16) & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


class ClawdWindow(QWidget):
    """Frameless, transparent, click-through desktop window hosting Clawd."""

    scale_changed = Signal(str)
    quit_requested = Signal()

    def __init__(self, scale_key: str = cfg.DEFAULT_SCALE) -> None:
        super().__init__(None)

        self._scale_key = scale_key if scale_key in cfg.SCALE_PRESETS else cfg.DEFAULT_SCALE
        preset = cfg.SCALE_PRESETS[self._scale_key]

        # Frameless, always-on-top, hidden from taskbar & Alt+Tab
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)

        self.canvas = PixelCanvas(cfg.CANVAS_W, cfg.CANVAS_H)
        self.controller = PetController(pixel_size=preset.pixel_size)

        self.setFixedSize(preset.window_width, preset.window_height)

        # Mouse interaction bookkeeping
        self._lmb_down = False
        self._is_dragging = False
        self._press_global = QPointF()
        self._grab_offset_x = 0.0
        self._grab_offset_y = 0.0
        self._last_hover_pos: QPointF | None = None

        # Pending single-click timer so double-clicks don't fire both reactions
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(210)
        self._click_timer.timeout.connect(self._fire_single_click)

        # Render initial frame & position window
        render_clawd(self.canvas, self.controller.snapshot())
        self._sync_window_position()

        # Main 30 FPS simulation + paint loop
        self._loop_timer = QTimer(self)
        self._loop_timer.setInterval(cfg.FRAME_MS)
        self._loop_timer.timeout.connect(self._on_tick)
        self._loop_timer.start()

    @property
    def scale_key(self) -> str:
        return self._scale_key

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        try:
            self.controller.own_hwnd = int(self.winId())
        except Exception:
            self.controller.own_hwnd = 0

    def set_scale(self, scale_key: str) -> None:
        if scale_key not in cfg.SCALE_PRESETS or scale_key == self._scale_key:
            return
        self._scale_key = scale_key
        preset = cfg.SCALE_PRESETS[scale_key]
        self.controller.set_pixel_size(preset.pixel_size)
        self.setFixedSize(preset.window_width, preset.window_height)
        self._sync_window_position()
        self.update()
        self.scale_changed.emit(scale_key)

    def set_paused(self, paused: bool) -> None:
        self.controller.set_paused(paused)

    def set_dock_to_windows(self, enabled: bool) -> None:
        self.controller.set_dock_to_windows(enabled)

    def set_free_roam(self, enabled: bool) -> None:
        self.controller.set_free_roam(enabled)

    def set_allow_typing(self, enabled: bool) -> None:
        self.controller.set_allow_typing(enabled)

    def set_allow_clicking(self, enabled: bool) -> None:
        self.controller.set_allow_clicking(enabled)

    def set_allow_close_windows(self, enabled: bool) -> None:
        self.controller.set_allow_close_windows(enabled)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.controller.shutdown()
        super().closeEvent(event)

    def reset_to_taskbar(self) -> None:
        self.controller.reset_to_taskbar()
        self._sync_window_position()
        self.update()

    def _sync_window_position(self) -> None:
        wx, wy = self.controller.window_top_left()
        if self.x() != wx or self.y() != wy:
            self.move(wx, wy)

    def _on_tick(self) -> None:
        dt = cfg.FRAME_MS / 1000.0
        self.controller.tick(dt)
        render_clawd(self.canvas, self.controller.snapshot())
        self._sync_window_position()
        self.update()

    # --- Crisp Nearest-Neighbor Painting ---
    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        scaled = self.canvas.scaled_image(self.controller.pixel_size)
        painter.drawImage(0, 0, scaled)
        painter.end()

    # --- Pixel-Accurate Click-Through on Windows ---
    def nativeEvent(self, eventType, message):  # type: ignore[override]
        try:
            if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = _MSG.from_address(int(message))
                if msg.message == WM_NCHITTEST:
                    if self._is_dragging or self._lmb_down:
                        return True, HTCLIENT
                    sx = _signed_loword(msg.lParam)
                    sy = _signed_hiword(msg.lParam)
                    # Convert physical screen coords to Qt logical widget coords
                    dpr = self.devicePixelRatioF() or 1.0
                    local = self.mapFromGlobal(QPoint(int(sx / dpr), int(sy / dpr)))
                    lx = local.x() // self.controller.pixel_size
                    ly = local.y() // self.controller.pixel_size
                    if self.canvas.is_opaque_at(lx, ly, radius=1):
                        return True, HTCLIENT
                    return True, HTTRANSPARENT
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

    # --- Mouse Interactions ---
    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._last_hover_pos = None
        self.controller.on_hover_enter()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._last_hover_pos = None
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._lmb_down = True
            self._is_dragging = False
            self._press_global = event.globalPosition()
            self._grab_offset_x = self.controller.center_x - self._press_global.x()
            self._grab_offset_y = self.controller.feet_y - self._press_global.y()
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        gpos = event.globalPosition()
        if self._lmb_down:
            dist = (gpos - self._press_global).manhattanLength()
            if not self._is_dragging and dist >= cfg.DRAG_THRESHOLD_PX:
                self._is_dragging = True
                self._click_timer.stop()
                self.controller.on_grab_start()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._is_dragging:
                new_cx = gpos.x() + self._grab_offset_x
                new_fy = gpos.y() + self._grab_offset_y
                self.controller.on_grab_move(new_cx, new_fy, cfg.FRAME_MS / 1000.0)
                self._sync_window_position()
            event.accept()
            return

        # Hover petting detection
        if self._last_hover_pos is not None:
            delta = (gpos - self._last_hover_pos).manhattanLength()
            if delta > 0:
                self.controller.on_pet_hover(delta)
        self._last_hover_pos = gpos
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._lmb_down:
            self._lmb_down = False
            if self._is_dragging:
                self._is_dragging = False
                self.unsetCursor()
                self.controller.on_grab_release()
            else:
                # Delay single-click briefly to distinguish from double-click
                if not self._click_timer.isActive():
                    self._click_timer.start()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._click_timer.stop()
            self._lmb_down = False
            self._is_dragging = False
            self.controller.on_double_click()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def _fire_single_click(self) -> None:
        if not self._is_dragging:
            self.controller.on_single_click()

    # --- Quick Right-Click Mini Menu ---
    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #1f1c1a;
                color: #fff3e0;
                border: 1px solid #ff926a;
                padding: 4px;
                font-family: "Segoe UI", sans-serif;
                font-size: 9pt;
            }
            QMenu::item {
                padding: 5px 18px 5px 14px;
                border-radius: 3px;
            }
            QMenu::item:selected {
                background-color: #eb724a;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background: #3d3430;
                margin: 4px 8px;
            }
            """
        )

        act_code = menu.addAction("Кодить за ноутом")
        act_code.triggered.connect(lambda: self.controller.trigger_scene("coding"))

        act_coffee = menu.addAction("Выпить кофе")
        act_coffee.triggered.connect(lambda: self.controller.trigger_scene("coffee"))

        act_sleep = menu.addAction("Поспать (Zzz)")
        act_sleep.triggered.connect(lambda: self.controller.trigger_scene("sleep"))

        act_glasses = menu.addAction("Надеть очки")
        act_glasses.triggered.connect(lambda: self.controller.trigger_scene("sunglasses"))

        actions_menu = menu.addMenu("Чем заняться")
        for label, key in (
            ("Съесть пиццу", "pizza"),
            ("Поиграть на геймпаде", "gaming"),
            ("Почитать доку (идея!)", "reading"),
            ("Пожонглировать", "juggle"),
            ("Порыбачить", "fishing"),
            ("Взлететь на ракете", "rocket"),
            ("Прыгнуть с парашютом", "parachute_drop"),
            ("Прогуляться по экрану", "roam"),
            ("Слушать музыку", "headphones"),
            ("Станцевать с конфетти", "dance"),
            ("Зонтик под дождём", "rain_umbrella"),
            ("Охота на жука", "bug_hunt"),
            ("Ошибка -> фикс", "error_fix"),
            ("Терминал >_", "terminal"),
        ):
            act_item = actions_menu.addAction(label)
            act_item.triggered.connect(lambda _checked=False, k=key: self.controller.trigger_scene(k))

        emotions_menu = menu.addMenu("Эмоции")
        for label, key in (
            ("Влюблённый", "love"),
            ("В восторге", "excited"),
            ("Смеётся", "laugh"),
            ("Стесняется", "shy"),
            ("Озадаченный (?)", "confused"),
            ("Сердитый", "angry"),
            ("Зевает", "yawn"),
            ("Головокружение", "dizzy"),
            ("Испугался (!)", "startled"),
        ):
            act_em = emotions_menu.addAction(label)
            act_em.triggered.connect(lambda _checked=False, k=key: self.controller.trigger_scene(k))

        act_random = menu.addAction("Случайная сценка")
        act_random.triggered.connect(self.controller.trigger_random_scene)

        menu.addSeparator()

        size_menu = menu.addMenu("Размер")
        size_group = QActionGroup(size_menu)
        size_group.setExclusive(True)
        for key, preset in cfg.SCALE_PRESETS.items():
            act = QAction(preset.label_ru, size_menu)
            act.setCheckable(True)
            act.setChecked(key == self._scale_key)
            act.triggered.connect(lambda checked, k=key: self.set_scale(k))
            size_group.addAction(act)
            size_menu.addAction(act)

        menu.addSeparator()

        act_quit = menu.addAction("Выход")
        act_quit.triggered.connect(self.quit_requested.emit)

        menu.exec(global_pos if not global_pos.isNull() else QCursor.pos())
