# Patchbay devices

Native (Nitro) devices for Bitwig Studio, loaded with [Patchbay](https://github.com/redtile21/patchbay-mods)'s
**Nitro Devices** framework. The companion mods and the source the devices are built from live in
[patchbay-mods](https://github.com/redtile21/patchbay-mods).

| Pack | Version | What it is | Download |
|---|---|---|---|
| [EB BlackStrip](EB%20BlackStrip/) | 0.9.0 | Channel strip: six swappable slots, nine processing units, character stage, loudness metering and gain match, plus EB Visualizer. Needs the mod **EB Strip Console**. | [EB-BlackStrip-0.9.0.zip](releases/EB-BlackStrip-0.9.0.zip) |

![EB BlackStrip](EB%20BlackStrip/images/strip.png)

## Installing a pack

1. Download the pack's ZIP and unpack it somewhere permanent (or clone this repository).
2. In Patchbay, open **Device Folders** under Tools and add the pack's `Devices` folder. Make sure the framework
   **Nitro Devices** is ticked.
3. If the pack has presets, copy its `Presets/<pack>` folder into your Bitwig library's presets folder
   (`~/Documents/Bitwig Studio/Library/Presets/` by default).
4. Install the pack's companion mod, if it has one (see the pack's README), then press **Load** in Patchbay.

Each pack's README lists the Bitwig versions it was built and tested with. EB BlackStrip 0.9.0: Bitwig Studio 6.1.7
on macOS. Its mod, `eb-strip-console-0.9.0.zip`, is in
[patchbay-mods/channel-strip/releases](https://github.com/redtile21/patchbay-mods/tree/main/channel-strip/releases).

## License

GPL-3.0.
