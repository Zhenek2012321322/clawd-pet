"""Lightweight Windows system audio peak monitor (Core Audio API via ctypes).

Reads only the aggregate render output peak meter (`0.0..1.0`) — never records
audio, never touches the microphone, and never inspects external processes.
"""

from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _make_guid(guid_str: str) -> _GUID:
    raw = uuid.UUID(guid_str).bytes_le
    g = _GUID()
    ctypes.memmove(ctypes.byref(g), raw, 16)
    return g


_CLSID_MM_DEVICE_ENUMERATOR = _make_guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
_IID_IMM_DEVICE_ENUMERATOR = _make_guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
_IID_IAUDIO_METER_INFO = _make_guid("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
_CLSCTX_ALL = 23


def _vcall(ptr: ctypes.c_void_p, idx: int, restype: object, *arg_pairs: tuple[object, object]):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p)).contents.value
    fn_addr = ctypes.cast(vtbl, ctypes.POINTER(ctypes.c_void_p))[idx]
    argtypes = [ctypes.c_void_p] + [t for t, _ in arg_pairs]
    args = [ptr] + [v for _, v in arg_pairs]
    fn = ctypes.WINFUNCTYPE(restype, *argtypes)(fn_addr)
    return fn(*args)


class SystemAudioMonitor:
    """Polls default Windows playback peak level to detect music naturally."""

    def __init__(self) -> None:
        self._ole32 = ctypes.windll.ole32
        self._enum_ptr = ctypes.c_void_p()
        self._dev_ptr = ctypes.c_void_p()
        self._meter_ptr = ctypes.c_void_p()
        self._ready = False
        self._retry_timer = 0.0

        # Music detection smoothing (ignores single short notification beeps)
        self._sound_streak = 0.0
        self._silence_streak = 0.0
        self.peak: float = 0.0
        self.is_music_playing: bool = False

        self._init_com()

    def _init_com(self) -> None:
        self._release()
        try:
            # COINIT_APARTMENTTHREADED = 0x2 (safe if Qt already initialized STA)
            self._ole32.CoInitializeEx(None, 2)
            hr = self._ole32.CoCreateInstance(
                ctypes.byref(_CLSID_MM_DEVICE_ENUMERATOR),
                None,
                _CLSCTX_ALL,
                ctypes.byref(_IID_IMM_DEVICE_ENUMERATOR),
                ctypes.byref(self._enum_ptr),
            )
            if hr != 0 or not self._enum_ptr.value:
                return
            # IMMDeviceEnumerator::GetDefaultAudioEndpoint (vtable #4): eRender=0, eConsole=0
            hr = _vcall(
                self._enum_ptr,
                4,
                ctypes.c_long,
                (ctypes.c_int, 0),
                (ctypes.c_int, 0),
                (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(self._dev_ptr)),
            )
            if hr != 0 or not self._dev_ptr.value:
                return
            # IMMDevice::Activate (vtable #3)
            hr = _vcall(
                self._dev_ptr,
                3,
                ctypes.c_long,
                (ctypes.POINTER(_GUID), ctypes.byref(_IID_IAUDIO_METER_INFO)),
                (wintypes.DWORD, _CLSCTX_ALL),
                (ctypes.c_void_p, None),
                (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(self._meter_ptr)),
            )
            if hr == 0 and self._meter_ptr.value:
                self._ready = True
        except Exception:
            self._ready = False
            self._release()

    def _release(self) -> None:
        self._ready = False
        for attr in ("_meter_ptr", "_dev_ptr", "_enum_ptr"):
            ptr = getattr(self, attr, None)
            if ptr is not None and ptr.value:
                try:
                    _vcall(ptr, 2, ctypes.c_ulong)
                except Exception:
                    pass
                ptr.value = None

    def poll(self, dt: float) -> tuple[float, bool]:
        """Sample current audio peak and update sustained music flag."""
        if not self._ready:
            self._retry_timer += dt
            if self._retry_timer >= 5.0:
                self._retry_timer = 0.0
                self._init_com()
            self.peak = 0.0
            self.is_music_playing = False
            return 0.0, False

        peak_val = ctypes.c_float(0.0)
        try:
            # IAudioMeterInformation::GetPeakValue (vtable #3)
            hr = _vcall(
                self._meter_ptr,
                3,
                ctypes.c_long,
                (ctypes.POINTER(ctypes.c_float), ctypes.byref(peak_val)),
            )
            if hr != 0:
                # Default audio device may have changed — re-init lazily
                self._release()
                return 0.0, False
        except Exception:
            self._release()
            return 0.0, False

        p = max(0.0, min(1.0, float(peak_val.value)))
        self.peak = p

        # Require ~1.4s of sustained sound to treat it as music/video (not a notification chime)
        if p >= 0.025:
            self._sound_streak = min(10.0, self._sound_streak + dt)
            self._silence_streak = 0.0
            if self._sound_streak >= 1.4:
                self.is_music_playing = True
        else:
            self._silence_streak = min(10.0, self._silence_streak + dt)
            if self._silence_streak >= 2.2:
                self._sound_streak = 0.0
                self.is_music_playing = False

        return self.peak, self.is_music_playing

    def close(self) -> None:
        self._release()
