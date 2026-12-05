# Hardware (role A)

Filled in by hand during setup (cards A0.1, A0.4, A1.10, A4.3, A7.4). Empty cells = not checked yet.

## Boards

2-board layout (card A1.13, decision #344): the team has exactly two ESP32s. Both run the same demo settings (`sdkconfig.defaults.ext`), one build per chip. Corners as contract §9.

| Label | Chip | Flash/PSRAM | USB bridge (CP210x/CH340/native) | MAC | COM port | Notes |
|---|---|---|---|---|---|---|
| N0 | ESP32-C6FH4 (ESP32-C6 Super Mini) | 4 MB flash / no PSRAM | native USB-Serial-JTAG (VID 303A:1001) | e4:b3:23:a2:f6:f8 | COM6 | NW corner, `ID 0`, door node. Needs the #345 C6 fixes (11b/g/n, legacy CSI, USB buffer 4096). Console over USB: `sdkconfig.defaults.esp32c6`. |
| N1 | laptop (ext slot 1) | - | - | per laptop (`SEEN`) | - | NE corner. Wi-Fi adapter on 802.11a/b/g, random hardware addresses off for the hotspot, runs `tools/ext_tx.py`. |
| N2 | phone hotspot (ext slot 2) | - | - | BSSID changes on every hotspot restart (`SEEN`); the new phone's is locally administered | - | SE corner. iPhone hotspot, channel 6 (the iPhone picks it), "Maximize Compatibility" on. **Keep the iPhone:** on 2026-12-05 evening another phone (802.11ac-capable, channel 1, basic rates 1/2/5.5/11 Mbps) was tried. The C6 made about 10 CSI lines/s from it but the ESP32-CAM only about 0.1/s, although it heard about 13 frames/s at -69 dBm (mostly beacons at DSSS rates, no CSI on the classic ESP32); 25 pings/s to that phone did not help. Back on the iPhone the CAM made 13.6 lines/s from it. |
| N3 | ESP32-D0WD-V3 (rev v3), ESP32-CAM | 4 MB flash / PSRAM not checked | CH340 (Arduino Uno used as USB-serial bridge, Uno RESET held to GND) | 68:09:47:9a:a2:84 | COM4 | SW corner, `ID 3` (was node 0 in the first bring-up). Flash: IO0 to GND, press RST. |

No SPARE. Never give a board `ID 1` or `ID 2`: those ids are the ext slots. The two boards are different chips: the backend must decode each with its own layout (card A1.14).

## Cables and hub

- USB data cables: 1 USB A-B cable, about 1 m (Arduino Uno to laptop; the ESP32-CAM is wired to the Uno with jumper wires: 5V, GND, U0TXD, U0RXD, IO0), and 1 USB-A to USB-C data cable, about 1 m (ESP32-C6 to laptop).
- USB hub: none (2 boards, 2 laptop ports).

## Delivery option

Decided at C1 (contract §4.2): (a) USB to the SOC laptop, or (b) power banks + relay over ESP-NOW to node 0 (`RATE` <= 25, card A1.11). There is no Wi-Fi/UDP option.

- Decision: **(a) both boards on USB to the SOC laptop**, no relay (card A1.13, 2026-12-05). The relay (A1.11) stays in the firmware, off.
- Serial budget: the ESP32-CAM goes through the Uno. At 115200 baud that is about 11 KB/s, near the limit for the door link (about 30 to 40 lines/s) plus two ext sources. Use 921600 baud if the bridge carries it (the firmware default), otherwise `RATE 20` on the C6.
- The C6 has native USB: its baud does not matter.
- C6 deaf after a reset (2026-12-05): twice, after the port was reopened (the C6 resets when a program opens its USB port), the C6 kept sending probes but received nothing (`rx_probe` frozen in `HB`, no `CSI` lines, the relayed node gone) until `esptool --after hard_reset chip_id`. Not reproduced on demand. The firmware now restarts by itself once when no useful frame arrives for 30 s (`CONFIG_BVL_RX_WATCHDOG_S`, log `rx_stuck 30s restarting`), and the boot line says why it reset (`boot fw=0.1.0 rst=<esp_reset_reason>`, 3 = its own restart). If it is still deaf after that restart it only logs `rx_stuck ... (already restarted once)`: then do the esptool hard reset.
- First day with the boards: follow [bringup.md](bringup.md).

## Throughput

Filled by A1.13 step 8 (HUMAN): `tools\serial_stats.py --seconds 30 --min-rate 15 --links 0-3,0-1,0-2,1-3,2-3`. Pass: `0-3` >= 20 Hz in both directions, each ext link >= 1 Hz.

| Link | What | Lines/s |
|---|---|---|
| 0-3 / 3-0 | C6 <-> CAM (ESP-NOW) | |
| 0-1 | laptop -> C6 | |
| 0-2 | phone -> C6 | |
| 1-3 | laptop -> CAM | |
| 2-3 | phone -> CAM | |

## Foil measurements

Filled by A4.3.

| Try | Node | Link | RSSI before (dBm) | RSSI after (dBm) | Drop (dB) | Rate before (Hz) | Rate after (Hz) | Time to alert (s) |
|---|---|---|---|---|---|---|---|---|

## Cost per room

Filled by A7.4 (real prices only; anything without a link or receipt is marked `estimate`).

| Item | Qty | Unit price | Currency | Source (shop link or receipt) | Line total |
|---|---|---|---|---|---|
| ESP32-CAM board (OV2640), node 0 | 1 | 67.04 | RON | [ArduShop](https://ardushop.ro/ro/esp32-si-esp8266/1374-modul-esp32-cu-camera-6427854020031.html) | 67.04 |
| ESP32-C6 Super Mini (native USB, no bridge), node 1 | 1 | 51.73 | RON | [ArduShop](https://ardushop.ro/ro/wi-fi-si-bluetooth/2511-placa-de-dezvoltare-esp32-c6-super-mini-6427854038241.html) | 51.73 |
| UNO R3 compatible board, USB-serial bridge for the ESP32-CAM | 1 | 25.40 | RON | [Optimus Digital](https://www.optimusdigital.ro/ro/placi-avr/1685-uno-r3-atmega328p-atmega16u2-placa-de-dezvoltare-compatibila-cu-arduino.html) | 25.40 |
| Jumper wires female-male 20 cm, set of 10 (ESP32-CAM to Uno: 5V, GND, U0TXD, U0RXD, IO0) | 1 | 4.36 | RON | [ArduShop](https://ardushop.ro/ro/fire-dupont/8-10-x-fire-dupont-mama-tata-20cm-6427854039200.html) | 4.36 |
| USB A-B data cable 1 m (Uno) | 1 | 8.22 | RON | [ArduShop](https://ardushop.ro/ro/cabluri-si-fire/1167-cablu-usb-a-b-1m-arduino-mega-uno-imprimanta-6427854016515.html) | 8.22 |
| USB-A to USB-C data cable 1 m (ESP32-C6) | 1 | 5.88 | RON | [ArduShop](https://ardushop.ro/ro/cabluri-si-mufe-de-alimentare/914-cablu-usb-a-la-usb-c-1m-negru-6427854012159.html) | 5.88 |
| RC522 RFID reader module | 1 | 9.99 | RON | [Optimus Digital](https://www.optimusdigital.ro/ro/wireless-rfid/67-modul-cititor-rfid-mfrc522.html) | 9.99 |
| Phone hotspot (transmitter in ext mode) | 1 | 0.00 | RON | existing device | 0.00 |
| Laptop (transmitter in ext mode) | 1 | 0.00 | RON | existing device | 0.00 |
| **TOTAL per room** | | | RON | | **172.62** |

Prices checked on 2026-12-05.

- No power bank row: the relay fallback (A1.11) was not used for the measurements. In a real room the boards run from a USB wall socket; a power bank is only a demo convenience.
- No charger row: the boards are powered from the laptop's USB ports (or any USB socket the room already has).
- Laptops are out of scope (card A7.4); the laptop row above is the ext-mode transmitter, an existing device.

## esp-csi notes

Read from `espressif/esp-csi` `examples/get-started/csi_send` and `csi_recv` (master `8633d67152`, 2026-04-22). Items marked HUMAN need the real run (card A0.4 steps 1-4).

- **ESP-IDF version used:** v5.4.5 (`idf.py --version` prints `ESP-IDF v5.4.5`; the examples declare `idf >= 4.4.1`).
- **Chip:** HUMAN (from `## Boards`).
- **PHY-rate API used by `csi_send`:** `esp_now_set_peer_rate_config(peer_addr, &(esp_now_rate_config_t){.phymode, .rate = WIFI_PHY_RATE_MCS0_LGI, .ersu = false, .dcm = false})`, called right after `esp_now_add_peer`. The example uses `WIFI_PHY_MODE_HT40`; our firmware uses `WIFI_PHY_MODE_HT20` (card A1.3).
  - The function exists in ESP-IDF v5.3, v5.4 and v5.5 (checked in the `esp_now.h` headers). `esp_wifi_config_espnow_rate` is deprecated since then.
  - In v5.5 `esp_now_rate_config_t` is an alias of `wifi_tx_rate_config_t` (same fields).
  - The ESP-NOW send callback changed in v5.5 to `(const esp_now_send_info_t *tx_info, esp_now_send_status_t status)`; v5.3/v5.4 use `(const uint8_t *mac_addr, esp_now_send_status_t status)`.
- **`wifi_csi_config_t` fields used by `csi_recv`:**
  - Classic ESP32 / S2 / S3 / C3: `lltf_en = true`, `htltf_en = true`, `stbc_htltf2_en = true`, `ltf_merge_en = true`, `channel_filter_en = true`, `manu_scale = false`, `shift = false`. Our firmware keeps `channel_filter_en = false` as card A1.4 says.
  - ESP32-C6: `enable`, `acquire_csi_legacy = false`, `acquire_csi_ht20 = true`, `acquire_csi_ht40 = true`, `acquire_csi_su = true`, `acquire_csi_mu = true`, `acquire_csi_dcm = true`, `acquire_csi_beamformed = true`, `acquire_csi_he_stbc = 2`, `val_scale_cfg = false`, `dump_ack_en = false`.
  - ESP32-C5 / C61: `enable`, `acquire_csi_legacy = false`, `acquire_csi_force_lltf`, `acquire_csi_ht20 = true`, `acquire_csi_ht40 = true`, `acquire_csi_vht = false`, `acquire_csi_su/mu/dcm/beamformed = false`, `acquire_csi_he_stbc_mode = 2`, `val_scale_cfg = 0`, `dump_ack_en = false`.
  - Then `esp_wifi_set_csi_config`, `esp_wifi_set_csi_rx_cb`, `esp_wifi_set_csi(true)`.
- **`wifi_csi_info_t` (v5.3 and v5.5):** `rx_ctrl`, `mac`, `dmac`, `first_word_invalid`, `buf`, `len`, `hdr`, `payload`, `payload_len`, `rx_seq`.
  - `csi_recv` reads the ESP-NOW body at `info->payload + 15`. Our firmware uses this to accept CSI only from our probes (`"BVL1"` magic), which also filters out relay frames in A1.11.
  - On HE chips (C5/C6/C61, `CONFIG_SOC_WIFI_HE_SUPPORT`) `rx_ctrl` has no `sig_mode`, `mcs` or `cwb`: our `CSI` line prints 0 for them.
- **Extras in the examples we do not copy:** `esp_wifi_set_mac` to a fixed MAC, ESP-NOW PMK, and the gain control component `esp_csi_gain_ctrl` (S3/C3/C5/C6) used to compensate amplitudes. Gain compensation may matter for amplitude stability: revisit if the z-scores are noisy on S3/C-series boards.
- **ESP32-C6 buffer layout (measured, card A1.14):** one LTF, 64 positions in ascending subcarrier order, -32..+31 (DC at position 32), not the classic 0..31, -32..-1. Average |h| per position over 400 frames each: legacy frames (laptop / phone) are zero at positions 0..5, 32, 59..63; HT20 ESP-NOW probes at 0..3, 32, 61..63. `decode_csi(..., chip="esp32c6")` keeps positions 33..58 and 6..31, the same 52 subcarriers in the same order as the classic layout. The engine takes the chip from the receiver's `HB`.
- **Sample `CSI_DATA` line with its `len`:** HUMAN (paste one line from `csi_recv` here). Expected shape on classic ESP32: `CSI_DATA,<id>,<mac>,<rssi>,<rate>,<sig_mode>,<mcs>,<bandwidth>,...,<len>,<first_word>,"[...]"` with `len` 128 for HT20 LLTF+HT-LTF.

## Radiowatch coexistence

Card D4.1b, measured on 2026-12-05 with ESP-IDF v5.4.5 on channel 6 (the venue uses 11; the test used the phone hotspot channel).

- **Standalone app (`firmware/tools/radiowatch_test`):** built and flashed on the ESP32-C6 mini (`-D IDF_TARGET=esp32c6`, `RW_TEST_CHANNEL=6`). It prints `LOG,0,I,radiowatch_test start` and then `MGMTSUM,0,<ts_us>,0,0,0` every 5 s.
- **Natural deauth (own hotspot switched off):** the iPhone hotspot (own phone, own laptop as client) was switched off for about 10 s and on again. Node 1 (radiowatch on, channel 6) printed one `MGMT,1,<ts_us>,DEAUTH,-54,<addr1>,<addr2>,<addr3>,1` line (9 fields, reason 1) inside the switch-off window, and the next summary was `MGMTSUM,1,<ts_us>,1,0,0`. The frame's `addr3` is not the hotspot's BSSID: an iPhone hotspot comes back with a new random BSSID each time and did not show its own deauth here, so the captured frame came from a nearby device reacting to the same event. Raw MACs are left out on purpose (contract §18.7). No frame was transmitted by us (contract §18.1, §18.3).
- **Coexistence on a sensing node:** node 1 (ESP32-C6, `firmware/main` with the C6 fixes of PR #345), node 0 = ESP32-CAM sending probes. Two builds of the same firmware, 60 s each, read from node 1's `HB` lines:

  | Build | `rx_probe`/s | `tx_ok`/s | `tx_fail` | `HB` channel | `CSI,1,0` lines | invalid `src` |
  |---|---|---|---|---|---|---|
  | radiowatch off | 29.7 | 50.0 | 0 | 6 | 1839 | 0 |
  | radiowatch on, run 1 | 26.4 | 49.9 | 0 | 6 | 1627 | 0 |
  | radiowatch on, run 2 | 29.4 | 50.1 | 0 | 6 | 1817 | 0 |

  Node 0's own `rx_probe` moved the same way in the same minutes (46.9, 45.3, 46.7 /s), so the dip in run 1 is room noise. The average with radiowatch on (27.9 /s) is within 6 % of the rate with it off, and run 2 is within 1 %; `channel` stays 6 and every `CSI` line has a valid `src`. **Pass.**
- **Decision:** radiowatch enabled on node(s): 1 (one corner node, `sdkconfig.defaults.radiowatch`). The other nodes keep it off so that only one radio runs promiscuous mode.
