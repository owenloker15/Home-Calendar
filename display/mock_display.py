"""Fake display for testing on a normal computer."""

from pathlib import Path

from PIL import Image

import config

from .idisplay import IDisplay


class MockDisplay(IDisplay):
    def __init__(self, size=(600, 448), path=None, open_viewer=False):
        super().__init__()
        self.size = size
        self.path = Path(path or config.BASE.resolve().parent / "previews" / "live.png")
        self.open_viewer = open_viewer  # img.show() opens a NEW window on every refresh

    def get_resolution(self):
        return self.size

    def upload_image(self, img: Image.Image):
        img.show()
