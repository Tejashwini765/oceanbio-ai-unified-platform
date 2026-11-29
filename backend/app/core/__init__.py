"""Core configuration and system settings for OceanBio platform."""

from .config import settings
from .logging import setup_logger

__all__ = ["settings", "setup_logger"]
