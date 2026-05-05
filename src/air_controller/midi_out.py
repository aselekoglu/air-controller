"""Virtual MIDI output (CoreMIDI via python-rtmidi / mido)."""

from __future__ import annotations

from time import monotonic_ns

import mido


class MidiEmitter:
    """Send CC updates on a virtual output port."""

    def __init__(
        self,
        port_name: str,
        channel: int = 0,
        *,
        min_interval_ms: float = 0.0,
    ) -> None:
        if not 0 <= channel <= 15:
            raise ValueError("MIDI channel must be 0-15")
        self._port = mido.open_output(port_name, virtual=True)
        self._channel = channel
        self._last_value: dict[int, int] = {}
        self._last_send_ns: dict[int, int] = {}
        self._min_interval_ns = int(float(min_interval_ms) * 1e6) if min_interval_ms > 0 else 0

    @property
    def port_name(self) -> str:
        return self._port.name

    def send_cc(
        self,
        control: int,
        value: int,
        min_delta: int = 1,
        *,
        now_ns_val: int | None = None,
    ) -> None:
        value = max(0, min(127, int(value)))
        prev = self._last_value.get(control)
        if prev is not None and abs(prev - value) < min_delta:
            return

        t = now_ns_val if now_ns_val is not None else monotonic_ns()
        if self._min_interval_ns:
            lt = self._last_send_ns.get(control)
            if lt is not None and (t - lt) < self._min_interval_ns:
                return

        self._port.send(
            mido.Message(
                "control_change",
                channel=self._channel,
                control=control,
                value=value,
            )
        )
        self._last_value[control] = value
        self._last_send_ns[control] = t

    def close(self) -> None:
        self._port.close()
