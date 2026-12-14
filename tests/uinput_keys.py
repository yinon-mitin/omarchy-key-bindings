#!/usr/bin/env python3
"""Press chords on a virtual keyboard (uinput): `uinput_keys.py LEFTMETA+SPACE ESC ...`.
Used only to test the panel end to end on a real session; needs write access to /dev/uinput."""
import fcntl, os, struct, sys, time

KEYS = {"ESC": 1, "ENTER": 28, "SPACE": 57, "LEFTCTRL": 29, "LEFTSHIFT": 42, "LEFTALT": 56, "LEFTMETA": 125,
        "TAB": 15, "GRAVE": 41, "LEFT": 105, "RIGHT": 106, "UP": 103, "DOWN": 108, "BACKSPACE": 14, "DELETE": 111, "DOT": 52, "DND": 591}
for i, ch in enumerate("QWERTYUIOP"): KEYS[ch] = 16 + i
for i, ch in enumerate("ASDFGHJKL"): KEYS[ch] = 30 + i
for i, ch in enumerate("ZXCVBNM"): KEYS[ch] = 44 + i
for i, ch in enumerate("1234567890"): KEYS[ch] = 2 + i
for i in range(1, 11): KEYS["F%d" % i] = 58 + i
UI_SET_EVBIT, UI_SET_KEYBIT, UI_DEV_CREATE, UI_DEV_DESTROY = 0x40045564, 0x40045565, 0x5501, 0x5502

def emit(fd, etype, code, value):
    os.write(fd, struct.pack("llHHi", 0, 0, etype, code, value))

fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
fcntl.ioctl(fd, UI_SET_EVBIT, 1)
for code in KEYS.values():
    fcntl.ioctl(fd, UI_SET_KEYBIT, code)
fcntl.ioctl(fd, UI_SET_EVBIT, 0)
setup = struct.pack("80sHHHHi", b"omarchy-keys-test", 0x03, 0x1234, 0x5678, 1, 0) + b"\0" * (4 * 64 * 4)
os.write(fd, setup)
fcntl.ioctl(fd, UI_DEV_CREATE)
time.sleep(1.0)
for chord in sys.argv[1:]:
    codes = [KEYS[k.upper()] for k in chord.split("+")]
    for c in codes:
        emit(fd, 1, c, 1); emit(fd, 0, 0, 0); time.sleep(0.05)
    time.sleep(0.15)
    for c in reversed(codes):
        emit(fd, 1, c, 0); emit(fd, 0, 0, 0); time.sleep(0.05)
    time.sleep(0.6)
fcntl.ioctl(fd, UI_DEV_DESTROY)
os.close(fd)
