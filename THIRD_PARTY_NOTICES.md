# Third-party notices

Local Darts does not include third-party source code. It uses the following packages, installed from PyPI with exact
versions pinned in `app/requirements*.txt` and `vision/requirements*.txt`. Each package keeps its own license.

| Package | Used for | License |
|---|---|---|
| opencv-python | image processing, camera capture | Apache-2.0 (wheels bundle FFmpeg under LGPL-2.1, see the package) |
| numpy | numerical computing | BSD-3-Clause (with bundled components under 0BSD, MIT, Zlib, CC0-1.0) |
| fastapi | web server framework | MIT |
| starlette | ASGI toolkit | BSD-3-Clause |
| uvicorn | ASGI server | BSD-3-Clause |
| pydantic, pydantic-core | data validation | MIT |
| websockets | WebSocket support | BSD-3-Clause |
| anyio, h11, annotated-doc, annotated-types, typing-inspection | runtime dependencies | MIT |
| click, idna | runtime dependencies | BSD-3-Clause |
| typing-extensions | runtime dependency | PSF-2.0 |
| opentelemetry-api | runtime dependency of FastAPI | Apache-2.0 |
| pytest and plugins (development only) | tests | MIT |

## Ideas from other projects

Some arcade game modes take their game idea from the open-source project *dartscore* (MIT License,
© 2026 Alexander Bartholomäi). The rules were re-implemented independently; no code was copied. The origin is noted in
the respective rule sheet in `docs/regeln/`.

Game mode names are used descriptively. All product names belong to their respective owners.
