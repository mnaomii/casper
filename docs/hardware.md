# Hardware (role A)

Filled in by hand during setup (cards A0.1, A0.4, A1.10, A4.3, A7.4). Empty cells = not checked yet.

## Boards

| Label | Chip | Flash/PSRAM | USB bridge (CP210x/CH340/native) | MAC | COM port | Notes |
|---|---|---|---|---|---|---|
| N0 | ESP32-D0WD-V3 (rev v3) | 4 MB flash / PSRAM not checked | CH340 (Arduino Uno used as USB-serial bridge, Uno RESET held to GND) | 68:09:47:9a:a2:84 | COM4 | ESP32-CAM board, the only ESP32 at the hackathon. Flash: IO0 to GND, press RST. Runs ext mode (`BVL_EXT_TX_MODE=y`) with a phone hotspot and laptops as transmitters. |
| N1 |  |  |  |  |  |  |
| N2 |  |  |  |  |  |  |
| N3 |  |  |  |  |  |  |
| SPARE |  |  |  |  |  |  |

The 4 square boards (N0..N3) must be identical chips; if they are mixed, say so in Notes (A2.3 then needs one layout per chip).

## Cables and hub

- USB data cables (2 to 3 m, data-capable): count, lengths: 1 USB-B cable (Arduino Uno to laptop), about 1 m; the ESP32-CAM is wired to the Uno with jumper wires (5V, GND, U0TXD, U0RXD, IO0).
- USB hub: model, powered yes/no: none (one board only).

## Delivery option

Decided at C1 (contract §4.2): (a) USB hub to the SOC laptop, or (b) power banks + relay over ESP-NOW to node 0 (`RATE` <= 25, card A1.11). There is no Wi-Fi/UDP option.

- Decision: **(b) power banks + relay to node 0**, 2026-12-05 (Cosma06, to be confirmed by the team).
- Node 0 stays on a USB data cable to the SOC laptop and relays the lines of nodes 1..3 (firmware `BVL_RELAY_MODE=y`, card A1.11).
- Nodes 1..3 run on power banks (3 needed; pick models that do not auto-switch-off at low current).
- Relay mode runs at `RATE` <= 25: use `RATE 20` (Kconfig default becomes 20 when `BVL_RELAY_MODE=y`). Serial budget at node 0: 12 streams x 20 Hz x ~300 chars = ~72 KB/s, under ~92 KB/s at 921600 baud.
- A1.10 check in relay mode: `tools\serial_stats.py --seconds 30 --min-rate 16` on node 0's port.
- Fallback if the relay fails or the rate is too low: option (a) with 2-3 m USB data cables.
- First day with the boards: follow [bringup.md](bringup.md) (build, IDs, `tools\relay_check.py`).

## Foil measurements

Filled by A4.3.

| Try | Node | Link | RSSI before (dBm) | RSSI after (dBm) | Drop (dB) | Rate before (Hz) | Rate after (Hz) | Time to alert (s) |
|---|---|---|---|---|---|---|---|---|

## Cost per room

Filled by A7.4 (real prices only; anything without a link or receipt is marked `estimate`).

| Item | Qty | Unit price | Currency | Source (shop link or receipt) | Line total |
|---|---|---|---|---|---|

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
- **Sample `CSI_DATA` line with its `len`:** HUMAN (paste one line from `csi_recv` here). Expected shape on classic ESP32: `CSI_DATA,<id>,<mac>,<rssi>,<rate>,<sig_mode>,<mcs>,<bandwidth>,...,<len>,<first_word>,"[...]"` with `len` 128 for HT20 LLTF+HT-LTF.
