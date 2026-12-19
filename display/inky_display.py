"""Real Pimoroni Inky Impression."""

from PIL import Image

from .idisplay import IDisplay


class InkyDisplay(IDisplay):
    def __init__(self):
        super().__init__()
        try:
            from inky.auto import auto

            self.inky = auto(ask_user=False, verbose=False)
        except (ImportError, RuntimeError) as exc:
            # Raise instead of carrying on with self.inky = None, so the caller finds out
            # straight away rather than crashing later in get_resolution().
            raise RuntimeError(f"Inky not available: {exc}") from exc
        self.inky.set_border(self.inky.WHITE)

    def get_resolution(self):
        return self.inky.resolution

    def upload_image(self, img: Image.Image):
        try:
            # Our colours are exact palette colours: saturation=0 stops any dithering.
            self.inky.set_image(img, saturation=0)
        except TypeError:  # other Inky models don't take a saturation argument
            self.inky.set_image(img)
        self.inky.show()
