#!/usr/bin/env python3
"""Send line commands to the cc-sensor node over its USB serial console.

usage: serial_cmd.py [--port /dev/ttyACM0] [--reset] [--log] CMD [CMD ...]

Each CMD is one console line, e.g. "info" or "measure 9 29 599 1". Replies
(lines starting with "@ ") are printed as JSON, one per line. --reset pulses
the chip's reset first; --log also prints the firmware's log lines to stderr.
Needs pyserial (present in the ESP-IDF Python environment).
"""
import argparse
import sys
import time

import serial


def read_lines(port, seconds, want_reply):
    """Collect lines for `seconds`, or until one reply arrives if want_reply."""
    deadline = time.time() + seconds
    buf = b""
    out = []
    while time.time() < deadline:
        buf += port.read(4096)
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            text = line.decode("utf-8", "replace").rstrip("\r")
            out.append(text)
            if want_reply and text.startswith("@ "):
                return out
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--log", action="store_true")
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("cmds", nargs="*")
    args = ap.parse_args()

    # On this port RTS high with DTR low resets the chip. The kernel raises
    # both lines on open and pyserial then applies DTR before RTS, so asking
    # for "both low" passes through exactly that state and reboots the node.
    # Lower only RTS at open; DTR is lowered afterwards, when RTS is already low.
    port = serial.Serial()
    port.port = args.port
    port.baudrate = 115200
    port.timeout = 0.2
    port.rts = False
    port.open()
    port.dtr = False

    def show(lines):
        for text in lines:
            if text.startswith("@ "):
                print(text[2:])
            elif args.log:
                print(text, file=sys.stderr)

    if args.reset:
        port.rts = True
        time.sleep(0.1)
        port.rts = False
        show(read_lines(port, 6.0, False))
    else:
        port.reset_input_buffer()

    status = 0
    for cmd in args.cmds:
        port.write(cmd.encode() + b"\n")
        lines = read_lines(port, args.timeout, True)
        show(lines)
        if not any(text.startswith("@ ") for text in lines):
            print(f"no reply to {cmd!r}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
