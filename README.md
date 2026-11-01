# Insect/Frass Vision and PLC Suction Path System

**English** | [简体中文](README.zh-CN.md)

A vision-guided system that separates insects from frass (insect excrement). It segments insects and frass from a camera feed, plans a suction path, and sends block coordinate arrays to a Siemens S7 PLC through DB11.

## Overview

Insects naturally cluster, so they gather into distinct regions of the tray while frass remains elsewhere. This project takes advantage of that behavior: computer vision locates the insect clusters, the software plans a suction path through them, and the PLC drives the mechanical system to pick them up, separating insects from frass.

### System logic

```mermaid
flowchart TD
    A["Insects cluster<br/>Regions form in the tray"] --> B["Camera<br/>Overhead view of the tray"]
    B --> C["YOLO11n-seg segmentation<br/>Insect (red) / Frass (green)"]
    C --> D["Path planning<br/>Serpentine path per connected region, up to 8 points sent per block"]
    D --> E["Snap7 write to PLC DB11<br/>Sequence, point count, coordinates, BlockValid=1"]
    E --> F["Siemens S7 PLC<br/>Latches and executes valid points"]
    F --> G["Mechanical system<br/>Suction along the path"]
    G --> H["PLC sets BlockDone=1<br/>Python clears BlockValid"]
    H --> I["Wait 300 ms for the scene to settle<br/>Sample frames for 500 ms"]
    I --> C
```

### Live demo

<table>
<tr><th width="50%">1. Insects cluster</th><th width="50%">2. Vision and path</th></tr>
<tr><td><img src="docs/images/demo-tray.gif" alt="Clustered insects and frass in a tray" /></td><td><img src="docs/images/demo-vision.gif" alt="Red and green segmentation with a yellow suction path" /></td></tr>
<tr><th colspan="2">3. Values received by the PLC</th></tr>
<tr><td colspan="2"><img src="docs/images/demo-plc.gif" alt="TIA Portal showing live X, Y, confidence and send sequence values in DB11" /></td></tr>
</table>

> Recorded on site on 2026-08-17 while the system still used the single-point format. Section 5 defines the current block format.

### On-site integration

These images were captured from on-site integration test videos recorded on 2026-08-17.

| 1. Insects | 2. Vision and path |
|---|---|
| ![Clustered insects and frass in a tray](docs/images/01_insects.jpg) | ![Red and green segmentation with a yellow suction path on the computer](docs/images/02_vision_path.jpg) |
| The pale pieces are clustered insects; the dark material is frass. | Red is insect, green is frass, and the yellow line is the planned suction path. |

**3. Values received by the PLC**

![TIA Portal online monitoring of vision values in DB11](docs/images/03_plc_values.jpg)

| DB11 address | Tag | Value shown | Meaning |
|---|---|---:|---|
| `DBD0` | `视觉.X` (Vision.X) | 509.0 | Target X (pixels) |
| `DBD4` | `视觉.y` (Vision.y) | 232.0 | Target Y (pixels) |
| `DBD8` | `视觉.A11` (Vision.A11) | 0.6276 | Confidence |
| `DBD12` | `视觉.A22` (Vision.A22) | 1266 | Send sequence |

> These videos were recorded while the system still used a single-point format. The current code sends arrays of path points in the block format described in Section 5, which is the authoritative DB11 definition.

## License

This project is built on [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) and released under [AGPL-3.0](LICENSE).

> **About this public release:** `192.0.2.x` addresses in the docs and configuration are placeholders. Replace them with your real site addresses before deployment. Model weights and training data are not included. Provide `models\best.pt` before setup or inference, and `data\raw` before training.

The rest of this document is the operating manual for installing, running, and troubleshooting the system on a factory PC.

## 1. First-time installation

### 1.1 Move the project to the factory PC by USB drive

1. Copy the whole `insect-frass-vision` folder to a USB drive.
2. Plug the drive into the factory PC and copy the folder to a local disk. `C:\insect-frass-vision` is recommended.
3. Do not install or run from the USB drive. Its speed, changing drive letter, and accidental removal can all cause failures.
4. Do not use a `.venv` copied from another computer. It is tied to that computer's Python path and must be recreated on the factory PC.
5. To run the existing model only, you can skip the old `.venv`, `outputs`, `runs`, `build`, and `.pytest_cache`. Keep `data` if you need to retrain.
6. Confirm that `models\best.pt` exists on the factory PC, then continue.

Copying the whole project is the safest option. Do not change the relative locations of files and folders inside the project.

### 1.2 Set up the Python environment

Install 64-bit Python 3.12, then use the simplest method: open the `factory_tools` folder and double-click:

```text
factory_tools\01_setup.bat
```

The script creates `.venv`, installs verified dependency versions, and runs the tests. Setup succeeded only if you see `[OK] Installation and tests completed.` Installing dependencies requires internet access and several GB of disk space. If the factory PC cannot go online, a maintainer should prepare an offline dependency package in advance.

Equivalent manual commands, for troubleshooting only:

```powershell
cd C:\insect-frass-vision
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

## 2. Windows network adapter IP configuration

The example PLC address is:

```text
192.0.2.31
```

The wired adapter connected to the PLC must be on the same subnet and must not duplicate the address of the PLC or any other device. Example settings:

```text
PC IP:            192.0.2.30
Subnet mask:      255.255.255.0
Default gateway:  leave blank
DNS:              leave blank
PLC IP:           192.0.2.31
```

If `192.0.2.30` is already in use, ask the site network owner for another unused `192.0.2.x` address. Never give the PC the PLC's address.

### Configure in the Windows GUI

1. Press `Win + R`.
2. Enter `ncpa.cpl` and press Enter.
3. Find the Ethernet adapter connected to the PLC cable.
4. Right-click it and select **Properties**.
5. Double-click **Internet Protocol Version 4 (TCP/IPv4)**.
6. Select **Use the following IP address**.
7. Enter IP `192.0.2.30` and subnet mask `255.255.255.0`.
8. Leave the default gateway and DNS blank.
9. Click **OK** to save.

If the PC has several wired adapters, make sure you change the right one. You can unplug the PLC cable, see which Ethernet adapter shows as disconnected, then plug it back in.

### Check the PC address

Run in PowerShell:

```powershell
ipconfig
```

Confirm that the adapter connected to the PLC shows:

```text
IPv4 Address: 192.0.2.30
Subnet Mask:  255.255.255.0
```

### Check PLC communication

```powershell
Test-NetConnection 192.0.2.31 -Port 102
```

Expected result:

```text
TcpTestSucceeded : True
```

If the result is `False`, check:

- The PLC is powered on.
- The cable and switch indicator lights are normal.
- The PLC's actual IP matches the configured address.
- The IP is configured on the correct wired adapter.
- Two adapters are not both using the same subnet, which can send traffic through the wrong one.
- A firewall or security product is not blocking TCP 102.

If several adapters are on the PLC subnet, temporarily disable the one not connected to the PLC and test again. Do not change the gateway settings of other factory networks.

To restore the original network settings, select **Obtain an IP address automatically** and **Obtain DNS server address automatically** in the IPv4 properties.

## 3. Daily startup

Confirm that the camera, PLC, and network cable are connected, and that no other computer is writing to the PLC.

On a new computer, double-click these in order:

```text
factory_tools\02_camera_check.bat   Checks the model and camera only
factory_tools\03_system_check.bat   Checks the model, camera, PLC network, and DB11
factory_tools\04_start.bat          Starts the system
```

For normal daily use, just double-click `factory_tools\04_start.bat`. Do not close the black command window early, because closing it also stops the vision program.

Runtime parameters are in `configs\factory.yaml`. Normally only maintainers change them:

```yaml
camera: auto
plc:
  ip: 192.0.2.31
  db: 11
path:
  block_max_points: 8
```

`camera: auto` checks cameras 0–4 in order and selects the first working device. Do not let WeChat, the Camera app, or other software occupy the camera.

The manual equivalent of `factory_tools\04_start.bat`, for maintainers troubleshooting only:

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\python.exe -m insect_frass_vision.infer --model models\best.pt --camera 1 --plc-path --plc --plc-ip 192.0.2.31 --plc-db 11 --block-max-points 8
```

If the camera does not open, change `--camera 1` to `--camera 0`. Press `q` in the preview window to exit normally.

## 4. Interface

- Red mask: insects.
- Green mask: frass.
- Yellow path: the block currently sent to the PLC.
- White line on black: other candidate blocks, not sent to the PLC.

The path is locked while the PLC is executing, but the red and green masks keep updating. A new red region may temporarily have no path; replanning happens after `BlockDone`.

Left panel:

- `Sequence`: block sequence number.
- `PointCount`: number of valid points.
- `BlockValid`, `BlockDone`: PLC handshake bits.
- `P00...P07`: the sent array and the PLC execution order.

The right panel shows insect and frass statistics. After a block completes, the program waits 300 ms, then collects multi-frame masks for 500 ms. The `SAVE OFF/ON` button at the lower right controls saving and defaults to `OFF`.

## 5. PLC DB11 structure

DB11 has optimized block access turned off. Its total length is 264 bytes, with a capacity of 32 points.

| Address | Variable | Type |
|---|---|---|
| `DBD0` | `BlockSequence` | `DINT` |
| `DBW4` | `PointCount` | `INT` |
| `DBX6.0` | `BlockValid` (written by Python) | `BOOL` |
| `DBX6.1` | `BlockDone` (written by PLC) | `BOOL` |
| `DBB7` | `Reserved` | `BYTE` |
| `DBD8/DBD12` | `Points[0].X/Y` | `REAL` |
| `DBD16/DBD20` | `Points[1].X/Y` | `REAL` |
| `DBD256/DBD260` | `Points[31].X/Y` | `REAL` |

`Points` is defined as `ARRAY[0..31]`, and each element contains `X REAL` and `Y REAL`. The PLC executes only `Points[0]` through `Points[PointCount-1]`.

## 6. Handshake

Initial state: `BlockValid=0`, `BlockDone=0`.

1. Python writes the sequence number, point count, and coordinate array.
2. Python sets `BlockValid=1`.
3. The PLC latches and executes the valid points.
4. When the block is complete, the PLC sets `BlockDone=1`.
5. Python clears `BlockValid=0`.
6. The PLC clears `BlockDone=0`.
7. Python waits for the scene to settle, runs recognition again, and sends the next block.

Each BOOL must hold until the other side acknowledges it, not just for one PLC scan cycle.

## 7. Troubleshooting

Camera does not open: use `--camera 0`, and close other software using the camera.

Check the PLC connection:

```powershell
Test-NetConnection 192.0.2.31 -Port 102
```

It should show `TcpTestSucceeded : True`. Also check the subnet, PLC IP, DB11 length, and optimized access setting.

- Stuck waiting for `BlockDone`: check that the PLC finished the current array and that `DB11.DBX6.1` is set to 1.
- Red region temporarily has no path: the current path snapshot is executing, and replanning follows the handshake.
- Disk usage growing: keep `SAVE OFF` at the lower right.

## 8. Model training and updates

A factory PC that only runs inference does not need training. Train on a development computer, then copy `models\best.pt` to the factory PC.

### 8.1 Label with LabelMe

Install and start LabelMe:

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\python.exe -m pip install labelme
.\.venv\Scripts\labelme.exe data\raw\images
```

Requirements:

1. Put JPG/PNG images in `data\raw\images`.
2. Use Polygon to outline the visible edges of insects.
3. The label must be lowercase `insect`, not Chinese, `bug`, or `Insect`.
4. One image can contain several insect annotations.
5. Save each JSON next to its image with the same name, such as `sample.jpg` and `sample.json`.

The current converter reads only `insect` polygons as class 0 and automatically adds the full frame as class 1 `frass`. Other LabelMe labels are ignored, so do not annotate `frass` separately when using this converter. Separate `frass` polygons would require changing the converter first.

Convert the JSON files:

```powershell
.\.venv\Scripts\ifv-convert.exe --input data\raw\images --output data\raw\labels
```

You should then have:

```text
data\raw\images\sample.jpg
data\raw\images\sample.json
data\raw\labels\sample.txt
```

If you export YOLO Segmentation directly from CVAT, Roboflow, or similar tools, the classes must be `0 insect, 1 frass`, with each label line formatted as:

```text
class_id x1 y1 x2 y2 x3 y3 ...
```

Coordinates must be normalized to 0–1.

### 8.2 Split and validate the dataset

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\ifv-prepare.exe --images data\raw\images --labels data\raw\labels --output data\dataset
.\.venv\Scripts\ifv-validate.exe data\dataset
```

This generates `train/val/test` under `data\dataset\images` and `labels`. The validator must report 0 errors before training.

`ifv-prepare` splits 80%/15%/5% by default. After reorganizing raw data, back up and clear the old `data\dataset` before splitting again so no stale files remain. Do not delete your only copy of the original images and JSON files.

### 8.3 Training configuration

Main parameters in `configs\train.yaml`:

```yaml
model: yolo11n-seg.pt
data: configs/dataset.yaml
epochs: 100
imgsz: 640
batch: 8
device: cpu
workers: 4
```

- NVIDIA GPU: use `device: 0`, after installing PyTorch that matches your driver and CUDA version.
- CPU: keep `device: cpu`. Training is slower but easiest to get running.
- Not enough GPU memory: set `batch` to 4 or 2.
- Unclear edges on small targets: increase `imgsz`, at the cost of more memory and time.

Check the GPU:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU only')"
```

Use `--device 0` only if this shows `True`. `configs\dataset.yaml` uses the relative path `../data/dataset`, so it stays valid when the project moves.

### 8.4 Start training

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\ifv-train.exe --config configs\train.yaml
```

Override parameters temporarily:

```powershell
.\.venv\Scripts\ifv-train.exe --config configs\train.yaml --epochs 150 --batch 8 --imgsz 640 --device 0
```

If `yolo11n-seg.pt` is missing on the first run, Ultralytics tries to download it. Copy it to the project root in advance on offline computers.

Training succeeded only if all of these are true:

- The command finished without a Python exception.
- The modified time of `models\best.pt` was updated.
- Curves, images, and weights were generated under `runs\segment`.
- Missed detections, false detections, and path positions were checked on images or site video not used in training.

### 8.5 Update the factory model

1. Validate the new model on the development computer.
2. Close the factory vision program.
3. Back up the existing `models\best.pt`.
4. Copy the new model to `models\best.pt`.
5. Restart and check the red and green masks, paths, and PLC coordinates.

Do not overwrite the model while the program is running. The classes must remain `0=insect, 1=frass`.

## 9. Safety

- Before connecting mechanical parts, confirm that the PLC performs the pixel-to-machine coordinate conversion.
- The PLC must implement software limits, emergency stop, timeouts, and fault handling.
- For first-time integration, disconnect the actuators or use manual or low-speed mode.
- Never let two computers write to the PLC at the same time.
- The S7 connection has no authentication in this system. Keep the PLC network isolated.

## 10. Project files

| File or directory | Purpose | Factory inference | Training | Can it be deleted? |
|---|---|---:|---:|---|
| `models\best.pt` | Production insect/frass model (not in this repository) | Required | Generated by training | No |
| `yolo11n-seg.pt` | YOLO pretrained starting weights (not in this repository) | Not needed | Needed | Yes, if not training |
| `src\insect_frass_vision\infer.py` | Camera inference, masks, path planning, UI, and PLC scheduling | Required | Optional | No |
| `src\insect_frass_vision\plc.py` | DB11 encoding, Snap7 connection, and handshake | Required | Not needed | No |
| `src\insect_frass_vision\factory.py` | Factory config loading, camera detection, and startup checks | Required | Not needed | No |
| `src\insect_frass_vision\train.py` | Reads the training config and starts YOLO training | Not needed | Required | Keep |
| `src\insect_frass_vision\data\` | LabelMe conversion, dataset splitting, and label validation | Not needed | Required | Keep |
| `configs\train.yaml` | Model, epochs, image size, batch, and training device | Not needed | Required | Keep |
| `configs\dataset.yaml` | Dataset relative path and class names | Not needed | Required | Keep |
| `configs\factory.yaml` | Factory camera, PLC, model, and path parameters | Required | Not needed | No |
| `data\raw\images\` | Original training images and LabelMe JSON (not in this repository) | Not needed | Required | Only if backed up |
| `data\raw\labels\` | Converted YOLO Segmentation labels (not in this repository) | Not needed | Required | Only if backed up |
| `data\dataset\` | Split train/val/test dataset (not in this repository) | Not needed | Required | Can be regenerated |
| `runs\` | Training curves, metrics, images, and weights | Not needed | Used to review training | After the model is confirmed |
| `outputs\` | Video and JSONL saved through the SAVE button | Created at runtime | Not needed | Yes |
| `tests\` | Automated tests for PLC encoding, paths, and data handling | Recommended | Recommended | Not recommended |
| `docs\images\` | Images used in this README | Not needed | Not needed | Keep for the README |
| `pyproject.toml` | Install settings, dependencies, and command entry points | Required | Required | No |
| `requirements.txt` | Python dependency list | Required | Required | No |
| `requirements-lock.txt` | Dependency versions verified on Windows | Required | Recommended | No |
| `README.md`, `README.zh-CN.md` | English and Chinese manuals | Required | Required | No |
| `LICENSE` | AGPL-3.0 license text | Keep | Keep | No |
| `factory_tools\01_setup.bat` | Creates the environment, installs dependencies, and runs tests | First install | Optional | No |
| `factory_tools\02_camera_check.bat` | Checks the model and camera only | Recommended | Not needed | No |
| `factory_tools\03_system_check.bat` | Read-only check of the model, camera, PLC, and DB11 | Recommended | Not needed | No |
| `factory_tools\04_start.bat` | Starts the system using the factory config | Required | Not needed | No |
| `.venv\` | Python virtual environment for this computer | Needed locally | Needed locally | Can be rebuilt; never copy between computers |

The three model files differ:

```text
models\best.pt       Production model with the best validation result; used for inference
runs\...\last.pt     Model from the final epoch; not necessarily the best
yolo11n-seg.pt       Official pretrained starting point; not trained for this project
```

### Minimum files for a factory PC

```text
src\
models\best.pt
configs\factory.yaml
pyproject.toml
requirements.txt
requirements-lock.txt
README.md
factory_tools\
```

You can also copy the whole project, but `.venv` must be recreated on the factory PC. `data`, `runs`, `build`, and old `outputs` do not affect inference and can be left out.

The code is not tied to absolute paths on any computer. Before starting manually, change to the project root so that relative paths such as `models\best.pt` resolve correctly.
