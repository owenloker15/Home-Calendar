"""Interface every display backend implements."""

from abc import ABC, abstractmethod

from PIL import Image


class IDisplay(ABC):
    @abstractmethod
    def get_resolution(self) -> tuple[int, int]:
        """(width, height) in pixels."""

    @abstractmethod
    def upload_image(self, img: Image.Image) -> None:
        """Show `img` (RGB, exactly get_resolution() in size) on the display."""
