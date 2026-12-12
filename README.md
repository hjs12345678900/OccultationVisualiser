# OccultationVisualiser

Create a video of an asteroid occultation with the measured light curve on the left and the corresponding camera frame on the right. Up to eight stations can share one UTC time axis. Start with the eight-frame FITS exercise below to see how a measurement is paired with its image.

[简体中文](README.zh-CN.md) · [Desktop downloads](https://github.com/hjs12345678900/OccultationVisualiser/releases/latest) · [Download the FITS tutorial](examples/fits-tutorial.zip)

## Start the app

**Desktop download (v1.22.1).** Choose the ZIP for your computer on the release page. It includes Python, the fonts and the encoder. This version supports FITS folders, UTC verification and MP4/GIF generation. [Download v1.22.1](https://github.com/hjs12345678900/OccultationVisualiser/releases/tag/v1.22.1)

| Platform | Open the application |
| --- | --- |
| Windows 10/11 x64 | Extract the entire Windows ZIP and open `OccultationVisualiser.exe`. Keep the adjacent `_internal` folder. |
| macOS 14+ | Choose **macOS-Apple-Silicon** for an M-series Mac or **macOS-Intel** for an Intel Mac. Extract the ZIP and open `OccultationVisualiser.app`. The macOS downloads are distributed without Apple notarization. |

**Source version (1.24.0).** Use this version for key-frame previews before encoding, selection of export formats, native analysis imports and report delivery. Download or clone this repository, open a terminal in the folder containing `launch.py` and use Python 3.13 with Tk. The package declares Python 3.11 or later.

**macOS**

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python launch.py
```

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe launch.py
```

If no window appears, run `python -m tkinter` using the same interpreter. A small Tk test window confirms the GUI runtime is available. The language picker at the top right changes the interface. **Export language** controls the captions on the generated media.

## Make your first video with a FITS sequence

Open the [FITS tutorial ZIP](examples/fits-tutorial.zip), choose **Download raw file** on GitHub, and extract it into a new folder. It contains a synthetic observation for practice. Keep these three items together.

| Item | Purpose |
| --- | --- |
| `curve.csv` | A PyMovie-format light curve with eight measurements in `signal-target` |
| `frames/` | Eight 2D FITS exposures of 0.20 s each |
| `project.json` | A ready-to-open station configuration for the same data |

**Shortcut in 1.24.0.** Choose **Open project**, select the extracted `project.json` and start at step 4. The manual route below also works in the v1.22.1 download.

1. In the main window, enter **Asteroid name** `FITS demo`, **Target star** `Demo star` and **Observation date UTC** `2026-01-15`. Use an **Animation sampling interval** of `0.2` seconds. For **Output folder**, choose a folder outside `frames/`, for example a new `exports` folder next to it.
2. Click **Add station**, enter a station name and choose **PyMovie / PyOTE** for **Photometry format**. Select `curve.csv` under **Light curve CSV / .pymovie / LC**. In the **Original frames** row, click **FITS folder…** and select `frames/`. Check the target count column is `signal-target` and the recorded exposure is 0.20 s (200 ms), then click **Save station**.
3. Choose **Full recording coverage**. The v1.22.1 desktop defaults to a window around disappearance (D) and reappearance (R). The practice project supplies only the measured curve, so select full coverage to use all eight samples. Select your **Export language**.
4. Click **Verify timestamps**. For this example, the log should report **8 samples; 8 mapped real images**. The first exposure starts at 12:00:00.000 UTC and lasts 0.20 s, so its midpoint on the display is 12:00:00.100 UTC. The star field and curve share that clock.
5. In **1.24.0**, click **Preview key frames** to inspect the curve and corresponding images. In the demo, frames 3 and 4 show a fainter target and lower measured counts. Under **Export formats**, choose MP4, GIF or both, then click **Generate**. In **v1.22.1**, click **Generate** directly after verification to create the MP4 and GIF.
6. Click **Open output folder**. Each desktop run has its own directory. In a generation run, the `media/` subfolder contains the animation and PNGs, `alignment_report.json` records curve/image matching, and `run.log` at the run root records progress. Use **Save project** to reuse your setup. In 1.24.0, a partially filled manual project can also be saved and edited later.

### Use your own observation

- **FITS images.** Choose a folder of `.fit`, `.fits` or `.fts` files with one 2D exposure per file. The selected image HDU in *each* file needs `EXPTIME` in seconds and an absolute UTC time in `DATE-AVG`, `DATE-OBS` or `DATE-BEG`. `DATE-AVG` is the exposure midpoint. The desktop treats `DATE-OBS` and `DATE-BEG` as exposure start. If present, `TIMESYS` must be `UTC`. Choose **FITS HDU** in **Advanced overrides** if the file contains multiple image HDUs. For a multi-plane cube, export a sequence carrying each plane’s recorded time.
- **Light curves and contacts.** Select **Tangra** for a Tangra CSV or a timed LC file, or **PyMovie / PyOTE** for PyMovie CSV and `.pymovie` v1. Check the selected target. To show a saved PyOTE fit, put `fit_metrics.txt` or `*.pyote_log.txt` in **Native PyOTE result TXT**. A processed `*.pyote.csv` belongs in the light-curve field. For C3/C4, select the saved curve and fit from the same reduction. The application displays the saved counts and contacts. [Curve and timing reference](docs/native_station_media.md)
- **Other image sources.** ADV2, SER, RAVF and Tangra LC target stamps are supported. For AVI, supply the curve frame ID corresponding to AVI frame zero and select the curve timestamp convention. AVI’s image timing comes from the curve. SER requires recorded exposure evidence or a measured exposure override. [AVI configuration example](examples/avi_explicit_frames.json)
- **Multiple stations.** Repeat **Add station** for each observer. A blank image is expected outside that station’s coverage. Use **D/R event windows** to show the measured event at each site or **Custom start/end UTC** to crop the plot. For an observation crossing midnight, supply the full following date on the end time. To add the optional shadow map, load one Occult prediction and enter each site's coordinates. [Four-station configuration](examples/four_stations.json) · [Example Occult prediction](examples/altona_20260912.occelmnt)
- **Noise diagnostics.** With a saved curve, click **Noise diagnostics** to inspect the recorded signal-to-noise ratio and the baseline estimate. A pairwise comparison uses the stations’ shared UTC coverage. [Diagnostic definitions](docs/native_station_media.md#baseline-snr-labels)

## Open a completed analysis in 1.24.0

1. Choose **Import analysis run…** and select the specific completed native reduction directory. This route takes a historical SER run or a current calibrated SER/ADV run. For a folder of FITS frames, use **Add station** as in the tutorial above.
2. Choose `raw` for the adopted curve in a current calibrated run. For a historical reduction, choose the saved `raw`, `C3` or `C4` result you intend to display. If the original recording moved, select its byte-identical copy in **Relocated recording**.
3. After import, check the station and target, choose a presentation range and run **Preview key frames**. The imported target, date and scientific settings are locked to the verified evidence. Save the project to retain your display settings. Import opens one reduction as a project; for several stations, add further stations manually or open an existing multi-station configuration. [Analysis input contract](docs/event_delivery_workflow.md#input-contract-and-boundaries)

## Generate a report and prepare station emails in 1.24.0

For a RASNZ workbook, gather the reviewed observation evidence JSON, the external `occultation_report.py` tool with its templates, and a Python interpreter that can run that tool. Choose an output folder outside the evidence and tool folders.

1. Open **Reports and delivery…**. Select your evidence file, report generator, Python interpreter and output folder. Click **Inspect missing fields**. Check the observation outcome and any supplied final D/R times.
2. Resolve required fields in the evidence file, inspect again and click **Generate and verify report**. Open the generated workbook for content review. Verification checks the original workbook format.
3. To prepare email files, open **Prepare delivery package…**. Select a reviewed station delivery manifest, the current report verifier, and an output location. Click **Build and verify package**, then **Open output folder**. Inspect the local EML files and workbook attachments before sending them yourself. [Report workflow and CLI examples](docs/event_delivery_workflow.md#reviewed-local-email-packages-v1240)

## Command-line workflows

The examples use the 1.24.0 source environment. Replace `extracted/project.json` with the actual path to the example or your completed project. On Windows, use `.\.venv\Scripts\python.exe` for `python` if the environment is inactive.

```sh
python launch.py --open-project extracted/project.json
python launch.py --media-config extracted/project.json --verify-only
python launch.py --media-config extracted/project.json --preview-only
python launch.py --media-config extracted/project.json --formats mp4 gif
```

Run `python launch.py --help` to list workflows. Each workflow has its own help, for example `python launch.py --import-analysis --help`. [Configuration fields](docs/native_station_media.md#configuration) · [Import and reporting commands](docs/event_delivery_workflow.md#command-line)

## If the output looks wrong

| Symptom | What to check |
| --- | --- |
| **0 mapped real images** | Compare **Curve UTC** and **Source UTC** in the log or `media/alignment_report.json`. For a CSV containing time-of-day only, use the recording’s actual UTC date. Check whether each timestamp denotes exposure start or midpoint. |
| The FITS folder is rejected | Inspect the image HDU’s `EXPTIME` and time keyword on each frame. Frame times must increase in the natural filename order. Keep exported media in a separate directory. |
| The target marker follows the wrong star | Confirm the selected PyMovie `signal-…` column and, for a moving target, supply its matching original tracking CSV. |
| A saved project reports changed evidence | Locate the original, byte-identical recording or reimport the completed reduction that produced the files you want to use. |
| The preview has frames but no video file | **Preview key frames** writes PNGs. Click **Generate** to write the selected animation formats in a new run directory. |
| The report is still a draft | Use **Inspect missing fields** on the evidence JSON and review the reported errors. A verified workbook and a reviewed email-package manifest are separate inputs in the delivery workflow. |

## Development

Run `python -m unittest discover -s tests -v` and `python launch.py --self-test` from an environment with the project installed. To build a standalone app, install `python -m pip install -e ".[build]"` and run `Build-Windows.bat` or `Build-Mac.command` on the target platform. The supported build runtime is Python 3.13 with Tcl/Tk 8.6. Apple Silicon source checkouts using ADV2 can run `python build_tools/prepare_adv_bundle.py`, then `PYTHONPATH=build_vendor python launch.py`. [Release history](CHANGELOG.md) · [Third-party licenses](THIRD_PARTY.md)
