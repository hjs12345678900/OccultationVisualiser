"""Render selected display frames without encoding or changing saved analysis."""
from pathlib import Path
from PIL import Image


def preview_indices(timeline, contacts):
    """Return sorted timeline indices nearest the requested absolute UTC contacts."""
    return sorted({int(abs(timeline-time).argmin()) for time in contacts})


def prepare_preview_frames(stations, selections, indices):
    """Decode contact images while preserving the full export's fixed stretch.

    ``selections`` contains saved-curve row indices (or None) for each station
    at each full-timeline UTC. Include the first mapped row used by the full
    export even when it is absent from the contacts: automatic image levels
    must derive from exactly the same recorded image in previews and videos.
    Only pixel preparation changes; frame mapping and UTC audits stay intact.
    """
    for k, station in enumerate(stations):
        frames = station['frames']
        visible = [row[k] for row in selections if row[k] in frames.mapping]
        wanted = [selections[index][k] for index in indices]
        if visible:
            wanted.append(min(visible))
        frames.prepare(wanted)


def render_station_previews(panels, timeline, selections, output, contacts, *, preview_only=False):
    """Save PNG stages, contact sheet and cover; return JSON-safe file metadata.

    ``output`` supplies the filename stem, usually an intended MP4 path.
    Timeline values are absolute UTC datetime64 values and selections are
    saved-curve row indices. PNGs use the same panels and prepared pixels as
    video export. No codec is invoked and no encoded-video claims are made.
    """
    output = Path(output)
    chosen = preview_indices(timeline, contacts)
    preview_index = int(abs(timeline-contacts[1]).argmin())
    contact_height = round(panels.size[1]*640/panels.size[0])
    sheet = Image.new('RGB', (1280, contact_height*((len(chosen)+1)//2)), (9,13,22))
    preview = output.with_name(output.stem+'_preview.png')
    stages = []
    for cell, index in enumerate(chosen):
        image = panels.render(timeline[index], selections[index])
        path = output.with_name(output.stem+f'_stage_{index:04d}.png')
        image.save(path)
        sheet.paste(image.resize((640, contact_height), Image.Resampling.LANCZOS),
                    ((cell%2)*640, (cell//2)*contact_height))
        if index == preview_index:
            image.save(preview)
        stages.append(dict(path=str(path), timeline_index=index, utc=str(timeline[index])))
    contact = output.with_name(output.stem+'_contact.png')
    sheet.save(contact)
    return dict(preview=str(preview), contact_sheet=str(contact), stage_images=stages,
                preview_only=preview_only, rendered_preview_frames=len(chosen),
                preview_shape=list(panels.size))
