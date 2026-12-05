# Hardware bring-up, 2 boards + 2 ext transmitters (role A, card A1.13)

This is the checklist for the demo layout: two ESP32s at the door corners and two ordinary devices as transmitters. Both boards are on USB to the SOC laptop; there is no relay.

| Corner (contract §9) | Device | id / slot |
|---|---|---|
| N0 NW (0,0) | ESP32-C6 mini, native USB (no Uno) | `ID 0`, door node |
| N1 NE (3,0) | laptop, Wi-Fi adapter on 802.11a/b/g | ext slot 1: `TX 1 <laptop mac>` on both boards |
| N2 SE (3,3) | phone hotspot (its channel; 1 since 2026-12-05 evening) | ext slot 2: `TX 2 <phone bssid>` on both boards |
| N3 SW (0,3) | ESP32-CAM through the Arduino Uno | `ID 3` |

The backend gets 5 links: `0-3` (ESP-NOW between the boards) and `0-1`, `0-2`, `1-3`, `2-3` (CSI from the laptop and the phone). There is no `1-2`: both ends are transmitters. What you measure goes to [hardware.md](hardware.md). Commands are for Windows PowerShell, from the repo root unless they say `firmware/`.

## 0. Before you start

- 1 USB A-B data cable (Uno) and 1 USB-A to USB-C data cable (C6). A charge-only cable shows no COM port.
- ESP-IDF v5.4 (card A0.1), from the "ESP-IDF PowerShell" shortcut.
- The ESP32-CAM is wired to the Uno: 5V, GND, U0TXD, U0RXD, IO0. The Uno's RESET is held to GND, so the Uno is only a USB-serial bridge.

## 1. Build (one binary per chip, same settings)

```powershell
cd firmware
idf.py -B build-demo-esp32c6 -D IDF_TARGET=esp32c6 -D SDKCONFIG=build-demo-esp32c6/sdkconfig -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.defaults.ext" build
idf.py -B build-demo-esp32   -D IDF_TARGET=esp32   -D SDKCONFIG=build-demo-esp32/sdkconfig   -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.defaults.ext" build
```

- `sdkconfig.defaults.ext` turns on ext mode (`BVL_EXT_TX_MODE`, 20 lines/s cap per transmitter).
- For the C6, ESP-IDF also reads `sdkconfig.defaults.esp32c6` by itself: console over native USB.
- Each build needs its own `SDKCONFIG` file. Without it, a `firmware/sdkconfig` left over from another build wins over the defaults.
- Radiowatch is not in this build (Kconfig: ext mode and radiowatch exclude each other). Scenario 7 stays a replay.

## 2. Flash and set the ids

**ESP32-C6 (N0), native USB:**

```powershell
idf.py -B build-demo-esp32c6 -p COM6 flash monitor     # COM from Device Manager; Ctrl+] leaves the monitor
```

Type `ID 0`, wait for the reboot, then `PING`: the answer is `LOG,0,I,PONG`.

**ESP32-CAM (N3), through the Uno:**

1. Connect IO0 to GND and press RST on the CAM.
2. Flash from `firmware/build-demo-esp32`:
   ```powershell
   python -m esptool --chip esp32 --port COM4 --baud 115200 --before no_reset --after no_reset write_flash "@flash_args"
   ```
3. Remove IO0 from GND and press RST.
4. Open a monitor at the console baud (921600 by default) and type `ID 3`, then `PING`: the answer is `LOG,3,I,PONG`.

- The first bring-up (2026-12-05) used CAM = node 0 and C6 = node 1: both ids must change.
- Never use `ID 1` or `ID 2`: those are the ext slots.
- **If it fails:** no COM port means a charge-only cable or a missing CH340 driver. Garbage on the CAM means a wrong baud. If the Uno bridge does not carry 921600 baud, rebuild the CAM with `CONFIG_ESP_CONSOLE_UART_BAUDRATE=115200` and use `RATE 20` on the C6 (see hardware.md "Delivery option").

## 3. Channel

The phone hotspot picks the channel (the old iPhone used 6; the phone used since the evening of 2026-12-05 is on 1). Read it on a laptop joined to the hotspot (`netsh wlan show interfaces`, line "Channel"), then send that channel to both boards, e.g.:

```
CH 1
```

`HB` lines show the channel as the 9th field. `config/room.yaml` `sensing.channel` follows it (card A1.14).

## 4. The laptop transmitter (N1)

1. Device Manager → Wi-Fi adapter → Advanced → Wireless mode = **802.11a/b/g**. Write down the old value and put it back after the event. The ESP32-CAM gets CSI only from legacy OFDM frames; on 802.11n it drops to about 0.3 lines/s.
2. Windows Wi-Fi settings → the hotspot network → **Random hardware addresses: off**, so the MAC stays the same after every reconnect.
3. Join the hotspot and start the traffic:
   ```powershell
   py tools\ext_tx.py --hz 50                # target: the default gateway (the hotspot)
   py tools\ext_tx.py --to <gateway>          # same, with the gateway written out (ipconfig "Default Gateway")
   ```
   It prints `sent=...` every 5 s. `send failed` means the laptop left the hotspot.

Measured: about 4 lines/s reach the CAM and 7 the C6, whatever `--hz` is.

## 5. Bind the transmitters (both boards)

On each board:

```
SEEN
TX 1 <laptop mac>
TX 2 <phone bssid>
TX
```

- `SEEN` lists the busiest transmitters on the channel: the laptop is the one sending the most, the phone's BSSID is its hotspot address.
- `TX` must list slot 1 and slot 2. The bindings are saved in NVS.
- **Every time the hotspot restarts, its BSSID changes**: run `SEEN` and redo `TX 2 <new bssid>` on BOTH boards. The laptop's MAC stays.
- Do not run `SEEN` while recording: it prints nearby MACs.

## 6. Check the links

```powershell
.venv\Scripts\python.exe tools\serial_stats.py --seconds 30 --min-rate 15 --links 0-3,0-1,0-2,1-3,2-3
```

`--links` comes with card A1.14. Without it, read the per-link rates in `sensing.html`.

Expected rates:

| Link | What | Lines/s |
|---|---|---|
| `0-3` | C6 <-> CAM, ESP-NOW | about 30 to 40 per direction (>= 20) |
| `0-1` | laptop -> C6 | about 7 |
| `0-2` | phone -> C6 | about 6 |
| `1-3` | laptop -> CAM | about 4 |
| `2-3` | phone -> CAM | about 1 to 3 |

Paste the measured rates into hardware.md "Throughput".

**If it fails:**
- An ext link at 0: check the binding (`TX`), the a/b/g setting and that `ext_tx.py` is running.
- A slow ext link: move the laptop closer. The cap is `BVL_EXT_MAX_HZ`.
- One board dead: fall back to the one-board ext star (#320, 3 transmitters).

## 7. Backend

Start the backend as in the README with both COM ports. `config/room.yaml` describes this layout (card A1.14). Then continue with A4.3 (foil), A6.3 and A7.3 (recordings).
