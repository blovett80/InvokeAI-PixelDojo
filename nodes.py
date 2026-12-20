"""Paid remote generations with native InvokeAI image and video outputs."""

import math
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import cv2
from PIL import Image

from invokeai.app.invocations.primitives import VideoOutput
from invokeai.app.services.session_processor.session_processor_common import CanceledException
from invokeai.invocation_api import (
    BaseInvocation,
    Bottleneck,
    ImageField,
    ImageOutput,
    InputField,
    InvocationContext,
    UIComponent,
    WithBoard,
    WithMetadata,
    invocation,
)

from .pixeldojo_client import PixelDojo, PixelDojoError


def _check_cancel(context: InvocationContext) -> None:
    if context.util.is_canceled():
        raise CanceledException


def _generate(context, model, prompt, destination, source=None, **inputs):
    _check_cancel(context)
    if not prompt.strip():
        raise ValueError("Enter a PixelDojo prompt")
    client = PixelDojo()
    if source is not None:
        context.util.signal_progress("Uploading the image to PixelDojo")
        with context.images.get_pil(source.image_name, mode="RGBA") as image, BytesIO() as buffer:
            # Do not send embedded workflow, EXIF or other metadata.
            image.info.clear()
            image.save(buffer, format="PNG")
            url = client.upload_bytes("frame.png", buffer.getvalue())
        if model == "p-image-edit":
            inputs["images"] = [url]
        else:
            inputs["image"] = url
    _check_cancel(context)
    context.util.signal_progress("Generating with PixelDojo")
    job = client.submit(model, prompt=prompt.strip(), **inputs)
    result = client.wait(job, check_cancel=lambda: _check_cancel(context))
    _check_cancel(context)
    context.util.signal_progress("Downloading the PixelDojo result")
    client.download(result, destination)
    _check_cancel(context)


def _image(context, model, prompt, **inputs):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "output"
        _generate(context, model, prompt, path, **inputs)
        with Image.open(path) as result:
            return ImageOutput.build(context.images.save(result.convert("RGB")))


@invocation(
    "pixeldojo_generate_image",
    title="PixelDojo Generate Image",
    tags=["pixeldojo", "image", "text-to-image"],
    category="PixelDojo",
    version="1.0.0",
    bottleneck=Bottleneck.Network,
)
class GenerateImageInvocation(BaseInvocation, WithMetadata, WithBoard):
    """Create an image using P-Image on PixelDojo. Uses API credits."""

    prompt: str = InputField(description="Describe the image", ui_component=UIComponent.Textarea)
    aspect_ratio: Literal["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3"] = InputField(default="1:1")

    def invoke(self, context: InvocationContext) -> ImageOutput:
        return _image(context, "p-image", self.prompt, aspect_ratio=self.aspect_ratio)


@invocation(
    "pixeldojo_edit_image",
    title="PixelDojo Edit Image",
    tags=["pixeldojo", "image", "edit"],
    category="PixelDojo",
    version="1.0.0",
    bottleneck=Bottleneck.Network,
)
class EditImageInvocation(BaseInvocation, WithMetadata, WithBoard):
    """Upload a photo to P-Image Edit on PixelDojo. Uses API credits."""

    image: ImageField = InputField(description="Image to upload to PixelDojo")
    prompt: str = InputField(description="Describe what to change", ui_component=UIComponent.Textarea)

    def invoke(self, context: InvocationContext) -> ImageOutput:
        return _image(context, "p-image-edit", self.prompt, source=self.image)


@invocation(
    "pixeldojo_animate_image",
    title="PixelDojo Animate Image",
    tags=["pixeldojo", "video", "image-to-video"],
    category="PixelDojo",
    version="1.0.0",
    bottleneck=Bottleneck.Network,
)
class AnimateImageInvocation(BaseInvocation, WithMetadata, WithBoard):
    """Upload a start frame to P-Video on PixelDojo. Uses API credits."""

    image: ImageField = InputField(description="Start frame to upload to PixelDojo")
    prompt: str = InputField(description="Describe the motion", ui_component=UIComponent.Textarea)
    duration: int = InputField(default=3, ge=1, le=20, description="Clip length in seconds")
    resolution: Literal["720p", "1080p"] = InputField(default="720p")

    def invoke(self, context: InvocationContext) -> VideoOutput:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "clip.mp4"
            _generate(context, "p-video", self.prompt, path, self.image, duration=self.duration, resolution=self.resolution)
            # P-Video produces a constant-frame-rate MP4. Read the actual clip,
            # leaving audio intact and releasing the file before Invoke moves it.
            video = cv2.VideoCapture(str(path))
            try:
                ok, frame = video.read()
                frames = video.get(cv2.CAP_PROP_FRAME_COUNT)
                fps = video.get(cv2.CAP_PROP_FPS)
                if not ok or not all(math.isfinite(n) and n > 0 for n in (frames, fps)):
                    raise PixelDojoError("Unable to read the generated video")
                height, width = frame.shape[:2]
            finally:
                video.release()
            _check_cancel(context)
            dto = context.videos.save(source_path=path, width=width, height=height, duration=frames / fps, fps=fps)
            return VideoOutput.build(dto)
