"""Read mapped SDL gamepads without taking input away from a running game."""

import ctypes as c
import time


class Gamepad:
    def __init__(self):
        s = self.s = c.CDLL("libSDL2-2.0.so.0")
        s.SDL_GameControllerOpen.restype = c.c_void_p
        for name in ("GetButton", "GetAxis"):
            getattr(s, "SDL_GameController" + name).argtypes = [c.c_void_p, c.c_int]
        s.SDL_GameControllerGetAxis.restype = c.c_int16
        s.SDL_GameControllerClose.argtypes = [c.c_void_p]
        s.SDL_GameControllerGetAttached.argtypes = [c.c_void_p]
        if s.SDL_InitSubSystem(0x2000):
            raise OSError("SDL gamepads unavailable")
        s.SDL_GameControllerEventState(0)
        s.SDL_JoystickEventState(0)
        self.handle = None
        self.last = None
        self.retry = self.repeat = 0

    def read(self, active):
        s = self.s
        now = time.monotonic()
        if not self.handle and now < self.retry:
            return
        s.SDL_PumpEvents()
        if self.handle and not s.SDL_GameControllerGetAttached(self.handle):
            s.SDL_GameControllerClose(self.handle)
            self.handle = None
        if not self.handle:
            self.retry = now + 1
            for i in range(s.SDL_NumJoysticks()):
                if s.SDL_IsGameController(i):
                    self.handle = s.SDL_GameControllerOpen(i)
                    if self.handle:
                        break
            if not self.handle:
                return
        s.SDL_GameControllerUpdate()
        actions = {
            0: "accept",
            1: "back",
            2: "favorite",
            3: "options",
            6: "menu",
            9: "up",
            10: "down",
            11: "up",
            12: "down",
            13: "left",
            14: "right",
        }
        key = next(
            (
                v
                for i, v in actions.items()
                if s.SDL_GameControllerGetButton(self.handle, i)
            ),
            None,
        )
        if not key:
            for i, pair in enumerate([("left", "right"), ("up", "down")]):
                axis = s.SDL_GameControllerGetAxis(self.handle, i)
                if abs(axis) > 19000:
                    key = pair[int(axis > 0)]
                    break
        if key != self.last:
            self.last = key
            self.repeat = now + 0.38
        elif key in ("left", "right", "up", "down") and now >= self.repeat:
            self.repeat = now + 0.15
        else:
            return
        if active:
            return key
