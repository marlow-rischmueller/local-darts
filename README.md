# Local Darts

> Personal Project · Computer Vision · Event Sourcing · Python, OpenCV, FastAPI

Offline automatic scoring for steel-tip darts: three USB cameras detect each dart on a physical board, a local game engine keeps the score, and a browser UI shows the match.

**Status:** Work in progress. The system has been tested on a physical dartboard with a three-camera setup. Automated regression tests and recorded camera sessions support ongoing improvements to detection reliability.

---

## Motivation

Camera-based darts scoring usually depends on proprietary hardware or online services. Local Darts explores how far a transparent, fully local system can go with inexpensive USB cameras and classical computer vision on an ordinary PC without a GPU. Every scored dart should be traceable, correctable and replayable.

---

## Key Features

- **Three-camera detection:** finds the dart axis and tip in each view and fuses the calibrated views into one board position
- **Automatic game flow:** registers throws, detects dart removal and supports manual confirmation and corrections when needed
- **Game modes:** X01 plus training and party modes, with player profiles, statistics and tournaments
- **Correction and recovery:** wrong scores can be corrected, and interrupted games resume after a restart
- **Record and replay:** recorded camera sessions make detection changes comparable without standing at the board
- **Local by design:** no cloud service; the server accepts connections from the local machine only

---

## How It Works

![Three USB cameras feed a vision worker in a separate process. It streams hit events to a live bridge, which sends commands to the game engine. The engine stores events in SQLite and serves the browser UI through a local FastAPI server.](docs/images/architecture.svg)

Two design decisions shape the system:

- **Perception is separate from scoring.** The vision worker only reports observations. An unclear camera state is treated as *unknown*, never as an empty board.
- **Games are stored as events.** The current state is derived from an append-only log, which makes corrections, replay and crash recovery straightforward.

---

## Repository Structure

```
├── app/       # Game engine, event store, live bridge, web server and browser UI
├── vision/    # Camera capture, calibration, detection, recording and replay
├── tools/     # PowerShell scripts for start, update, backup and diagnostics
└── docs/      # Requirements, architecture, decisions and test reports (German)
```

---

## Technologies

| Category | Tools |
|---|---|
| Computer vision | OpenCV, NumPy |
| Backend | Python 3.13, FastAPI, SQLite |
| Frontend | JavaScript, HTML, CSS (no framework) |
| Testing | pytest, Node.js test runner, browser tests in Firefox |

---

## Setup & Usage

The project targets Windows 11 and one specific camera arrangement; it is not packaged for other installations. With the Python environments in place (`app/requirements.txt`, `vision/requirements.txt`):

```powershell
tools\Start-Live501.ps1          # without cameras
tools\Start-Live501.ps1 -Live    # with cameras
```

The UI is then available at `http://127.0.0.1:8765/`. Detection depends on the calibrated board, camera and lighting setup, and the interface is in German.

---

## Documentation & Development

The detailed documentation is in German. Good starting points are the [documentation overview](docs/README.md), the [architecture](docs/02-architektur.md) and the [current project status](docs/STATUS.md).

Development is specification-driven: requirements and acceptance criteria are written first, AI coding agents support the implementation, and changes are reviewed and tested before integration.

---

## License

© 2026 Marlow Rischmueller. All rights reserved. The source code is published for viewing; see [LICENSE](LICENSE). Dependencies keep their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
