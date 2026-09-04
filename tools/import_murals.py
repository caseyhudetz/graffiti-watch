#!/usr/bin/env python3
"""Pull GPS and timestamps out of mural photos and merge them into murals.json.

Run it after every walk:

    python3 tools/import_murals.py

It reads every image in photos/, works out where and when each one was shot,
and adds an entry to murals.json for any photo it has not seen before. Entries
you have already edited by hand are left alone apart from their coordinates,
so you can run it as often as you like.

JPEG works with no dependencies at all. HEIC (the iPhone default) needs
either `pip install pillow-heif` or the phone set to Settings > Camera >
Formats > Most Compatible, which shoots JPEG instead.
"""

import json
import os
import re
import struct
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHOTO_DIR = os.path.join(ROOT, "photos")
DB_PATH = os.path.join(ROOT, "murals.json")

JPEG_EXT = {".jpg", ".jpeg"}
OTHER_EXT = {".heic", ".heif", ".png", ".tif", ".tiff", ".webp"}

# EXIF tags we care about, by their numeric id.
TAG_EXIF_IFD = 0x8769
TAG_GPS_IFD = 0x8825
TAG_DATETIME_ORIGINAL = 0x9003
TAG_DATETIME = 0x0132
GPS_LAT_REF, GPS_LAT, GPS_LNG_REF, GPS_LNG = 0x0001, 0x0002, 0x0003, 0x0004

TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


# ---------------------------------------------------------------- exif reading

def _exif_blob(path):
    """Return the raw TIFF block from a JPEG's APP1 segment, or None."""
    with open(path, "rb") as fh:
        if fh.read(2) != b"\xff\xd8":
            return None
        while True:
            head = fh.read(2)
            if len(head) < 2 or head[0] != 0xFF:
                return None
            marker = head[1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                continue
            if marker == 0xDA:          # start of scan, no EXIF before it
                return None
            size = struct.unpack(">H", fh.read(2))[0] - 2
            body = fh.read(size)
            if marker == 0xE1 and body[:6] == b"Exif\x00\x00":
                return body[6:]


def _read_ifd(blob, offset, endian, want):
    """Read one IFD, returning {tag: value} for the tags listed in `want`."""
    out = {}
    if offset + 2 > len(blob):
        return out
    count = struct.unpack(endian + "H", blob[offset:offset + 2])[0]
    for i in range(count):
        at = offset + 2 + i * 12
        if at + 12 > len(blob):
            break
        tag, typ, n = struct.unpack(endian + "HHI", blob[at:at + 8])
        if tag not in want:
            continue
        size = TYPE_SIZES.get(typ, 0) * n
        if size == 0:
            continue
        data_at = at + 8
        if size > 4:
            data_at = struct.unpack(endian + "I", blob[at + 8:at + 12])[0]
        chunk = blob[data_at:data_at + size]
        if len(chunk) < size:
            continue
        if typ == 2:                                    # ASCII
            out[tag] = chunk.split(b"\x00")[0].decode("ascii", "replace")
        elif typ == 5:                                  # rational
            vals = []
            for k in range(n):
                num, den = struct.unpack(endian + "II", chunk[k * 8:k * 8 + 8])
                vals.append(num / den if den else 0.0)
            out[tag] = vals
        elif typ in (3, 4):                             # short / long
            fmt = "H" if typ == 3 else "I"
            out[tag] = list(struct.unpack(endian + fmt * n, chunk))
        else:
            out[tag] = chunk
    return out


def _dms(vals, ref):
    if not vals or len(vals) < 3:
        return None
    deg = vals[0] + vals[1] / 60.0 + vals[2] / 3600.0
    return -deg if str(ref).upper() in ("S", "W") else deg


def read_jpeg_exif(path):
    """(lat, lng, shot_at) from a JPEG using nothing but the standard library."""
    blob = _exif_blob(path)
    if not blob or len(blob) < 8:
        return None, None, None
    endian = "<" if blob[:2] == b"II" else ">"
    first = struct.unpack(endian + "I", blob[4:8])[0]

    root = _read_ifd(blob, first, endian,
                     {TAG_EXIF_IFD, TAG_GPS_IFD, TAG_DATETIME})
    lat = lng = shot = None

    gps_off = root.get(TAG_GPS_IFD)
    if gps_off:
        g = _read_ifd(blob, gps_off[0], endian,
                      {GPS_LAT_REF, GPS_LAT, GPS_LNG_REF, GPS_LNG})
        lat = _dms(g.get(GPS_LAT), g.get(GPS_LAT_REF, "N"))
        lng = _dms(g.get(GPS_LNG), g.get(GPS_LNG_REF, "E"))

    exif_off = root.get(TAG_EXIF_IFD)
    if exif_off:
        e = _read_ifd(blob, exif_off[0], endian, {TAG_DATETIME_ORIGINAL})
        shot = e.get(TAG_DATETIME_ORIGINAL)
    shot = shot or root.get(TAG_DATETIME)
    return lat, lng, shot


def read_with_pillow(path):
    """Fallback for HEIC and anything else, when Pillow is installed."""
    try:
        from PIL import Image
    except ImportError:
        return None, None, None
    try:
        import pillow_heif                      # noqa: F401
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    try:
        img = Image.open(path)
        raw = img.getexif()
    except Exception:
        return None, None, None

    shot = raw.get(TAG_DATETIME)
    lat = lng = None
    try:
        sub = raw.get_ifd(TAG_EXIF_IFD)
        shot = sub.get(TAG_DATETIME_ORIGINAL, shot)
    except Exception:
        pass
    try:
        g = raw.get_ifd(TAG_GPS_IFD)
        if g:
            lat = _dms(g.get(GPS_LAT), g.get(GPS_LAT_REF, "N"))
            lng = _dms(g.get(GPS_LNG), g.get(GPS_LNG_REF, "E"))
    except Exception:
        pass
    return lat, lng, shot


def shot_iso(raw):
    """EXIF writes '2026:09:04 14:22:31'. Turn it into something ISO-ish."""
    if not raw:
        return None
    m = re.match(r"(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2}):(\d{2})", str(raw))
    if not m:
        return None
    y, mo, d, h, mi, s = m.groups()
    return "%s-%s-%sT%s:%s:%s" % (y, mo, d, h, mi, s)


# ------------------------------------------------------------------- the merge

def load_db():
    if not os.path.exists(DB_PATH):
        return {"murals": []}
    with open(DB_PATH) as fh:
        db = json.load(fh)
    db.setdefault("murals", [])
    return db


def next_id(existing):
    used = {m.get("id", "") for m in existing}
    n = 1
    while "m-%03d" % n in used:
        n += 1
    return "m-%03d" % n


def main():
    if not os.path.isdir(PHOTO_DIR):
        sys.exit("No photos/ directory. Create it and drop your mural photos in.")

    db = load_db()
    murals = db["murals"]
    by_photo = {m["photo"]: m for m in murals if m.get("photo")}

    files = sorted(f for f in os.listdir(PHOTO_DIR)
                   if os.path.splitext(f)[1].lower() in JPEG_EXT | OTHER_EXT)
    if not files:
        sys.exit("photos/ is empty. Nothing to import.")

    added, updated, no_gps, unreadable = [], [], [], []

    for name in files:
        rel = "photos/" + name
        path = os.path.join(PHOTO_DIR, name)
        ext = os.path.splitext(name)[1].lower()

        if ext in JPEG_EXT:
            lat, lng, raw = read_jpeg_exif(path)
        else:
            lat, lng, raw = read_with_pillow(path)
            if lat is None and lng is None and raw is None:
                unreadable.append(name)
                continue

        if lat is None or lng is None:
            no_gps.append(name)

        entry = by_photo.get(rel)
        if entry is None:
            entry = {
                "id": next_id(murals),
                "photo": rel,
                "title": "",
                "artist": "",
                "org": "",
                "addr": "",
                "lat": round(lat, 6) if lat else None,
                "lng": round(lng, 6) if lng else None,
                "painted": "",
                "conf": "unknown",
                "surveyed": shot_iso(raw) or "",
                "notes": "",
            }
            murals.append(entry)
            by_photo[rel] = entry
            added.append(name)
        else:
            # Coordinates come from the camera and are refreshed every run.
            # Everything else is yours once you have touched it.
            if lat is not None and lng is not None:
                before = (entry.get("lat"), entry.get("lng"))
                entry["lat"], entry["lng"] = round(lat, 6), round(lng, 6)
                if before != (entry["lat"], entry["lng"]):
                    updated.append(name)
            if not entry.get("surveyed"):
                entry["surveyed"] = shot_iso(raw) or ""

    murals.sort(key=lambda m: m.get("id", ""))
    with open(DB_PATH, "w") as fh:
        json.dump(db, fh, indent=2)
        fh.write("\n")

    print("%d photo%s in photos/" % (len(files), "" if len(files) == 1 else "s"))
    if added:
        print("  added    %d" % len(added))
    if updated:
        print("  moved    %d (coordinates refreshed)" % len(updated))
    if no_gps:
        print("  NO GPS   %d: %s" % (len(no_gps), ", ".join(no_gps[:6])))
        print("           Location was off, or something stripped the EXIF on the")
        print("           way over. Set lat/lng by hand in murals.json.")
    if unreadable:
        print("  UNREAD   %d: %s" % (len(unreadable), ", ".join(unreadable[:6])))
        print("           HEIC needs `pip install pillow-heif`, or shoot JPEG")
        print("           (Settings > Camera > Formats > Most Compatible).")

    need_date = [m for m in murals if not m.get("painted")]
    if need_date:
        print("\n%d mural%s still needs a painted date:"
              % (len(need_date), "" if len(need_date) == 1 else "s"))
        for m in need_date[:12]:
            print("  %s  %s" % (m["id"], m.get("photo") or m.get("addr") or ""))
        print("\nThe photo timestamp is when YOU walked past, not when it was")
        print("painted. Drag the Street View time slider on that corner until the")
        print("wall goes blank, and use the capture either side of the change.")
        print("Set conf to day, month or year depending on how tight you got it.")

    print("\nWrote %s" % os.path.relpath(DB_PATH, ROOT))


if __name__ == "__main__":
    main()
