"""Labelled synthetic CSI sessions for the 2-board room (card ML1, #367).

Usage (repo root):
    python tools/ml/simulate.py --out recordings/sim --sessions 40 [--seed 0] [--minutes 3] [--config config/room.yaml]

Writes per session ``NNN``, in the formats the real tools write:
- ``sim-NNN.jsonl``         raw lines ``{"t", "port", "line"}`` (contract §10.2 ``CSI`` / ``HB``), replayable;
- ``sim-NNN.labels.jsonl``  labels in the ``label_session.py`` format, with the ML2 count / still keys;
- ``sim-NNN.empty.jsonl``   60 s of the same room with nobody inside (the session's empty calibration).

**For pretraining and tests only (ML4, #370). Never report accuracy from simulated data**: it lacks the real
room's multipath.

Signal model (geometric, per packet, 52 subcarriers on the hotspot channel):
- nodes, links, zones and the door from ``room.yaml``. A link whose two ends are ESP32 boards has two
  directed streams at 30-40 packets/s; a link to an ext transmitter (laptop / phone) has one stream, received
  by the board, at 1-7 packets/s;
- per stream a random static channel (line of sight plus 3-6 echoes with random delays): a different "room"
  every session;
- every person inside adds a reflected path ``rho * exp(-j 2 pi f_k (d_tx + d_rx) / c)`` and attenuates the
  line of sight when standing in its first Fresnel zone. Walking (0.5-1.2 m/s) moves the path length by
  centimetres per packet: fast fluctuation. Keeping still leaves only small body motion (a few mm at 0.2-0.33 Hz):
  slow, small fluctuation;
- per session: amplitude noise, AGC-like gain steps, slow drift, packet-loss bursts, packet timing jitter,
  RSSI from distance.
People (0 to 3) follow scripted plans: enter through the door, walk around inside zones, stay still, leave.
Labels are written whenever the zone (one person inside), the count class or the "everyone inside is still"
flag changes.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from bvl.ingest.csi_decode import USEFUL_POS, USEFUL_POS_C6  # noqa: E402

C = 299_792_458.0
SUBCARRIER_HZ = 312_500.0
K = np.array(list(range(1, 27)) + list(range(-26, 0)), dtype=np.float64)   # decode_csi output order
DT = 0.02                    # people simulation step (s)
EMPTY_S = 60.0
ESP_RATE = (30.0, 40.0)
EXT_RATE = (1.0, 7.0)
DEFAULT_CHIPS = {0: "esp32c6", 3: "esp32"}          # 2-board build (A1.13): C6 mini at N0, ESP32-CAM at N3
ZONES = ["door", "desk", "workbench", "rack"]
DOOR_OUTSIDE = np.array([-0.8, 1.5])
DOOR_INSIDE = np.array([0.45, 1.5])
WALK_SPEED = (0.5, 1.2)
MICRO_HZ = (0.2, 0.33)
MICRO_M = (0.003, 0.008)


# ---------------------------------------------------------------------- room
@dataclass
class Room:
    nodes: dict[int, dict]
    links: list[str]
    zones: dict[str, np.ndarray]
    channel: int
    side_m: float

    @classmethod
    def load(cls, config) -> "Room":
        cfg = yaml.safe_load(Path(config).read_text(encoding="utf-8")) or {}
        nodes = {int(n): {"pos": np.array(v.get("pos", [0, 0]), dtype=float), "kind": v.get("kind", "esp32")}
                 for n, v in (cfg.get("nodes") or {}).items()}
        zones = {z: np.array(v["polygon"], dtype=float) for z, v in (cfg.get("zones") or {}).items()
                 if z in ZONES}
        sensing = cfg.get("sensing") or {}
        return cls(nodes, list(cfg.get("links") or []), zones, int(sensing.get("channel", 6)),
                   float((cfg.get("room") or {}).get("side_m", 3.0)))

    def streams(self) -> list[tuple[int, int]]:
        """Directed ``(src, rx)`` streams: rx is always an ESP32 board."""
        out = []
        for link in self.links:
            a, b = (int(x) for x in link.split("-"))
            for src, rx in ((a, b), (b, a)):
                if self.nodes[rx]["kind"] != "ext":
                    out.append((src, rx))
        return out

    def zone_of(self, p) -> str | None:
        for z, poly in self.zones.items():
            if _in_triangle(p, poly):
                return z
        return None

    def inside(self, p) -> bool:
        return 0.0 <= p[0] <= self.side_m and 0.0 <= p[1] <= self.side_m


def _in_triangle(p, tri) -> bool:
    if len(tri) != 3:
        return False
    (x1, y1), (x2, y2), (x3, y3) = tri
    d = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if abs(d) < 1e-12:
        return False
    a = ((y2 - y3) * (p[0] - x3) + (x3 - x2) * (p[1] - y3)) / d
    b = ((y3 - y1) * (p[0] - x3) + (x1 - x3) * (p[1] - y3)) / d
    return a >= -1e-9 and b >= -1e-9 and a + b <= 1 + 1e-9


def _random_point(rng, tri, margin=0.15) -> np.ndarray:
    """Uniform point in a triangle, pulled ``margin`` towards its centroid (people don't hug the walls)."""
    r1, r2 = rng.random(), rng.random()
    if r1 + r2 > 1:
        r1, r2 = 1 - r1, 1 - r2
    p = tri[0] + r1 * (tri[1] - tri[0]) + r2 * (tri[2] - tri[0])
    c = tri.mean(axis=0)
    return p + margin * (c - p) / max(np.linalg.norm(c - p), 1e-9) * min(1.0, np.linalg.norm(c - p))


# ---------------------------------------------------------------------- people
@dataclass
class Person:
    plan: list[tuple]                                 # ("away", s) | ("enter",) | ("walk", zone, s) | ("still", s) | ("leave",)
    speed: float
    micro_hz: float
    micro_m: float
    pos: np.ndarray = field(default_factory=lambda: DOOR_OUTSIDE.copy())


def simulate_people(room: Room, people: list[Person], duration: float, rng) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(t, pos[n_people, n_t, 2], still[n_people, n_t])`` on a ``DT`` grid."""
    n_t = int(math.ceil(duration / DT)) + 1
    t = np.arange(n_t) * DT
    pos = np.zeros((len(people), n_t, 2))
    still = np.zeros((len(people), n_t), dtype=bool)
    for pi, person in enumerate(people):
        p = person.pos.copy()
        plan = list(person.plan)
        action: tuple | None = None
        phase_end = 0.0
        route: list[np.ndarray] = []
        target: np.ndarray | None = None
        for i, ti in enumerate(t):
            done = (action is None
                    or (action[0] in ("enter", "leave") and not route)
                    or (action[0] in ("away", "walk", "still") and ti >= phase_end))
            if done:
                action = plan.pop(0) if plan else ("away", duration + 1.0)
                kind = action[0]
                if kind in ("away", "still"):
                    phase_end = ti + action[1]
                elif kind == "walk":
                    phase_end = ti + action[2]
                    target = _random_point(rng, room.zones[action[1]])
                elif kind == "enter":
                    route = [DOOR_INSIDE.copy()]
                elif kind == "leave":
                    route = [DOOR_INSIDE.copy(), DOOR_OUTSIDE.copy()]
            kind = action[0]
            step = person.speed * DT
            if kind in ("enter", "leave"):
                p = _toward(p, route[0], step)
                if np.linalg.norm(p - route[0]) < 1e-6:
                    route.pop(0)
            elif kind == "walk":
                if target is None or np.linalg.norm(p - target) < 0.05:
                    target = _random_point(rng, room.zones[action[1]])
                p = _toward(p, target, step)
            elif kind == "away":
                p = DOOR_OUTSIDE.copy()
            pos[pi, i] = p
            still[pi, i] = kind == "still"
        # micro-motion: a few mm of body sway while still (also there while walking, swamped by the walk)
        pos[pi, :, 0] += person.micro_m * np.sin(2 * math.pi * person.micro_hz * t + rng.uniform(0, 2 * math.pi))
    return t, pos, still


def _toward(p, target, step):
    d = target - p
    n = float(np.linalg.norm(d))
    return target.copy() if n <= step else p + d / n * step


# ---------------------------------------------------------------------- plans
def _zone_visits(rng, zones, n, walk=(20, 45), still=(15, 45), p_still=0.7) -> list[tuple]:
    plan = []
    for z in zones[:n]:
        plan.append(("walk", z, float(rng.uniform(*walk))))
        if rng.random() < p_still:
            plan.append(("still", float(rng.uniform(*still))))
    return plan


def make_plans(kind: str, duration: float, rng) -> list[list[tuple]]:
    zones = list(rng.permutation(ZONES))
    if kind == "empty":
        return []
    if kind == "tour":
        plan = [("away", float(rng.uniform(5, 12))), ("enter",)]
        plan += _zone_visits(rng, zones, 4)
        plan += [("leave",), ("away", float(rng.uniform(8, 15))), ("enter",)]
        plan += _zone_visits(rng, list(rng.permutation(ZONES)), 2) + [("leave",)]
        return [plan]
    if kind == "two":
        a = [("away", float(rng.uniform(5, 10))), ("enter",)] + _zone_visits(rng, zones, 3) + [("leave",)]
        b = [("away", float(rng.uniform(25, 45))), ("enter",)]
        b += _zone_visits(rng, list(rng.permutation(ZONES)), 3, p_still=0.4) + [("leave",)]
        return [a, b]
    if kind == "three":
        return [[("away", float(rng.uniform(5, 30))), ("enter",)]
                + _zone_visits(rng, list(rng.permutation(ZONES)), 2) + [("leave",)] for _ in range(3)]
    # mixed: people come and go at random times
    plans = []
    for _ in range(int(rng.integers(1, 4))):
        plan: list[tuple] = []
        for _ in range(int(rng.integers(1, 3))):
            plan += [("away", float(rng.uniform(5, duration / 3))), ("enter",)]
            plan += _zone_visits(rng, list(rng.permutation(ZONES)), int(rng.integers(1, 4)))
            plan += [("leave",)]
        plans.append(plan)
    return plans


SESSION_KINDS = ["empty", "tour", "tour", "two", "mixed", "tour", "two", "mixed", "three", "tour"]


# ---------------------------------------------------------------------- labels
def labels_from_people(room: Room, t: np.ndarray, pos: np.ndarray, still: np.ndarray, t0: float) -> list[dict]:
    out = []
    prev = (None, None, None)
    for i, ti in enumerate(t):
        inside = [pi for pi in range(pos.shape[0]) if room.inside(pos[pi, i])]
        count = min(len(inside), 2)
        zone = room.zone_of(pos[inside[0], i]) if len(inside) == 1 else None
        all_still = bool(inside) and all(still[pi, i] for pi in inside)
        if (count, zone, all_still) == prev:
            continue
        pc, pz, ps = prev
        ts = round(t0 + float(ti), 3)
        if count != pc:
            out.append({"t": ts, "label": "empty" if count == 0 else ("count1" if count == 1 else "count2plus")})
        if count == 1 and zone is not None and (zone != pz or count != pc):
            out.append({"t": ts, "label": zone})
        if all_still != ps and ps is not None:
            out.append({"t": ts, "label": "still_on" if all_still else "still_off"})
        prev = (count, zone, all_still)
    return out


# ---------------------------------------------------------------------- radio
@dataclass
class StreamModel:
    src: int
    rx: int
    rate: float
    los: complex
    echo_amp: np.ndarray
    echo_delay: np.ndarray
    echo_phase: np.ndarray
    scale: float


def _stream_models(room: Room, rng) -> list[StreamModel]:
    out = []
    for src, rx in room.streams():
        ext = room.nodes[src]["kind"] == "ext" or room.nodes[rx]["kind"] == "ext"
        rate = float(rng.uniform(*(EXT_RATE if ext else ESP_RATE)))
        n_echo = int(rng.integers(3, 7))
        out.append(StreamModel(src, rx, rate, complex(1.0, 0.0),
                               echo_amp=rng.uniform(0.15, 0.6, n_echo),
                               echo_delay=rng.uniform(5e-9, 80e-9, n_echo),
                               echo_phase=rng.uniform(0, 2 * math.pi, n_echo),
                               scale=float(rng.uniform(22, 34))))
    return out


def _packet_times(rate: float, duration: float, rng) -> np.ndarray:
    n = int(duration * rate * 1.4) + 4
    gaps = rng.uniform(0.7, 1.3, n) / rate
    ts = np.cumsum(gaps)
    ts = ts[ts < duration]
    keep = np.ones(len(ts), dtype=bool)
    # packet-loss bursts: on average one 0.3-2.5 s gap every ~60 s
    for _ in range(rng.poisson(duration / 60.0)):
        a = rng.uniform(0, duration)
        keep &= ~((ts >= a) & (ts < a + rng.uniform(0.3, 2.5)))
    return ts[keep]


def stream_csi(room: Room, sm: StreamModel, f_c: float, t_grid: np.ndarray, pos: np.ndarray, duration: float,
               rng) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(packet times, complex CSI [n, 52], rssi [n])`` for one directed stream."""
    ts = _packet_times(sm.rate, duration, rng)
    f = f_c + K * SUBCARRIER_HZ
    h_static = sm.los + (sm.echo_amp[None, :] * np.exp(
        -1j * (2 * math.pi * f[:, None] * sm.echo_delay[None, :] + sm.echo_phase[None, :]))).sum(axis=1)
    p_tx, p_rx = room.nodes[sm.src]["pos"], room.nodes[sm.rx]["pos"]
    link_len = float(np.linalg.norm(p_rx - p_tx))
    norm = float(np.abs(h_static).mean())
    h_static = h_static / norm
    los = sm.los / norm
    h = np.repeat(h_static[None, :], len(ts), axis=0)
    los_gain = np.ones(len(ts))
    for pi in range(pos.shape[0]):
        px = np.interp(ts, t_grid, pos[pi, :, 0])
        py = np.interp(ts, t_grid, pos[pi, :, 1])
        pp = np.stack([px, py], axis=1)
        inside = (px >= -0.3) & (px <= room.side_m + 0.3) & (py >= -0.3) & (py <= room.side_m + 0.3)
        d_tx = np.linalg.norm(pp - p_tx, axis=1)
        d_rx = np.linalg.norm(pp - p_rx, axis=1)
        rho = np.where(inside, 0.35 / np.maximum(d_tx * d_rx, 0.25), 0.0)
        h = h + rho[:, None] * np.exp(-2j * math.pi * f[None, :] * (d_tx + d_rx)[:, None] / C)
        # line-of-sight blockage: distance to the link segment vs the first Fresnel radius there
        seg = p_rx - p_tx
        u = np.clip(((pp - p_tx) @ seg) / max(float(seg @ seg), 1e-9), 0.0, 1.0)
        d_perp = np.linalg.norm(pp - (p_tx + u[:, None] * seg), axis=1)
        r_f = np.sqrt(0.123 * np.maximum(u * (1 - u), 0.02) * link_len) + 0.15       # + body half-width
        block = np.exp(-(d_perp / r_f) ** 2)
        los_gain *= 1.0 - np.where(inside, 0.45 * block, 0.0)
    h = h + (los_gain[:, None] - 1.0) * los
    # slow drift and AGC-like gain steps
    drift = 1.0 + 0.03 * np.sin(2 * math.pi * ts / rng.uniform(90, 300) + rng.uniform(0, 2 * math.pi))
    gain = np.ones(len(ts))
    for _ in range(rng.poisson(duration / 90.0)):
        gain[ts >= rng.uniform(0, duration)] *= rng.uniform(0.75, 1.3)
    h = h * (sm.scale * drift * gain)[:, None]
    h = h * (1.0 + 0.015 * rng.standard_normal(h.shape))
    rssi = -38 - 20 * np.log10(max(link_len, 0.5)) + 20 * np.log10(np.maximum(los_gain, 0.3)) \
        + rng.normal(0, 1.0, len(ts))
    return ts, h, np.rint(rssi).astype(int)


def _hex(h_row: np.ndarray, chip: str) -> str:
    buf = np.zeros(128, dtype=np.int16)
    useful = USEFUL_POS_C6 if chip == "esp32c6" else USEFUL_POS
    buf[2 * useful] = np.clip(np.rint(h_row.imag), -127, 127)
    buf[2 * useful + 1] = np.clip(np.rint(h_row.real), -127, 127)
    return buf.astype(np.int8).view(np.uint8).tobytes().hex()


def radio_lines(room: Room, models: list[StreamModel], t_grid, pos, duration: float, t0: float, rng,
                chips: dict[int, str]) -> list[tuple[float, str]]:
    f_c = 2412e6 + 5e6 * (room.channel - 1)
    out: list[tuple[float, str]] = []
    for sm in models:
        ts, h, rssi = stream_csi(room, sm, f_c, t_grid, pos, duration, rng)
        chip = chips.get(sm.rx, "esp32")
        for seq, (t, row, r) in enumerate(zip(ts, h, rssi)):
            tt = t0 + float(t)
            ts_us = int(float(t) * 1e6) & 0xFFFFFFFF
            out.append((round(tt, 4), f"CSI,{sm.rx},{sm.src},{seq},{int(r)},-92,11,1,0,0,{room.channel},{ts_us},0,128,"
                                      f"{_hex(row, chip)}"))
    for n, info in room.nodes.items():
        if info["kind"] == "ext":
            continue
        for j in range(int(math.ceil(duration))):
            tt = t0 + j - (0.001 if j == 0 else 0.0)
            out.append((round(tt, 4), f"HB,{n},{int(j * 1e6) & 0xFFFFFFFF},{j},180000,{j * 40},0,{j * 60},"
                                      f"{room.channel},{chips.get(n, 'esp32')},0.1.0"))
    out.sort(key=lambda x: x[0])
    return out


# ---------------------------------------------------------------------- sessions
def make_session(room: Room, idx: int, *, seed: int, minutes: float, t0: float,
                 chips: dict[int, str] | None = None) -> dict:
    rng = np.random.default_rng([seed, idx])
    chips = dict(DEFAULT_CHIPS if chips is None else chips)
    duration = float(minutes) * 60.0
    kind = SESSION_KINDS[idx % len(SESSION_KINDS)]
    people = [Person(plan, float(rng.uniform(*WALK_SPEED)), float(rng.uniform(*MICRO_HZ)),
                     float(rng.uniform(*MICRO_M))) for plan in make_plans(kind, duration, rng)]
    models = _stream_models(room, rng)
    t_grid, pos, still = simulate_people(room, people, duration, rng)
    labels = labels_from_people(room, t_grid, pos, still, t0)
    raw = radio_lines(room, models, t_grid, pos, duration, t0, rng, chips)
    e_grid = np.arange(int(EMPTY_S / DT) + 1) * DT
    e_pos = np.zeros((0, len(e_grid), 2))
    empty = radio_lines(room, models, e_grid, e_pos, EMPTY_S, t0 - EMPTY_S - 30.0, rng, chips)
    return {"kind": kind, "raw": raw, "labels": labels, "empty": empty}


def write_raw(timed_lines, path) -> None:
    with Path(path).open("w", encoding="utf-8") as fh:
        for t, line in timed_lines:
            fh.write(json.dumps({"t": t, "port": "SIM", "line": line}) + "\n")


def write_labels(labels, path) -> None:
    with Path(path).open("w", encoding="utf-8") as fh:
        for item in labels:
            fh.write(json.dumps(item) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Labelled synthetic CSI sessions for the 2-board room (ML1)")
    ap.add_argument("--out", default=str(ROOT / "recordings" / "sim"))
    ap.add_argument("--sessions", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=3.0)
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--start-ts", type=float, default=1_800_000_000.0, help="t of the first session")
    args = ap.parse_args(argv)
    room = Room.load(args.config)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for i in range(args.sessions):
        t0 = args.start_ts + i * (args.minutes * 60.0 + 600.0)
        s = make_session(room, i, seed=args.seed, minutes=args.minutes, t0=t0)
        stem = out / f"sim-{i:03d}"
        write_raw(s["raw"], f"{stem}.jsonl")
        write_labels(s["labels"], f"{stem}.labels.jsonl")
        write_raw(s["empty"], f"{stem}.empty.jsonl")
        print(f"{stem.name}: {s['kind']:<6} {len(s['raw'])} lines, {len(s['labels'])} labels")
    print(f"wrote {args.sessions} sessions to {out} (synthetic: pretraining and tests only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
