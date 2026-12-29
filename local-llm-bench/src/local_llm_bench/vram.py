"""GPU VRAM sampler built on nvidia-smi."""

from __future__ import annotations

import shutil
import subprocess
import threading
import time


def nvidia_smi_available() -> bool:
    return shutil.which("nvidia-smi") is not None


class VramSampler:
    """Sample used GPU memory in a background thread; expose the peak in GB."""

    def __init__(self, interval_s: float = 0.25) -> None:
        self.interval_s = interval_s
        self.available = nvidia_smi_available()
        self.peak_mib: float | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _read_mib(self) -> float | None:
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5, check=False,
            )
            values = [float(line.strip()) for line in out.stdout.splitlines() if line.strip()]
            return max(values) if values else None
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    def _loop(self) -> None:
        while not self._stop.is_set():
            mib = self._read_mib()
            if mib is not None:
                self.peak_mib = mib if self.peak_mib is None else max(self.peak_mib, mib)
            self._stop.wait(self.interval_s)

    def start(self) -> None:
        if not self.available:
            return
        mib = self._read_mib()
        if mib is not None:
            self.peak_mib = mib
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=2)
            self._thread = None
        mib = self._read_mib()
        if mib is not None:
            self.peak_mib = mib if self.peak_mib is None else max(self.peak_mib, mib)

    @property
    def peak_gb(self) -> float | None:
        return None if self.peak_mib is None else round(self.peak_mib / 1024.0, 3)
