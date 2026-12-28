# Retro Speech for Home Assistant

Fourteen early-90s British character voices for Home Assistant's voice assistants and announcements.
The speech is made on your own machine by a small formant synth. It needs no cloud service, no model download, no add-on
and no extra Python packages, so it works on every kind of Home Assistant installation.

It is a port of the RetroSpeech engine for Unity, and the voices are the same.

## Install

It needs Home Assistant 2025.10 or newer.

### From the Marketplace (Home Assistant 2026.11 or newer)

1. Go to **Settings > Marketplace** and choose **Add from link**.
2. Enter `https://github.com/LaundryLineStudio/RetroSpeech-HomeAssistant` and choose **Add**. Home Assistant asks you to
   connect a GitHub account the first time you add a repository this way.
3. Open **Retro Speech** in the list, choose **Install**, then restart Home Assistant.

### With HACS (older versions)

1. In HACS, open the three-dot menu and choose **Custom repositories**.
2. Add `https://github.com/LaundryLineStudio/RetroSpeech-HomeAssistant` with the type **Integration**.
3. Find **Retro Speech** in HACS, choose **Download**, then restart Home Assistant.

### By hand

1. Copy the `custom_components/retro_speech` folder into the `custom_components` folder next to your `configuration.yaml`
   (create that folder if there isn't one). The Samba, File editor or Studio Code Server add-ons can all do this.
2. Restart Home Assistant.

### Set up

[![Add Retro Speech to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=retro_speech)

1. Use the button above, or go to **Settings > Devices & services > Add integration** and choose **Retro Speech**.
   Then pick a default voice.
2. Go to **Settings > Voice assistants**, open your assistant, and set **Text-to-speech** to **Retro Speech**.
   Then choose the voice. Each assistant can have a different one.

## Voices

| Voice | Character |
|---|---|
| `butler` | Posh, deep and measured |
| `duchess` | Posh, high and fluttery |
| `vicar` | Gentle and sing-song |
| `urchin` | Cockney |
| `captain` | West Country sea dog |
| `crone` | Old hedge witch |
| `highlander` | Scottish |
| `millworker` | Yorkshire |
| `bard` | Welsh |
| `rogue` | Irish |
| `troll` | Huge and slow |
| `sprite` | Tiny and quick |
| `ghost` | Whispering |
| `automaton` | Clockwork monotone |

## Announcements

```yaml
action: tts.speak
target:
  entity_id: tts.retro_speech
data:
  media_player_entity_id: media_player.kitchen
  message: "Dinner is served."
  options:
    voice: butler
    speed: 0.9   # 0.5 to 2, optional
    pitch: 1.0   # 0.5 to 2, optional
```

Tags inside the message can switch character and timing:

```yaml
message: "[voice:butler] A visitor, madam. [voice:duchess] At this hour? [pause:400] Send them away!"
```

| Tag | Effect |
|---|---|
| `[voice:ghost]` | Switch character |
| `[pitch:1.2]` | Pitch multiplier from here on |
| `[rate:0.8]` | Speed multiplier from here on |
| `[pause:400]` | Silence in milliseconds |
| `[ph:H AX L 'OW]` | Exact phonemes |

## Fixing a pronunciation

Open the integration's **Configure** dialog and add one word per line, either respelled or as phonemes in capitals:

```
Siobhan = shivawn
Grimsby = G R 'IH M Z B IY
```

The phoneme names are in `engine/phonemes.py`. Home Assistant keeps recordings of announcements, so run the
`tts.clear_cache` action to hear a change in something it has said before.

## Limits

- English only.
- The voices are meant to sound like 1992. Use short, plain sentences when it matters that everyone understands.

## Development

`engine/` doesn't import Home Assistant, so it can be run on its own. Pushing to GitHub runs the Marketplace (HACS) and Home Assistant
validation checks. To release an update, raise `version` in `manifest.json` and publish a GitHub release with the same
number.

The pronunciation lexicon is derived from the CMU Pronouncing Dictionary (see
`custom_components/retro_speech/engine/LICENSE-CMUDICT.txt`).
