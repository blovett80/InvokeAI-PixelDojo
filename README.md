# PixelDojo for InvokeAI

Generate an image, edit it, and turn it into a short video in one InvokeAI workflow. The three nodes use the [PixelDojo API](https://pixeldojo.ai/api-docs) and return native InvokeAI images and videos. Each remote generation spends PixelDojo API credits.

## Install

1. Use InvokeAI 7.0.1 with video support. This pack uses Pillow and OpenCV from the InvokeAI environment and bundles the Python PixelDojo client.
2. Create a [PixelDojo API key](https://pixeldojo.ai/api-platform/api-keys). Set `PIXELDOJO_API_KEY` in the environment of the process running the InvokeAI server and restart that server. Keep the key out of prompts, workflows, and the node directory.
3. In **Manage → Nodes → Add Nodes**, paste `https://github.com/blovett80/InvokeAI-PixelDojo.git` and select **Install**. Alternatively, clone this repository into the server's `nodes` directory and restart.
4. In the Workflow Editor, search for **PixelDojo**.

On a shared server, everyone able to run these nodes uses the same PixelDojo account. Only enable them for trusted users. Prompts and the connected images for edits or animation are sent to PixelDojo. Image uploads are re-encoded as PNG without embedded workflow metadata.

## Try a three-node workflow

| Node | Example | Output |
| --- | --- | --- |
| PixelDojo Generate Image | Set the aspect ratio to 16:9. Try “A teal origami crane on an ochre desk, soft window light.” | P-Image still |
| PixelDojo Edit Image | Connect the first image. Try “Change the crane to vivid red paper and keep the desk unchanged.” | P-Image Edit still |
| PixelDojo Animate Image | Connect the edited image. Try “Slow push in as the crane gently flaps its paper wings.” | P-Video MP4 |

You can also start with an existing image. Animation accepts 1–20 seconds and 720p or 1080p. It defaults to 3 seconds at 720p. InvokeAI receives the measured clip dimensions, frame rate and duration.

InvokeAI can reuse cached outputs. To generate a new result with identical inputs, disable caching on that node. Canceling stops local polling once the current request returns. An already submitted job can still finish and incur charges. Check PixelDojo before resubmitting.

## Validation

From the repository root, run `python -m unittest discover -s tests -v` with Pillow, OpenCV and Pydantic 2 installed. These offline tests use a small host double and make no paid calls.

The three-node example was also exercised with the upstream custom node loader, a lightweight InvokeAI context harness and real PixelDojo API calls. The two stills measured 1344 × 768 and the MP4 measured 1280 × 704 at 24 fps. Full desktop UI testing is pending.

MIT license. The code license does not include API credits.
