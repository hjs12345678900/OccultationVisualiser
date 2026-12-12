# OccultationVisualiser · 中文使用教程

OccultationVisualiser 把已保存的掩星光变曲线与原始影像按 UTC 对齐。动画左侧显示光变和当前时刻，右侧显示对应的星场。可以同时比较 1–8 个站点，输出 MP4、GIF 和 PNG 预览图。

[English](README.md) · [下载 v1.22.1 桌面版](https://github.com/hjs12345678900/OccultationVisualiser/releases/tag/v1.22.1) · [下载 FITS 教程示例](examples/fits-tutorial.zip)

## 选择版本并启动

第一次使用，下载 **v1.22.1 桌面版**即可完成下面的 FITS 教程。软件包自带运行环境、字体和编码器。**1.24.0 源码版**另提供编码前关键帧预览、导入已有归算、单独导出 MP4 或 GIF，以及报告交付。

| 你的系统 | 下载后怎样打开 |
| --- | --- |
| Windows 10/11 x64 | 完整解压 `OccultationVisualiser-Windows-x64.zip`，打开 `OccultationVisualiser.exe`，将 `_internal` 留在程序旁边。 |
| macOS 14+，Apple Silicon（M 系列） | 解压 `OccultationVisualiser-macOS-Apple-Silicon.zip`，打开 `OccultationVisualiser.app`。 |
| macOS 14+，Intel | 解压 `OccultationVisualiser-macOS-Intel.zip`，打开 `OccultationVisualiser.app`。 |

macOS 下载包尚未经过 Apple 公证。打开程序后，右上角的 **界面语言 / UI language** 可以切换到中文；事件表单里的 **输出视频语言** 单独设置成品字幕。

## 用一站 FITS 序列和光变曲线制作第一个视频

先下载并解压 [FITS 教程示例](examples/fits-tutorial.zip)。在 GitHub 的 ZIP 文件页面点击 **Download raw file** 即可下载。`frames/` 里有 8 张模拟 FITS，`curve.csv` 保存同一目标的 8 个测光样本。它们是练习数据。另建一个输出文件夹，例如 `FITS-demo-output`，放在 `frames/` 外面。用自己的观测时，将下面的示例值换成相应文件与观测信息即可。

1. **填写事件。** 在主窗口把 **小行星名称** 填为 `FITS demo`，**目标星** 填为 `Demo star`，**观测日期 UTC** 填为 `2026-01-15`，**动画采样间隔（秒）** 填 `0.2`。选择刚建的输出文件夹。实际观测应填写曲线首个样本所在的 UTC 日期。
2. **添加曲线和星场。** 点击 **添加站点**，为站点起名，例如 `Demo`。在 **文件与自动读取** 页将 **测光来源** 设为 `PyMovie / PyOTE`，在 **光变 CSV / .pymovie / LC** 选择 `curve.csv`，确认目标列为 `signal-target`。在 **原始影像** 一行点击 **FITS 文件夹…**，选择整个 `frames/`。示例使用曝光开始时刻，每张 FITS 的 `EXPTIME` 为 0.20 秒。保持曝光自动读取，点击 **保存站点**。
3. **核对时标。** 把 **显示时间范围** 设为 **完整录制范围**。v1.22.1 默认按 D/R 截取，示例没有提供 D/R，需要切换这项设置。点击 **核验时间戳**。示例应有 **8 个样本、8 张影像匹配**。要核对精确数值，打开此次任务的 `media/alignment_report.json`，该站应显示 `"samples": 8` 和 `"matched_images": 8`。
4. **检查画面。** 在 **1.24.0**，点 **预览关键帧**，检查光变低谷是否对应较暗的中心目标。示例第 3、4 号帧的目标信号最低，第 5 号帧恢复亮度（帧号从 0 开始）。在 **v1.22.1**，直接进行下一步，生成后在结果目录查看 PNG。
5. **生成视频。** 在 **1.24.0** 的 **输出格式** 中选 MP4、GIF 或两者。点击 **生成动画**，完成后点 **打开结果文件夹**，成品在本次运行的 `media/` 中。v1.22.1 生成 MP4 和 GIF。每次核验、预览或生成各有一个运行目录，请打开与该操作对应的目录。

用 **1.24.0** 快速体验时，也可以点 **打开项目**，选择示例解压目录内的 `project.json`，直接从第 3 步开始。**保存项目** 可保存手工项目的填写进度，之后可继续修改站点、影像和曝光。

### 换成自己的 FITS 时

- 每张影像使用一张二维 FITS，目录支持 `.fit`、`.fits` 和 `.fts`。图像所在 HDU 的头部应含 `EXPTIME`（秒），以及 `DATE-AVG`、`DATE-OBS`、`DATE-BEG` 中的一个 UTC 时标。若写有 `TIMESYS`，其值须为 `UTC`。包含多个图像 HDU 的文件，在站点的 **高级覆盖（可选）** 页填写 **FITS HDU（可选）**。
- 软件优先读取 `DATE-AVG` 作为曝光中点。桌面流程按曝光开始解释 `DATE-OBS` 或 `DATE-BEG`，加半次曝光后匹配。示例首帧的 `DATE-OBS` 为 `2026-01-15T12:00:00.000`，`EXPTIME` 为 0.20 秒，对齐的中点是 `12:00:00.100 UTC`。三维 FITS 时间立方体要先导出为带独立时标的逐帧二维序列。
- Tangra 用户把 **测光来源** 设为 `Tangra` 并选择导出的 CSV，软件读取目标 1。PyMovie 用户可选 CSV 或原生 `.pymovie` v1，核对 `signal-<目标孔径名>`。如需标出恒星消失（D）和复现（R），在 **PyOTE 原生结果 TXT** 一栏选择相应的 `fit_metrics.txt` 或 `*.pyote_log.txt`。完整录制范围可以不填 D/R。
- 重复 **添加站点** 即可同步多站。每站使用自己的曲线和原片，统一按绝对 UTC 显示。只要某站当前没有覆盖，该站画面就会留空。站点坐标和预测元素供阴影地图、路径排序等选项使用，单站练习可以留空。

## 打开自己的项目或已有归算

| 手头已有的材料 | 入口 |
| --- | --- |
| 曲线加 FITS 序列、原始录像或带目标小图的 Tangra LC | **添加站点**。FITS 用文件夹按钮，录像选对应的原片。 |
| 之前保存的桌面项目，或已有的 CLI 多站媒体配置 | **打开项目**。CLI 配置需要 1.24.0，示例里的 `project.json` 就是这种配置。 |
| 上游流程已完成的原生归算目录，包含状态、配置、分析输出和原片校验记录 | 在 **1.24.0** 点 **导入已有归算…**。历史流程支持 SER，当前标定流程支持 SER、ADV。 |

导入原生归算时，选择那一次已完成的运行目录。当前标定流程选 `raw`，历史流程选择当时实际保存的 `raw`、`C3` 或 `C4` 结果。原片迁移后，在 **原片新位置（可留空）** 选择内容相同的文件。导入成功后，站点出现在主窗口，目标、日期、曝光、时标及拟合记录取自归算结果。可以修改展示名称、色彩和亮度，再预览和导出。

每次导入会打开一个项目。多个独立归算需要合成同一事件时，可逐站手工添加输入，或打开准备好的多站配置。配置模板使用示例路径，请先替换为自己的文件。[单站模板](examples/native_single.json) · [四站模板](examples/four_stations.json) · [归算导入格式与校验](docs/event_delivery_workflow.md)

## 生成报告与测站邮件包（1.24.0）

1. **准备依据。** 备好本次观测的报告依据 JSON，包括事件和目标、观测覆盖时间、观测结论。阳性观测还需要已复核的最终 D/R。媒体项目 JSON 与报告依据有各自的用途，报告窗口中要选对应观测的依据文件。
2. **生成工作簿。** 点击 **报告与交付…**，选择 **已有报告依据 JSON**、原始报告工具 `occultation_report.py`、能运行该工具的 Python，以及独立输出目录。输出位置应在依据文件和报告工具目录之外。点 **检查缺项**，按提示补全资料，再点 **生成并校验报告**。显示原始格式校验通过后，打开生成的 RASNZ Excel 核对内容。
3. **按站打包。** 已有审阅过的站点交付清单时，在同一窗口点 **准备交付包…**，选择清单 JSON、当前验证脚本和保存位置，点 **打包并验证**。完成后点 **打开结果文件夹**，逐站检查 EML、附件和工作簿，再自行发送。[报告输入与交付流程](docs/event_delivery_workflow.md)

## 常见问题

| 遇到的情况 | 可以怎样检查 |
| --- | --- |
| `0 mapped real images`，或某站画面整段空白 | 先比较 `media/alignment_report.json` 中同一站的曲线与原片起止 UTC。检查观测日期、曲线和原片是否对应，再核对曝光开始或中点约定。 |
| 曝光读取失败 | FITS 应逐帧检查图像 HDU 的 `EXPTIME`。SER 的帧间隔与曝光是两个量，应查对应 CameraSettings、快门记录或有依据的曝光覆盖值。 |
| 有曲线和图像，但看不到 D/R | 完整录制范围可以只有光变。要显示 D/R，请选对该目标的 PyOTE 结果，或在高级设置填入两端已测时刻。只有全程未检出事件的拟合结果时，需要结合观测证据判断结论。 |
| AVI 无法通过核验 | 在站点编辑器选择 CSV 的时标基准，并填写 AVI 第 0 帧所对应的曲线帧号。AVI 的绝对时间取自保存的曲线，原始帧顺序须保留。 |
| 影像太暗，或目标标记偏离 | 在站点编辑器的 **影像亮度** 页调整拉伸。若标记偏离，检查目标列、跟踪 CSV 或目标 X/Y。 |
| 想检查噪声或查看阴影路径 | **噪声诊断** 可单独读取已保存的曲线，按 `B/σB` 检查信噪比。地图可在主窗口启用，需选对应事件的 Occult 预测元素；填经纬度的站点会显示在图上。 |

关于 ADV2、SER、RAVF、AVI、Tangra LC、PyMovie 原生文件、时间约定与同步阴影地图，可查阅[站点配置参考](docs/native_station_media.md)。桌面任务的 `run.log` 记录错误，`media/run_metadata.json` 保存输入校验信息和运行版本。

## 从源码运行 1.24.0

准备带 Tk 的 Python（最低 3.11，推荐本项目构建使用的 3.13）。下载仓库源码、解压或克隆后，在含 `launch.py` 的目录执行以下命令。首次安装依赖需要联网。

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python launch.py
```

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe launch.py
```

如果希望使用命令行，先在 macOS / Linux 终端运行 `source .venv/bin/activate`，或在 Windows PowerShell 运行 `.\.venv\Scripts\Activate.ps1`。也可以将下方的 `python` 直接换成上一步使用的虚拟环境解释器。将 `project.json` 换成解压后的示例配置路径或自己的完整项目路径。

```bash
python launch.py --media-config project.json --verify-only
python launch.py --media-config project.json --preview-only
python launch.py --media-config project.json --formats mp4 gif
```

Apple Silicon 从源码读取 ADV2 时，可在虚拟环境运行 `python build_tools/prepare_adv_bundle.py`，再用 `PYTHONPATH=build_vendor python launch.py` 启动。开发者可运行 `python -m unittest discover -s tests` 及 `python launch.py --self-test`。版本变化与第三方许可见[更新记录](CHANGELOG.md)和[依赖许可](THIRD_PARTY.md)。
