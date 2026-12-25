# Face-check models

`./setup.sh` fetches two small models into this folder. They are not committed.

| File | What it does | Licence | Source and check |
|---|---|---|---|
| `sface.onnx` (39 MB) | Compares two faces | Apache 2.0 | OpenCV Zoo. The download must match the SHA-256 in OpenCV's own Git LFS pointer, or it is refused |
| `face_landmarker.task` (4 MB) | Finds the face, its pose and landmarks | Apache 2.0 | Google's MediaPipe bucket, over TLS. Google publishes no checksum, so its file is accepted as it comes |

If an official address can't be reached, both are taken from an npm package that carries the same files, and only if they match the checksums of the copies the tests ran with.

To fetch Google's landmarker again: `.venv/bin/python -m myra models fetch --official`. If Google's file differs from the tested copy, the command says so. Run the tests once in that case.

Image, video and voice models are downloaded by the tools that use them.
