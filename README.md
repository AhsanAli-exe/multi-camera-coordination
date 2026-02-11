# Multi-Camera Coordination System

## Research Paper Proof-of-Concept

A modular multi-camera threat detection and verification system using stereo geometry for cross-camera coordination.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         main.py                                  │
│                    (Tkinter GUI + Launcher)                      │
└────────────────────────────┬────────────────────────────────────┘
                             │
         ┌───────────────────┼───────────────────┐
         ▼                   ▼                   ▼
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
│  CameraNode 1   │ │  CameraNode 2   │ │  CameraNode N   │
│   (Primary)     │ │  (Secondary)    │ │  (Secondary)    │
└────────┬────────┘ └────────┬────────┘ └────────┬────────┘
         │                   │                   │
         └───────────────────┼───────────────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
       ┌───────────┐  ┌───────────┐  ┌───────────┐
       │ detection │  │ geometry  │  │  comms    │
       └───────────┘  └───────────┘  └───────────┘
```

## Why Simple Stereo Geometry?

Traditional approaches fail for movable cameras:

| Approach | Why It Fails |
|----------|--------------|
| Homography | Assumes static cameras; H matrix invalid after movement |
| ML Mapping | Requires training for infinite position combinations |
| Full Calibration | 2-5 second delay per recalibration |

Our approach uses only camera distance + frame dimensions:
- Computation: <5ms
- No calibration required
- Physical constraints (bar mounting) enforce assumptions

## Installation

```bash
pip install opencv-python numpy ultralytics pillow
```

## Usage

1. Place model weights in the `Final Version/` folder:
   - `best.pt` (weapon detection)
   - `yolo_small_weights.pt` (violence detection)

2. Run the system:
```bash
python main.py
```

3. Configure cameras in GUI:
   - Enter camera IP addresses
   - Set initial positions (default: 0m)
   - Input distance matrix

4. Click "Start System"

## Keyboard Controls

| Key | Action |
|-----|--------|
| 1-9 | Select camera |
| ←/→ | Move camera ±0.5m |
| R | Reset alarm |
| Q | Quit |

## Module Reference

| Module | Purpose |
|--------|---------|
| `main.py` | GUI and system launcher |
| `camera_node.py` | Camera thread + coordination |
| `geometry.py` | Stereo disparity calculations |
| `communication.py` | Socket protocol |
| `detection.py` | YOLO wrapper |
| `motor_interface.py` | Future motor control stub |
| `utils.py` | Drawing and logging helpers |
| `config.py` | System constants |

## Extending for Motors

Replace manual position updates in `camera_node.py`:

```python
# Current (manual):
new_pos = cam.update_position(delta)

# Future (motorized):
motor = MotorController()
motor.manual_mode = False
motor.move_to(cam_id, target_position)
```

## Verification Algorithm

```
1. Camera A detects threat at (x,y)
2. Calculate expected position in Camera B:
   disparity = (distance / 0.75m) × width × 0.5
   expected_x = x - disparity
3. Camera B searches ±20% around expected_x
4. If same class + similar size + similar y → CONFIRMED
5. Trigger alarm only on multi-camera confirmation
```

## Configuration

Edit `config.py` to adjust:

```python
WEAPON_CONFIDENCE = 0.50   # Detection threshold
VIOLENCE_CONFIDENCE = 0.60
SEARCH_MARGIN_X = 0.2      # ±20% horizontal search
SEARCH_MARGIN_Y = 0.1      # ±10% vertical search
```
