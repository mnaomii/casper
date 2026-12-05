# Room scan (A1.16c)

Room scan is a proof of concept. It maps static obstacles in the room using only Wi-Fi. The phone is the transmitter. It is placed on 16 floor marks, and two receivers (C6 and CAM) record how much signal reaches them from each mark. Comparing a scan with no object against a scan with one shows where the signal loss is. The method follows Depatla, Buckland and Mostofi, "X-ray vision with only WiFi power measurements using Rytov wave models", IEEE Trans. Vehicular Technology, 2015.

The result is a coarse heatmap drawn over the room, not a floor plan. Each cell is about 0.75 m. Lines run from each spot to each receiver, so the map shows streaks toward the two receivers. Metal and water show up clearly. Wood and plastic barely show. A person who stands still also shows up.

## Setup

- Tape 16 marks on the floor at the cell centres. Measure from the left wall (x) and the door wall (y). Use 0.375, 1.125, 1.875 and 2.625 m for both x and y.
- Label the marks A1 to D4. The letter is the column, from left to right. The number is the row, counted from the door wall.
- Put a stool or box on each mark so the phone sits at the same height every time.
- Use one demo object, such as a metal cabinet or water jugs.

## Run it

1. Disarm the system. The scan refuses to start while the system is armed.
2. In the Setup tab, click "Scan room: reference".
3. Follow the banner on the map. "Place phone at B2" means to put the phone on that mark. The banner then shows "Measuring B2" while it records.
4. During the measurement, put the phone down and step out of the 3 x 3 m square. Stay away from the room while the banner says "Measuring".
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
10. Read the heatmap next to the dashed outline. The brightest area is the estimated peak. The caption says "two scans" when the comparison uses both scans.

While a scan runs, the door, zone and occupancy logic is paused. At the end of the scan, the head count is reset to zero, so a person walking around the room does not leave a wrong count.

## After the scan

Put the phone back on its door mark. The door links 0-2 and 2-3 depend on that exact position. If the links look wrong, run the empty-room calibration again.

Scan files are saved in `data/scans/` as `reference.json` and `current.json`. The folder sits next to `data/calibration.json`. To start over, delete those two files and run the reference scan again. The dashboard reloads the state from disk.

## Troubleshooting

- **Hollow spots (missed).** The phone did not send enough packets during the window. The phone sends about 7 to 10 packets per second. Keep the hotspot screen on, or keep a client connected. A spot needs at least 8 packets per receiver.
- **Heatmap empty.** Fewer than 3 usable lines. Check the hollow spots first.
- **Everything lights up.** Something moved besides the object, or people stood in the room during a scan. Clear the room and run the scan again.

## How to say it in the demo

- Lead with the limits. There are 2 receivers, the method uses signal amplitude only, and it runs on 2.4 GHz at 20 MHz.
- Show the real outline next to the estimate. Point out where the estimate matches and where it misses.
- Say what more hardware would bring. More receivers give more lines, and more lines give a sharper map.
