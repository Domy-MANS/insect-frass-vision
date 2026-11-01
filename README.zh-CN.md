# 虫体/虫沙视觉识别与 PLC 吸取路径系统

[English](README.md) | **简体中文**

这是一套用视觉引导分离虫与虫沙（虫子的排泄物）的系统：从摄像头画面中分割虫体和虫沙，规划吸取路径，并通过 Siemens S7 PLC 的 DB11 发送区块坐标数组。

## 项目简介

虫子有聚堆的习性，会在料盘里聚成一块块区域，虫沙则留在其他位置。本项目利用这一点：先用视觉识别找出虫群所在的区域，再规划吸取路径，由 PLC 联动机械结构吸取，实现虫与虫沙的分离。

### 系统逻辑

```mermaid
flowchart TD
    A["虫子聚堆<br/>料盘中形成虫群区域"] --> B["摄像头<br/>俯拍料盘"]
    B --> C["YOLO11n-seg 分割<br/>虫体（红）/ 虫沙（绿）"]
    C --> D["路径规划<br/>按连通区域生成蛇形路径，每块最多发送 8 点"]
    D --> E["Snap7 写入 PLC DB11<br/>序号、点数、坐标数组、BlockValid=1"]
    E --> F["西门子 S7 PLC<br/>锁存并执行有效点"]
    F --> G["机械结构<br/>按路径吸取"]
    G --> H["PLC 置 BlockDone=1<br/>Python 清除 BlockValid"]
    H --> I["等待画面稳定 300 ms<br/>多帧采样 500 ms"]
    I --> C
```

### 现场动图

<table>
<tr><th width="50%">1. 虫子聚堆</th><th width="50%">2. 视觉分割与路径</th></tr>
<tr><td><img src="docs/images/demo-tray.gif" alt="托盘中聚堆的虫子和虫沙" /></td><td><img src="docs/images/demo-vision.gif" alt="红绿分割结果和黄色吸取路径" /></td></tr>
<tr><th colspan="2">3. PLC 接收到的数值</th></tr>
<tr><td colspan="2"><img src="docs/images/demo-plc.gif" alt="TIA Portal 中实时变化的 X、Y、置信度和发送序号" /></td></tr>
</table>

> 2026-08-17 现场录制，当时系统还在使用单点格式。当前的区块格式见第 5 节。

### 现场联动实拍

以下画面截取自 2026-08-17 的现场联调视频。

| 1. 虫子 | 2. 视觉识别与路径 |
|---|---|
| ![料盘中聚堆的虫子与虫沙](docs/images/01_insects.jpg) | ![电脑上的红绿分割结果和黄色吸取路径](docs/images/02_vision_path.jpg) |
| 浅色颗粒是聚堆的虫子，深色部分是虫沙。 | 红色是虫体，绿色是虫沙，黄线是规划出的吸取路径。 |

**3. PLC 收到的数值**

![TIA Portal 在线监视 DB11 收到的视觉数值](docs/images/03_plc_values.jpg)

| DB11 地址 | 变量 | 画面中的值 | 含义 |
|---|---|---:|---|
| `DBD0` | `视觉.X` | 509.0 | 目标点 X（像素） |
| `DBD4` | `视觉.y` | 232.0 | 目标点 Y（像素） |
| `DBD8` | `视觉.A11` | 0.6276 | 置信度 |
| `DBD12` | `视觉.A22` | 1266 | 发送序号 |

> 这些视频拍摄时，系统还在使用单点格式。当前代码已改为第 5 节所述的区块数组格式，每次发送一组路径点，DB11 定义以第 5 节为准。

## 许可

本项目基于 [Ultralytics YOLO](https://github.com/ultralytics/ultralytics)，以 [AGPL-3.0](LICENSE) 许可发布。

> **公开版说明：** 文档和配置中的 `192.0.2.x` 是占位地址，部署前请改成现场实际地址。仓库不含模型权重和训练数据：安装或推理前需自行准备 `models\best.pt`，训练前需自行准备 `data\raw`。

本文后续内容是操作手册，供工厂电脑安装、运行和排障使用。

## 1. 首次安装

### 1.1 用U盘迁移到工厂电脑

1. 将整个 `insect-frass-vision` 项目文件夹复制到U盘。
2. 将U盘插入工厂电脑，再把项目文件夹复制到电脑本地磁盘，建议放在 `C:\insect-frass-vision`。
3. 不要直接在U盘中安装或运行程序，U盘速度、盘符变化和意外拔出都可能造成运行失败。
4. 不要使用其他电脑复制来的 `.venv`；它与原电脑的Python路径绑定，必须在工厂电脑重新创建。
5. 只运行现有模型时，旧的 `.venv`、`outputs`、`runs`、`build` 和 `.pytest_cache` 可以不复制；需要重新训练时必须保留 `data`。
6. 确认工厂电脑中的 `models\best.pt` 存在，然后继续首次安装。

直接复制整个项目最稳妥。复制完成后不要改变项目内部文件和文件夹的相对位置。

### 1.2 首次安装Python环境

安装 64 位 Python 3.12 后，最简单的方法是打开项目中的 `factory_tools` 文件夹并双击：

```text
factory_tools\01_setup.bat
```

脚本会自动创建 `.venv`、安装已验证版本的依赖并运行测试。看到 `[OK] Installation and tests completed.` 才表示成功。安装依赖需要互联网，并需要预留数 GB 磁盘空间。如果工厂电脑不能联网，应由维护人员提前制作离线依赖包。

下面是与脚本等价的手动命令，仅供排障：

```powershell
cd C:\insect-frass-vision
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

## 2. Windows 网卡 IP 配置

示例 PLC 地址为：

```text
192.0.2.31
```

工厂电脑连接 PLC 的有线网卡必须设置为同一网段，并且不能与 PLC 或其他设备重复。示例配置：

```text
电脑 IP：     192.0.2.30
子网掩码：    255.255.255.0
默认网关：    留空
DNS：         留空
PLC IP：      192.0.2.31
```

如果 `192.0.2.30` 已被其他设备使用，应由现场网络负责人分配另一个未占用的 `192.0.2.x` 地址。电脑绝对不能设置成 PLC 的地址。

### Windows 图形界面设置

1. 按 `Win + R`。
2. 输入 `ncpa.cpl` 并回车。
3. 找到与 PLC 网线连接的“以太网”适配器。
4. 右键选择“属性”。
5. 双击 `Internet 协议版本 4 (TCP/IPv4)`。
6. 选择“使用下面的 IP 地址”。
7. 填写 IP `192.0.2.30` 和子网掩码 `255.255.255.0`。
8. 默认网关和 DNS 留空。
9. 点击“确定”保存。

如果电脑有多个有线网卡，不要改错网卡。可以先拔掉 PLC 网线，观察哪个“以太网”显示断开，再重新插入确认。

### 检查电脑地址

在 PowerShell 执行：

```powershell
ipconfig
```

确认连接 PLC 的网卡显示：

```text
IPv4 地址：192.0.2.30
子网掩码：255.255.255.0
```

### 检查 PLC 通信

```powershell
Test-NetConnection 192.0.2.31 -Port 102
```

正常结果：

```text
TcpTestSucceeded : True
```

如果结果为 `False`，检查：

- PLC 是否上电。
- 网线和交换机指示灯是否正常。
- PLC 实际 IP 是否与配置一致。
- 电脑是否配置到正确的有线网卡。
- 是否存在两个网卡同时使用同一网段，导致 Windows 走错网卡。
- 防火墙或安全软件是否阻止 TCP 102。

如果多个网卡都在 PLC 网段，建议暂时禁用不连接 PLC 的那个网卡，再进行测试。不要随意修改工厂其他网络的网关设置。

需要恢复原网络配置时，在 IPv4 属性中重新选择“自动获得 IP 地址”和“自动获得 DNS 服务器地址”。

## 3. 每天启动

确认摄像头、PLC 和网线已连接，并确保没有另一台电脑同时写 PLC。

新电脑建议按顺序双击：

```text
factory_tools\02_camera_check.bat   只检查模型和摄像头
factory_tools\03_system_check.bat   检查模型、摄像头、PLC网络和DB11
factory_tools\04_start.bat          正式启动系统
```

正常日常使用只需双击 `factory_tools\04_start.bat`。黑色命令窗口不能提前关闭；关闭它会同时结束视觉程序。

运行参数集中保存在 `configs\factory.yaml`。通常只需要维护人员修改：

```yaml
camera: auto
plc:
  ip: 192.0.2.31
  db: 11
path:
  block_max_points: 8
```

`camera: auto` 会依次检查 0–4 号摄像头并自动选择第一个可用设备。不要让微信、相机等其他软件占用摄像头。

下面是 `factory_tools\04_start.bat` 对应的手动启动命令，仅供维护人员排障：

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\python.exe -m insect_frass_vision.infer --model models\best.pt --camera 1 --plc-path --plc --plc-ip 192.0.2.31 --plc-db 11 --block-max-points 8
```

摄像头打不开时，将 `--camera 1` 改为 `--camera 0`。在预览窗口按 `q` 正常退出。

## 4. 界面说明

- 红色 Mask：虫体。
- 绿色 Mask：虫沙。
- 黄色路径：当前已发送给 PLC 的区块。
- 黑底白线路径：其他候选区块，未发送给 PLC。

PLC 执行期间路径锁定，红绿 Mask 仍实时更新。新红色区域可能暂时无路径；收到 `BlockDone` 后会重新规划。

左栏：

- `Sequence`：区块序号。
- `PointCount`：有效点数。
- `BlockValid`、`BlockDone`：PLC 握手位。
- `P00...P07`：发送数组和 PLC 执行顺序。

右栏显示虫体/虫沙统计。完成后等待 300 ms，再采集 500 ms 多帧 Mask。右下角 `SAVE OFF/ON` 控制保存，默认 `OFF`。

## 5. PLC DB11 结构

DB11 关闭优化块访问，总长度 264 字节，容量 32 点。

| 地址 | 变量 | 类型 |
|---|---|---|
| `DBD0` | `BlockSequence` | `DINT` |
| `DBW4` | `PointCount` | `INT` |
| `DBX6.0` | `BlockValid`（Python 写） | `BOOL` |
| `DBX6.1` | `BlockDone`（PLC 写） | `BOOL` |
| `DBB7` | `Reserved` | `BYTE` |
| `DBD8/DBD12` | `Points[0].X/Y` | `REAL` |
| `DBD16/DBD20` | `Points[1].X/Y` | `REAL` |
| `DBD256/DBD260` | `Points[31].X/Y` | `REAL` |

`Points` 定义为 `ARRAY[0..31]`，元素包含 `X REAL` 和 `Y REAL`。PLC 只执行 `Points[0]` 到 `Points[PointCount-1]`。

## 6. 握手流程

初始状态：`BlockValid=0`、`BlockDone=0`。

1. Python 写入序号、点数和坐标数组。
2. Python 设置 `BlockValid=1`。
3. PLC 锁存并执行有效点。
4. 区块完成后 PLC 设置 `BlockDone=1`。
5. Python 清除 `BlockValid=0`。
6. PLC 清除 `BlockDone=0`。
7. Python 等待画面稳定，重新识别并发送下一区块。

BOOL 必须保持到对方确认，不能只维持一个 PLC 扫描周期。

## 7. 常见故障

摄像头打不开：改用 `--camera 0`，并关闭其他占用摄像头的软件。

PLC 连接检查：

```powershell
Test-NetConnection 192.0.2.31 -Port 102
```

应显示 `TcpTestSucceeded : True`。同时检查网段、PLC IP、DB11 长度和优化访问设置。

- 一直等待 `BlockDone`：检查 PLC 是否完成当前数组，以及 `DB11.DBX6.1` 是否置 1。
- 红色区域暂时无路径：当前路径快照正在执行，完成握手后会重新规划。
- 磁盘增长：保持右下角 `SAVE OFF`。

## 8. 模型训练与更新

工厂电脑只负责推理时不需要训练。训练建议在开发电脑完成，再把 `models\best.pt` 复制到工厂电脑。

### 8.1 使用 LabelMe 标注

安装并启动 LabelMe：

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\python.exe -m pip install labelme
.\.venv\Scripts\labelme.exe data\raw\images
```

操作要求：

1. 把 JPG/PNG 放入 `data\raw\images`。
2. 使用 Polygon 沿虫体可见边缘绘制多边形。
3. 标签名称必须是小写 `insect`，不能写中文、`bug` 或 `Insect`。
4. 一张图可以标注多个虫体。
5. JSON 保存到图片旁边，并保持同名，例如 `sample.jpg` 和 `sample.json`。

当前转换器只读取 `insect` 多边形作为类别 0，并自动把整幅画面添加为类别 1 `frass`。LabelMe 中其他标签会被忽略，因此使用当前转换器时不要另外标注 `frass`。如果以后需要独立的 `frass` 多边形，必须先修改转换程序。

转换 JSON：

```powershell
.\.venv\Scripts\ifv-convert.exe --input data\raw\images --output data\raw\labels
```

转换后应有：

```text
data\raw\images\sample.jpg
data\raw\images\sample.json
data\raw\labels\sample.txt
```

如果从 CVAT、Roboflow 等工具直接导出 YOLO Segmentation，则类别必须是 `0 insect、1 frass`，标签每行格式为：

```text
class_id x1 y1 x2 y2 x3 y3 ...
```

坐标必须归一化到 0–1。

### 8.2 划分并校验数据集

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\ifv-prepare.exe --images data\raw\images --labels data\raw\labels --output data\dataset
.\.venv\Scripts\ifv-validate.exe data\dataset
```

生成 `data\dataset\images` 和 `labels` 下的 `train/val/test`。必须看到校验错误数为 0 才能训练。

`ifv-prepare` 默认按 80%/15%/5% 划分。重新整理原始数据后，先备份并清空旧 `data\dataset`，再重新划分，避免旧文件残留；不要删除唯一一份原始图片和 JSON。

### 8.3 训练配置

`configs\train.yaml` 当前主要参数：

```yaml
model: yolo11n-seg.pt
data: configs/dataset.yaml
epochs: 100
imgsz: 640
batch: 8
device: cpu
workers: 4
```

- NVIDIA GPU：使用 `device: 0`，但必须先安装匹配驱动和 CUDA 的 PyTorch。
- CPU：保持 `device: cpu`，训练速度较慢，但最容易先跑通。
- 显存不足：将 `batch` 改为 4 或 2。
- 小目标边缘不清：可增大 `imgsz`，但显存和时间会增加。

检查 GPU：

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU only')"
```

只有显示 `True` 才能用 `--device 0`。`configs\dataset.yaml` 使用相对路径 `../data/dataset`，移动整个项目后仍有效。

### 8.4 开始训练

```powershell
cd C:\insect-frass-vision
.\.venv\Scripts\ifv-train.exe --config configs\train.yaml
```

临时覆盖参数：

```powershell
.\.venv\Scripts\ifv-train.exe --config configs\train.yaml --epochs 150 --batch 8 --imgsz 640 --device 0
```

第一次训练缺少 `yolo11n-seg.pt` 时，Ultralytics 会尝试联网下载。离线电脑应提前把该文件复制到项目根目录。

训练成功应同时满足：

- 命令正常结束，没有 Python 异常。
- `models\best.pt` 修改时间已更新。
- `runs\segment` 中生成曲线、图片和权重。
- 用未参与训练的图片或现场视频验证过漏检、误检和路径位置。

### 8.5 更新工厂模型

1. 在开发电脑验证新模型。
2. 关闭工厂视觉程序。
3. 备份工厂原 `models\best.pt`。
4. 复制新模型为 `models\best.pt`。
5. 重启并检查红绿 Mask、路径和 PLC 坐标。

不要在程序运行时覆盖模型。必须保持 `0=insect、1=frass`。

## 9. 安全注意事项

- 连接机械机构前，确认 PLC 已完成像素到机械坐标转换。
- PLC 必须有软限位、急停、超时和异常处理。
- 首次联调使用断开执行机构、手动或低速模式。
- 禁止两台电脑同时写 PLC。
- 本系统的 S7 连接没有鉴权，PLC 网络必须保持隔离。

## 10. 项目文件和目录说明

| 文件或目录 | 作用 | 工厂推理 | 模型训练 | 是否可删除 |
|---|---|---:|---:|---|
| `models\best.pt` | 正式使用的虫体/虫沙模型（不在本仓库中） | 必须 | 训练后生成 | 不可删除 |
| `yolo11n-seg.pt` | YOLO 预训练起点（不在本仓库中） | 不需要 | 需要 | 不训练时可删除 |
| `src\insect_frass_vision\infer.py` | 摄像头识别、红绿 Mask、路径规划、界面和 PLC 调度 | 必须 | 可选 | 不可删除 |
| `src\insect_frass_vision\plc.py` | DB11 数组编码、Snap7 连接和握手 | 必须 | 不需要 | 不可删除 |
| `src\insect_frass_vision\factory.py` | 工厂配置读取、摄像头自动探测和启动前体检 | 必须 | 不需要 | 不可删除 |
| `src\insect_frass_vision\train.py` | 读取训练配置并启动 YOLO 训练 | 不需要 | 必须 | 建议保留 |
| `src\insect_frass_vision\data\` | LabelMe 转换、数据集划分和标签校验工具 | 不需要 | 必须 | 建议保留 |
| `configs\train.yaml` | 模型、轮数、图片尺寸、批量和训练设备 | 不需要 | 必须 | 建议保留 |
| `configs\dataset.yaml` | 数据集相对路径和类别名称 | 不需要 | 必须 | 建议保留 |
| `configs\factory.yaml` | 工厂摄像头、PLC、模型和路径参数 | 必须 | 不需要 | 不可删除 |
| `data\raw\images\` | 原始训练图片和 LabelMe JSON（不在本仓库中） | 不需要 | 必须 | 有备份后才可删除 |
| `data\raw\labels\` | 转换后的 YOLO Segmentation 标签（不在本仓库中） | 不需要 | 必须 | 有备份后才可删除 |
| `data\dataset\` | 划分后的 train/val/test 数据集（不在本仓库中） | 不需要 | 必须 | 可重新生成 |
| `runs\` | 每次训练的曲线、指标、图片和权重 | 不需要 | 用于检查训练效果 | 确认模型后可删除 |
| `outputs\` | 点击 SAVE 后生成的视频和 JSONL | 运行时自动创建 | 不需要 | 可删除 |
| `tests\` | PLC编码、路径和数据处理自动测试 | 建议保留 | 建议保留 | 不建议删除 |
| `docs\images\` | README 使用的图片 | 不需要 | 不需要 | README 需要，建议保留 |
| `pyproject.toml` | 项目安装、依赖和命令入口定义 | 必须 | 必须 | 不可删除 |
| `requirements.txt` | Python 依赖列表 | 必须 | 必须 | 不可删除 |
| `requirements-lock.txt` | Windows 上已验证的固定依赖版本 | 必须 | 建议使用 | 不可删除 |
| `README.md`、`README.zh-CN.md` | 英文和中文手册 | 必须 | 必须 | 不可删除 |
| `LICENSE` | AGPL-3.0 许可全文 | 保留 | 保留 | 不可删除 |
| `factory_tools\01_setup.bat` | 首次创建环境、安装依赖和测试 | 首次安装 | 可用 | 不可删除 |
| `factory_tools\02_camera_check.bat` | 只检查模型和摄像头 | 建议保留 | 不需要 | 不可删除 |
| `factory_tools\03_system_check.bat` | 只读检查模型、摄像头、PLC和DB11 | 建议保留 | 不需要 | 不可删除 |
| `factory_tools\04_start.bat` | 按工厂配置正式启动 | 必须 | 不需要 | 不可删除 |
| `.venv\` | 当前电脑的 Python 虚拟环境 | 本机需要 | 本机需要 | 可重建，禁止跨电脑复制使用 |

三个模型文件的区别：

```text
models\best.pt       验证集表现最好的正式模型，推理使用这个
runs\...\last.pt     最后一轮训练模型，不一定是效果最好的
yolo11n-seg.pt       官方预训练起点，不是本项目训练完成的模型
```

### 工厂电脑最少必须复制

```text
src\
models\best.pt
configs\factory.yaml
pyproject.toml
requirements.txt
requirements-lock.txt
README.zh-CN.md
factory_tools\
```

如果直接复制整个项目也可以，但 `.venv` 必须在工厂电脑重新创建。`data`、`runs`、`build` 和旧 `outputs` 不影响推理，可以不复制。

代码没有绑定任何电脑的绝对路径。手动启动前必须先进入项目根目录，保证 `models\best.pt` 等相对路径正确。
