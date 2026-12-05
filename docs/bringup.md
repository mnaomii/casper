# Hardware bring-up, delivery option (b) (role A)

This is a checklist for the first day with the 4 boards. Node 0 is on a USB data cable to the SOC laptop. Nodes 1..3 run on power banks and relay their lines over ESP-NOW (card A1.11).

What to fill in on the way goes to [hardware.md](hardware.md). Run every command from the repo root unless it says `firmware/`. Commands are for Windows PowerShell.

If a step fails, the "If it fails" line says what to look at first. If the relay itself does not work, use the fallback in `hardware.md`: option (a) with 4 USB data cables. The same firmware works there, built with `BVL_RELAY_MODE=n`.

## 0. Before you start

- Have 4 identical boards plus a spare, labelled N0..N3 with tape, and 1 USB **data** cable. A charge-only cable shows no COM port.
- Have 3 power banks that do not switch off at low current. Test each one for 5 min with a board on it.
- Install ESP-IDF v5.3 or v5.4 (card A0.1) and use the "ESP-IDF PowerShell" shortcut it creates.
- Merge the firmware PRs first: #261..#265, then #273.

## 1. Build (once)

```powershell
cd firmware
idf.py set-target esp32      # or esp32s3 / esp32c3 / esp32c6: the chip from hardware.md "Boards"
idf.py menuconfig            # Body-vs-Logs -> [*] Relay delivery over ESP-NOW (power banks)
idf.py build
```

- With relay on, `Default probe rate` becomes 20 by itself. Leave `Default Wi-Fi channel` at the channel from A0.5.
- **If it fails:** these spots were never compiled (see the morning report):
  - the version guards around the ESP-NOW send callback and `esp_now_set_peer_rate_config`;
  - the `sdkconfig.defaults` option names;
  - the C5/C6 CSI config.

  Paste the first error into an issue tagged A1.x.

## 2. Flash and set the ID of each board (one at a time, on USB)

```powershell
idf.py -p COM5 flash monitor     # COM number from Device Manager; Ctrl+] leaves the monitor
```

- In the monitor, type `ID 0` for N0, `ID 1` for N1, and so on. The board answers `LOG,<old>,I,ACK ID <n>` and reboots.
- Then type `PING`. The answer must be `LOG,<n>,I,PONG` with the new number.
- Write the chip, MAC and COM port of each board into hardware.md "Boards".
- **All four boards need the same build** (same relay setting).
- **If it fails:**
  - No COM port: use another cable, or install the CP210x/CH340 driver.
  - Garbage on screen: the baud is not 921600, or the board has native USB (then the baud does not matter).

## 3. Place them

1. Plug N0 into the SOC laptop and leave it there.
2. Put N1..N3 on their power banks in their corners. Keep them at the same height, and do not put a board right next to metal.
3. Wait about 5 s. Each node sends to node 0 only after it has heard node 0's probes. Lines from before that are dropped and counted as `nopeer`.

## 4. Relay check

```powershell
.venv\Scripts\python.exe tools\relay_check.py --rate 20
```

- It listens for 5 s, then:
  - pings node 0 directly and nodes 1..3 with `TO <n> PING`;
  - sends `RATE 20`, and expects the ACK from all 4.
- The table shows, per node:
  - the port: all of them on node 0's COM port;
  - HB lines;
  - CSI lines/s;
  - the channel.
- It also shows the 12 directed link rates. The last line is `PASS` or `FAIL <reasons>`.
- With `--channel <c>` it also checks the channel change and pings again on the new channel. The ACK of nodes 1..3 for `CH` may be lost, and that is expected.
- **If it fails:**
  - `nothing heard from node n`: the board is off (check the power bank), has the wrong ID, or was built without relay.
  - `nodes report different channels`: one board has another channel saved in NVS. Plug it into USB and type `CH <c>` there.
  - A link under 16 Hz, or `relay_drop` warnings: move the boards closer or away from metal, or try `RATE 15`.
  - Node n does not answer `TO n PING` but it is heard: commands are not getting through. Check that #273 is in the build.

## 5. Throughput (card A1.10)

```powershell
.venv\Scripts\python.exe tools\serial_stats.py --seconds 30 --min-rate 16 --port COM5
```

- Paste the table into hardware.md and close issue #23.
- **If it fails:** with `fw_dropped_logs` above 0, node 0 cannot print fast enough at 921600 baud. Lower the rate with `RATE 15`.

## 6. Backend

Start the backend as in the README.
- The serial source sees one port and calls it node 0 (needs #281). Commands from the dashboard for nodes 1..3 go out as `TO <n> ...` through node 0.
- `CH` and `RATE` from the dashboard go to node 0, which forwards them to the other three.
- Then continue with A1.6b, A4.3 (foil), A7.1 and A7.3 (recordings).
