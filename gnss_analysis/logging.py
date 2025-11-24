from __future__ import annotations

"""Lightweight logging helpers used across the GNSS analysis package."""


class Logger:
    """Simple STDOUT/STDERR logger abstraction."""

    @staticmethod
    def info(msg: str, *args, **kwargs) -> None:
        print(f"[INFO] {msg}")

    @staticmethod
    def warning(msg: str, *args, **kwargs) -> None:
        print(f"[WARNING] {msg}")

    @staticmethod
    def error(msg: str, *args, **kwargs) -> None:
        print(f"[ERROR] {msg}")


Log = Logger

__all__ = ["Logger", "Log"]
