# Room scan

Room scan is a proof of concept. It maps static obstacles in the room using only Wi-Fi. The phone is the transmitter. It is placed on 16 floor marks, and two receivers (C6 and CAM) record how much signal reaches them from each mark. Comparing a scan with no object against a scan with one shows where the signal loss is. The method follows Depatla, Buckland and Mostofi, "X-ray vision with only WiFi power measurements using Rytov wave models", IEEE Trans. Vehicular Technology, 2015.

The result is a coarse heatmap drawn over the room, not a floor plan. The image cells are 0.25 m, but the useful resolution is about 0.75 m, the spot spacing. Lines run from each spot to each receiver, so the map shows streaks toward the two receivers. Metal and water show up clearly. Wood and plastic barely show. A person who stands still also shows up.

## Setup

- Tape 16 marks on the floor at the cell centres. Measure from the left wall (x) and the door wall (y). Use 0.375, 1.125, 1.875 and 2.625 m for both x and y.
- Label the marks A1 to D4. The letter is the column, from left to right. The number is the row, counted from the door wall.
- Put a stool or box on each mark so the phone sits at the same height every time.
- Use one demo object, such as a metal cabinet or water jugs.

## Run it

1. Disarm the system. The scan refuses to start while the system is armed.
2. In the Setup tab, click "Scan room: reference".
3. Follow the banner on the map. "Place phone at B2 · 4 s" is a countdown. Put the phone on the stool on that mark, then step out of the 3 x 3 m square before it reaches 0.
4. "Measuring B2 · 5 s" records for 5 s. Nobody may stand in the 3 x 3 m square during this time. Stay out of the square until the banner moves to the next spot.
5. A scan takes about 2.5 minutes. The count on the map shows the spots done, for example 3/16.
6. Place the object in the room.
7. Write the object's real outline into `objects:` in `config/room.yaml`. Coordinates are in metres, using the same frame as the nodes:

   ```yaml
   objects:
     - name: "Metal cabinet"
       polygon: [[0.3, 0.3], [0.9, 0.3], [0.9, 0.8], [0.3, 0.8]]
   ```

8. Reload the dashboard. The outline appears as a dashed line.
9. Click "Scan room: current".
10. Read the heatmap next to the dashed outline. The brightest area is the estimated peak. The caption says "two scans" when the comparison uses both scans. It then shows the strongest drop in dB, which is the largest loss on any single line. If no line lost more than `scan.min_db` (3 dB, in `config/room.yaml`), the map shows no heatmap and the caption says "no change above 3 dB".

While a scan runs, the door, zone and occupancy logic is paused. At the end of the scan, the head count is reset to zero, so a person walking around the room does not leave a wrong count.

## After the scan

Put the phone back on its mark at the window (the wall opposite the door). The phone links 0-2 and 2-3, which the rack zone uses, depend on that exact position. The door uses the laptop links 0-1 and 1-3, so it does not depend on the phone. If the links look wrong, run the empty-room calibration again.

Scan files are saved in `data/scans/` as `reference.json` and `current.json`. The folder sits next to `data/calibration.json`. To start over, run the reference scan again. It overwrites `reference.json`. Deleting the files only takes effect after a backend restart, because scans are loaded only when the backend starts.

## Troubleshooting

- **Hollow spots (missed).** The phone did not send enough packets during the window. The phone sends about 7 to 10 packets per second. Keep the hotspot screen on, or keep a client connected. A spot needs at least 8 packets per receiver.
- **Heatmap empty.** Fewer than 3 usable lines. Check the hollow spots first.
- **"no change above 3 dB" with an object placed.** The object is too small, not dense enough, or not between a mark and a receiver. Try a metal or water object, or move it onto a line.
- **Everything lights up.** Something moved besides the object, or people stood in the room during a scan. Clear the room and run the scan again.

## How to say it in the demo

- Lead with the limits. There are 2 receivers, the method uses signal amplitude only, and it runs on 2.4 GHz at 20 MHz.
- Show the real outline next to the estimate. Point out where the estimate matches and where it misses.
- Say what more hardware would bring. More receivers give more lines, and more lines give a sharper map.
