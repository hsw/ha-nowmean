# NowMean e-paper frame for Home Assistant

A custom integration that sends pictures to NowMean e-paper frames over Bluetooth LE. Home Assistant finds the
frame by its advertisement, shows its battery level, and offers one action, `nowmean.upload_image`, that
renders any picture from the media browser for the frame's panel and sends it.

The integration talks to the frame directly; no cloud, no vendor app, no account. It works with Home
Assistant's own Bluetooth adapter and, in principle, with ESPHome Bluetooth proxies (not tested yet).

## Supported frames

| Panel | Status |
|---|---|
| E6 (Spectra 6), 1024×600 | verified on hardware |
| E6, other sizes | expected to work (only the size differs), not verified |
| BWR, BWY, E4, E7, BW, BP | not supported yet: the frame is not offered for setup |

A frame that advertises a rotation other than 0°, or panel type A, is not offered either.

## Installation

Requires Home Assistant 2025.7 or later with a working Bluetooth adapter.

Through HACS: **HACS → ⋮ → Custom repositories**, add `https://github.com/hsw/ha-nowmean` as an
*Integration*, install **NowMean e-paper frame**, and restart Home Assistant.

By hand: copy `custom_components/nowmean` into your configuration's `custom_components` folder and restart.

## Setup

A frame in range shows up under **Settings → Devices & services → Discovered**; confirm it. Or add it with
**Add integration → NowMean e-paper frame** and pick it from the list. Nothing connects to the frame during
setup: everything the integration needs (panel, size, battery) is in its advertisement.

Entities:
- **Battery** and **Signal strength** (disabled by default), diagnostic;
- **Sync clock** (button) and **Memo** (text), see below.

## Clock and memo

The frame's small black-and-white screen shows a clock and the date, which the frame draws itself from its own
clock, and optionally a memo: a line or two of text under the clock. Setting them redraws only that screen,
never the picture.

- **Memo**: set the text (up to 120 characters; Latin and Cyrillic) and it is sent with the clock right away.
  A short text is drawn large on one line, a longer one on two lines, and what does not fit ends in "…".
  An empty memo hides the strip.
- **Sync clock** sets the frame's clock to Home Assistant's local time (and resends the memo).
- **Daily sync**: every day at 03:05 local time the integration sets the clock (with the memo), so it follows
  daylight saving changes. To turn it off, open the integration entry's **⋮ → System options** and switch off
  *Enable polling for changes*; you can then press **Sync clock** from your own automation instead:

  ```yaml
  triggers:
    - trigger: time
      at: "04:00:00"
  actions:
    - action: button.press
      target:
        entity_id: button.nm000001_sync_clock
  ```

Talking to the frame waits for it: a clock sync right after a picture waits until the frame has drawn it, and
the other way round.

## Sending a picture

```yaml
action: nowmean.upload_image
data:
  device_id: 0123456789abcdef0123456789abcdef
  image:
    media_content_id: media-source://media_source/local/poster.jpg
    media_content_type: image/jpeg
```

Options (under *Advanced options* in the UI):

| Field | Default | Meaning |
|---|---|---|
| `fit_mode` | `contain` | `contain`: the whole picture, centred on white; `cover`: fills the panel, the overflow cropped; `stretch`: ignores the aspect ratio; `crop`: no scaling, centre-cropped |
| `rotation` | `0` | turns the picture clockwise (0, 90, 180, 270) before fitting it |
| `dither_mode` | `burkes` | how the panel's six inks are mixed: `burkes`, `floyd_steinberg`, `atkinson`, `stucki`, `sierra`, `sierra_lite`, `jarvis_judice_ninke`, `ordered`, `dizzy` or `none` |
| `tone_compression` | `0` | squeezes the picture's brightness range into the panel's, in percent; `0` leaves it as it is |

The action returns how the upload went (`attempts`, `seconds`, `mtu`, `bytes`) when called with
`response_variable`.

What to expect:
- A full 1024×600 picture is 300 KB and takes 10 to 40 seconds over Bluetooth, depending on the link.
- The frame draws the picture after the link closes, which takes about 27 seconds; it cannot report when it
  is done. Another picture sent to the same frame within 35 seconds waits until then, because a picture sent
  while the frame is drawing is not drawn properly.
- The frame has no flow control: a lost packet makes it drop the link. A failed upload is retried once with
  every packet acknowledged (slower, more robust).

## Rendering

The picture is fitted to the panel and dithered onto the frame's six inks with
[`epaper-dithering`](https://github.com/OpenDisplay/epaper-dithering) (the library Home Assistant's
OpenDisplay integration uses; both its 6.x and 7.x work, and the integration takes whichever Home Assistant
already has), with the inks the vendor app uses and no tone step by default. White bars
around a picture (`contain`, `crop`) stay plain white. A picture sent from
[InkEasel](https://github.com/hsw/inkeasel), an Android TV app for the same frames, looks the same.

## Troubleshooting

- **Uploads fail or are slow.** The frame needs a solid link for the whole upload. A Raspberry Pi's built-in
  Bluetooth is weak, more so with Wi-Fi on at the same time; a USB Bluetooth adapter or moving Home Assistant
  closer helps. Enable debug logging to see each attempt:

  ```yaml
  logger:
    logs:
      custom_components.nowmean: debug
  ```

- **The frame is not discovered.** It must be advertising: while another app (the vendor app, InkEasel) is
  connected to it, it does not advertise.

## Development

```sh
uv venv -p 3.14 .venv && uv pip install -p .venv -r requirements_test.txt
.venv/bin/python -m pytest
```

`custom_components/nowmean/nowmean_ble` holds the protocol, rendering and upload code with no Home
Assistant imports; `tests/` covers it on its own, `tests/ha/` covers the integration with Home Assistant's
[`pytest-homeassistant`](https://pypi.org/project/pytest-homeassistant/). `scripts/test-ha-release.sh` runs the
same tests against an older Home Assistant release (by default the oldest supported, 2025.7) on Linux; CI runs
it for the oldest release on every push and for every release since 2025.7 weekly. `scripts/deploy.sh` copies the integration to a Home
Assistant host over ssh and restarts its container.

## Disclaimer

Not affiliated with or endorsed by the maker of NowMean frames. The protocol was worked out by observing
the frames. Use at your own risk.

## License

MIT
