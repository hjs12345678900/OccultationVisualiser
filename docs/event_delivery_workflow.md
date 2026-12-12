# Event delivery workflow — v1.24.0 development

This first implementation joins saved analysis, media presentation and the
existing report writer at their file interfaces. It does not execute or edit
PyMovie/PyOTE, recalibrate timestamps, refit contacts, or publish online.

## Desktop

1. **Open project** accepts CLI media JSON and editable desktop projects. **Save project** also saves an incomplete manual form, including stations whose recordings are still missing.
   **Import analysis run** accepts the exact completed native run directory,
   with raw/C3/C4 chosen explicitly for historical runs. Current calibrated
   native runs use raw (the adopted unnormalized export). A byte-identical
   relocated SER or calibrated-run ADV can be supplied.
2. Imported target/date and scientific station settings are read-only. Edit
   labels, colors, image brightness, video range, playback, language and formats.
   Source metadata and unknown config fields remain in the saved project.
3. **Preview key frames** performs the existing input/UTC checks and shows PNGs
   in the application. It decodes only selected images plus each station's first
   displayed image, retaining the full export's stretch reference.
4. **Generate** exports MP4, GIF or both into a new run. MP4-only skips GIF work;
   GIF-only uses a temporary MP4 internally. The result viewer opens previews
   and opens the selected MP4 or GIF in its system viewer.
5. **Reports and delivery** takes an existing report evidence JSON, the original
   report script, an interpreter and a separate output directory. It displays
   missing/invalid fields before starting a worker. Successful output is marked
   `format_verified`, `content_reviewed=false`, `submitted=false`.

The report dialog discovers the locally installed report skill when present;
otherwise select the portable tool explicitly. Frozen applications require a
separate Python interpreter for that external script. The current media event
is not automatically asserted to be the report's parent: select the correct
evidence JSON. CLI callers may supply explicit analysis references.

## Command line

Run with the existing Visualiser Python environment; no new dependency is needed.

```bash
python launch.py --import-analysis /path/to/completed-run \
  --mode raw --output-config /path/to/new-project.json \
  --output-root /path/to/media-deliveries
python launch.py --open-project /path/to/new-project.json
python launch.py --media-config /path/to/new-project.json --preview-only
python launch.py --media-config /path/to/new-project.json --formats mp4
python launch.py --report-delivery inspect /path/to/report-input.json
python launch.py --report-delivery generate /path/to/report-input.json \
  --tool /path/to/asteroid-occultation-reporting/scripts/occultation_report.py \
  --output-root /path/to/separate-report-deliveries \
  --analysis-ref /path/to/native_results.json
```

`--output-config` is exclusive and never overwrites a prior file. CLI export
format overrides do not rewrite the project. The original no-option CLI still
exports both MP4 and GIF; the new empty desktop defaults to English MP4.

## Input contract and boundaries

- Import requires completed status and metadata, native backend declarations,
  verified original recording identity, all required CSV columns, and matching
  frames/UTC. Approved presentation folders can reference a completed parent
  only when their raw CSV hashes match the saved parent link.
- Historical imports support the native start-timestamp, zero-offset SER
  contract. Current runs are detected by `roundtrip_verification.json` and
  consume its adopted exported CSV and reimport result, with their production
  hashes. The per-frame audit binds corrected display times to original frame
  IDs, raw source times and actual exposures. SER and ADV are supported, as are
  contiguous measured subsets and recordings crossing midnight. No scalar
  offset replaces a variable row/clock correction, and no correction is applied
  a second time. Exposure must have recorded/supplied evidence. Historical results
  whose exposure is only `median_frame_interval` are rejected with a missing
  evidence message; their files are not repaired or reinterpreted.
- Raw and C3/C4 curves retain their saved counts. Existing media readers recover
  saved D/R; no new timing fit is run. Explicit `no_event_found` can render full
  coverage without an overlay. It is not a confirmed miss. Partial D/R is rejected.
- `analysis_import.source_files` pins input paths, sizes and SHA-256. Changes
  after import fail execution before a new media directory is created. Final
  media run metadata rechecks every included source.
- Project/output protection resolves symlinks and rejects input paths, children
  of FITS source directories and adopted analysis run directories.
- RASNZ reports reuse the original six-sheet V4.1.2.G template and supplied
  corrected contacts. The adapter does not compute an exposure, add timing
  corrections, combine uncertainties or infer an outcome. The original writer
  and independent `verify` must both confirm format preservation.

## New implementation responsibilities

| Area | Modules |
| --- | --- |
| Data I/O and contracts | `import_analysis_run`, `validate_analysis_run`, `validate_import_identity`, `report_input`, `protect_observation_inputs` |
| Scientific core | Existing readers, time conventions, saved-fit interpretation and scientific upstream source remain unchanged |
| Pipelines | `make_station_media`, `project_cli`, `report_delivery`, `report_delivery_cli`, `launcher` |
| Presentation | `render_station_previews`, `encode_station_media`, desktop project/actions and dialogs |

## Validation and next stages

Tests cover canonical round trips, source changes, no-event rendering, source
identity and UTC, report input checks, original template preservation, independent
verification, output protection, format selection and preview/export pixel parity.
Current-run regressions additionally exercise variable per-frame calibration,
SER subsets, ADV nanosecond clocks, midnight, no-event results, relocation and
changed production artifacts. Their images retain original detector pixels and
their contact overlays retain the adopted reimport times.
Real Tamriko UoM_2 raw/C3/C4 imports and a key-frame export were checked locally.

This source branch supports one native analysis import per project. For a multi-station event, add stations manually or open an existing multi-station media configuration. Automatic report-field
assembly from an adopted event, IOTA-ES integration in the new dialog, the full
event delivery manifest, website staging/publishing and queue/resume are later
stages. Existing report tools and website deployment remain independently usable.
The Python source launcher is sufficient to try this iteration locally.


## Reviewed local email packages (v1.24.0)

```bash
python launch.py --report-delivery package /path/to/packet-input.json \
  --tool /path/to/asteroid-occultation-reporting/scripts/occultation_report.py \
  --output /new/station-email-delivery
```

This CLI delegates to the installed skill's `prepare-packet` command. The manifest schema
and attachment profile live in that skill's `references/report_delivery.md`.
It writes separate station EML/HTML files and Excel copies, even when a display
image combines two stations. It cannot send mail. It refuses stale report fields,
missing reviewed metadata or mismatching native output roles and records hashes.

Report preflight now supports explicit UNSURE and displays metadata warnings in
the existing report dialog (weather, observer, coordinates and OTA). Warnings do
not prevent making an incomplete workbook; reviewed packet creation is stricter.
Tool provenance includes the metadata helper and separate ZWO setup asset.

The desktop report window also opens the packet workflow. Select the reviewed
packet manifest, a destination and the report tool. For portable installations,
select the current independent validator (CLI `--validator`). Packaged applications
also require the external Python interpreter (CLI `--python`). Open the completed
folder to inspect the prepared EML files, workbook copies and delivery receipt.
