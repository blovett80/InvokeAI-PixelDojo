import os
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, PngImagePlugin
from pydantic import ValidationError

from host import CanceledException, Context, ImageField, load

pack = load()


class NodeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.context = Context(folder.name)
        self.path = Path(folder.name)
        self.source = ImageField(image_name="source.png")
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("workflow", "private metadata")
        Image.new("RGB", (64, 32), "red").save(self.path / self.source.image_name, pnginfo=metadata)

    def test_missing_key_fails_before_upload(self):
        with patch.dict(os.environ, {"PIXELDOJO_API_KEY": ""}), self.assertRaisesRegex(RuntimeError, "PIXELDOJO_API_KEY"):
            pack.EditImageInvocation(prompt="Make blue", image=self.source).invoke(self.context)

    def test_blank_prompt_and_cancel_prevent_network_calls(self):
        with patch.object(pack.nodes, "PixelDojo") as client:
            with self.assertRaises(ValueError):
                pack.GenerateImageInvocation(prompt="   ").invoke(self.context)
            self.context.canceled = True
            with self.assertRaises(CanceledException):
                pack.EditImageInvocation(prompt="Make blue", image=self.source).invoke(self.context)
            client.assert_not_called()

    def test_image_chain_uses_uploaded_pixels_without_workflow_metadata(self):
        def download(url, path):
            Image.new("RGB", (32, 16), "blue").save(path, format="PNG")

        with patch.object(pack.nodes, "PixelDojo") as client:
            api = client.return_value
            api.download.side_effect = download
            api.upload_bytes.return_value = "https://example.com/frame.png"
            initial = pack.GenerateImageInvocation(prompt="Sky", aspect_ratio="16:9").invoke(self.context)
            api.submit.assert_called_once_with("p-image", prompt="Sky", aspect_ratio="16:9")
            self.assertEqual((initial.width, initial.height), (32, 16))
            result = pack.EditImageInvocation(prompt="Make blue", image=self.source).invoke(self.context)
            api.submit.assert_called_with("p-image-edit", prompt="Make blue", images=["https://example.com/frame.png"])
            with Image.open(BytesIO(api.upload_bytes.call_args.args[1])) as uploaded:
                self.assertEqual(uploaded.size, (64, 32))
                self.assertNotIn("workflow", uploaded.info)
            self.assertTrue((self.path / result.image.image_name).exists())

    def test_cancel_after_upload_prevents_submission(self):
        def cancel(*args):
            self.context.canceled = True
            return "https://example.com/image"

        with patch.object(pack.nodes, "PixelDojo") as client:
            client.return_value.upload_bytes.side_effect = cancel
            with self.assertRaises(CanceledException):
                pack.AnimateImageInvocation(image=self.source, prompt="Slow pan").invoke(self.context)
            client.return_value.submit.assert_not_called()

    def test_invalid_duration(self):
        for duration in (0, 21):
            with self.assertRaises(ValidationError):
                pack.AnimateImageInvocation(image=self.source, prompt="Pan", duration=duration)

    def test_remote_failure_propagates_without_resubmitting(self):
        with patch.object(pack.nodes, "PixelDojo") as client:
            api = client.return_value
            api.upload_bytes.return_value = "https://example.com/frame.png"
            api.wait.side_effect = RuntimeError("job failed")
            with self.assertRaisesRegex(RuntimeError, "job failed"):
                pack.AnimateImageInvocation(image=self.source, prompt="Pan").invoke(self.context)
            api.submit.assert_called_once_with(
                "p-video", prompt="Pan", image="https://example.com/frame.png", duration=3, resolution="720p"
            )
            api.download.assert_not_called()

    def test_animation_moves_video_with_measured_timing(self):
        def download(url, path):
            cv2 = pack.nodes.cv2
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 8, (64, 32))
            self.assertTrue(writer.isOpened())
            try:
                for _ in range(12):
                    writer.write(cv2.imread(str(self.path / self.source.image_name)))
            finally:
                writer.release()

        with patch.object(pack.nodes, "PixelDojo") as client:
            api = client.return_value
            api.download.side_effect = download
            result = pack.AnimateImageInvocation(image=self.source, prompt="Pan").invoke(self.context)
            self.assertEqual((result.width, result.height, result.fps, result.duration), (64, 32, 8, 1.5))
            self.assertTrue((self.path / "clip.mp4").is_file())
            self.assertFalse(api.download.call_args.args[1].parent.exists())
