"""Small InvokeAI host double for running the pack without loading ML dependencies."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from pydantic import BaseModel, Field


class ImageField(BaseModel):
    image_name: str


class CanceledException(Exception):
    pass


def input_field(default=..., ui_component=None, **kwargs):
    return Field(default, **kwargs)


class Output:
    @staticmethod
    def build(dto):
        return dto


HOST = {
    "invokeai.invocation_api": SimpleNamespace(
        BaseInvocation=BaseModel,
        Bottleneck=SimpleNamespace(Network="network"),
        ImageField=ImageField,
        ImageOutput=Output,
        InputField=input_field,
        InvocationContext=object,
        UIComponent=SimpleNamespace(Textarea="textarea"),
        WithMetadata=type("WithMetadata", (), {}),
        WithBoard=type("WithBoard", (), {}),
        invocation=lambda *args, **kwargs: lambda cls: cls,
    ),
    "invokeai.app.invocations.primitives": SimpleNamespace(VideoOutput=Output),
    "invokeai.app.services.session_processor.session_processor_common": SimpleNamespace(
        CanceledException=CanceledException
    ),
}


def load():
    spec = importlib.util.spec_from_file_location("InvokeAI-PixelDojo", Path(__file__).resolve().parents[1] / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {**HOST, spec.name: module}):
        spec.loader.exec_module(module)
    return module


class Context:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.count = 0
        self.canceled = False
        self.util = SimpleNamespace(signal_progress=lambda message: None, is_canceled=lambda: self.canceled)
        self.images = SimpleNamespace(get_pil=self.get_pil, save=self.save_image)
        self.videos = SimpleNamespace(save=self.save_video)

    def get_pil(self, name, mode):
        with Image.open(self.directory / name) as image:
            return image.convert(mode)

    def save_image(self, image):
        self.count += 1
        name = f"image-{self.count}.png"
        image.save(self.directory / name)
        return SimpleNamespace(image=ImageField(image_name=name), width=image.width, height=image.height)

    def save_video(self, source_path, **details):
        source_path.replace(self.directory / "clip.mp4")
        return SimpleNamespace(**details)
