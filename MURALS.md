# Cataloguing the murals

The question this is trying to answer: **when a mural goes up, do graffiti
removal requests around it fall?**

Two sources feed the map.

- **The city's [Mural Registry](https://data.cityofchicago.org/Historic-Preservation/Mural-Registry/we8h-apcf)**
  (`we8h-apcf`), fetched live in the browser and clipped to the ward outline.
  It is authoritative, but registration is voluntary, so it undercounts, and
  `Year Installed` is the only date it carries.
- **`murals.json`**, the walking survey. Photographs, real addresses, tighter
  dates. Where both describe the same wall, within 25 metres, they merge into
  one entry: the survey wins, and the registry only fills fields left blank.

## After a walk

1. Copy the photos into `photos/`.
2. `python3 tools/import_murals.py`
3. Open `murals.json` and fill in what the camera could not know.

The importer reads GPS and the timestamp straight out of each photo's EXIF and
adds an entry for anything it has not seen before. Re-running it is safe: it
refreshes coordinates from the camera and leaves everything you have typed
alone.

Shoot with location services on, and get the photos off the phone by something
that preserves EXIF. AirDrop and a USB cable are fine; most messaging apps
strip it. JPEG needs no dependencies. HEIC, the iPhone default, needs
`pip install pillow-heif` — or set Settings → Camera → Formats → Most
Compatible and the phone shoots JPEG instead.

## Fields you fill in by hand

| Field | Notes |
|---|---|
| `painted` | `YYYY-MM-DD`. **Not** the day you walked past. |
| `conf` | `day`, `month`, `year` or `unknown` — how tight that date really is. |
| `title`, `artist`, `org` | Blank is fine. The registry fills these where it can. |
| `notes` | Surface, condition, anything worth remembering. |

`painted` is the one that matters, because it is what puts the mural on the
timeline. A mural with no date still shows on the map and in the catalogue,
flagged, but stays off the timeline entirely — there is no honest place to put
it.

### Finding a painted date

- **Street View history.** Open the mural on the map, hit Street View, and drag
  the time slider until the wall goes blank. The captures either side bracket
  the install. This works for anything on a drivable street, registered or not,
  and is usually good to within a couple of months.
- **The artist's Instagram**, which is normally within days of completion.
- **The Lakeview East Chamber and SSA #27.** They fund this work and keep real
  dates. Better than the registry, and they are the audience for the answer.

## Reading the before and after

Each mural gets counts of graffiti removal requests within 100 metres for the
year before and the year after it went up, drawn from a six-year pull of the
311 record kept separately from the two-year window the rest of the page runs
on. Alongside it sits the change across the whole ward over the very same
weeks.

**Look at the two together.** The single wall's number means nothing on its
own, for one dominant reason: murals go up on walls that have just had a bad
year, and those walls improve on their own. That is regression to the mean, and
it will hand you a large fake effect if you let it. If the wall fell 70% while
the ward fell 40%, the honest claim is about the 30-point gap, not the 70.

Three things this still does not control for, worth saying out loud before
anyone leans on the numbers:

- **Site selection.** The proper comparison is against walls that were just as
  chronic and did not get a mural. The Hotspots tab already picks those out.
- **Reporting is not incidence.** 311 counts who is looking. A mural may cut
  reports because people stop reading the wall as blighted.
- **Small numbers.** With a dozen or two murals this is directional evidence
  and case studies, not significance. That is genuinely enough to argue from,
  as long as it is not dressed up as more.
