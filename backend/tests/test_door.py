import pytest

from bvl.sensing.door import DoorStateMachine

LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]


def tk(k):
    return round(0.1 * k, 3)


def frames(until, door=(), others=()):
    """Build [(t, door, others)] at 0.1 s steps from 0.0 to `until`.

    `door` / `others` are lists of (start, end) inclusive intervals in seconds.
    """
    def on(t, spans):
        return any(a - 1e-9 <= t <= b + 1e-9 for a, b in spans)
    out = []
    for k in range(int(round(until * 10)) + 1):
        t = tk(k)
        out.append((t, on(t, door), on(t, others)))
    return out


def run(seq, sm=None):
    sm = sm or DoorStateMachine(LINKS)
    events = []
    for t, door, others in seq:
        active = {link: False for link in LINKS}
        active["0-3"] = door
        if others:
            active["0-2"] = active["1-3"] = True
        events += sm.update(active, t)
    return events, sm


def test_a_in():
    ev, _ = run(frames(6.0, door=[(1.0, 2.4)], others=[(1.9, 6.0)]))
    assert len(ev) == 1
    e = ev[0]
    assert e.direction == "in" and e.t == pytest.approx(2.5)
    assert e.long_crossing is False
    assert 0.4 <= e.confidence <= 1.0


def test_b_outside_only():
    ev, _ = run(frames(6.0, door=[(1.0, 2.0)]))
    assert ev == []


def test_c_out():
    ev, _ = run(frames(6.0, door=[(2.0, 3.5)], others=[(0.0, 2.4)]))
    assert [(e.direction, e.t) for e in ev] == [("out", pytest.approx(3.6))]
    assert 0.4 <= ev[0].confidence <= 1.0


def test_d_out_timeout():
    ev, _ = run(frames(9.0, door=[(2.0, 7.0)], others=[(0.0, 2.4)]))
    assert ev == []


def test_e_refractory():
    ev, _ = run(frames(9.0, door=[(2.0, 3.5), (3.7, 4.5)], others=[(0.0, 2.4), (4.6, 9.0)]))
    assert [e.direction for e in ev] == ["out"]
    ev, _ = run(frames(10.0, door=[(2.0, 3.5), (5.8, 6.6)], others=[(0.0, 2.4), (6.7, 10.0)]))
    assert [e.direction for e in ev] == ["out", "in"]
    assert ev[1].t >= 5.7


def test_f_tailgate():
    ev, _ = run(frames(8.0, door=[(1.0, 2.4), (4.0, 8.0)], others=[(1.9, 8.0)]))
    assert [e.direction for e in ev] == ["in", "in"]
    assert ev[1].t == pytest.approx(4.0)
    assert ev[1].confidence == 0.5
    assert ev[1].long_crossing is False


def test_g_merge():
    ev, _ = run(frames(7.0, door=[(1.0, 6.0)], others=[(1.5, 7.0)]))
    assert len(ev) == 1
    assert ev[0].direction == "in"
    assert ev[0].t == pytest.approx(5.5)
    assert ev[0].long_crossing is True


def test_h_long_crossing_from_duration():
    ev, _ = run(frames(7.0, door=[(1.0, 5.0)], others=[(1.5, 7.0)]))
    assert len(ev) == 1
    assert ev[0].t == pytest.approx(5.1)
    assert ev[0].long_crossing is True


def test_i_same_tick_no_outside():
    ev, _ = run(frames(8.0, door=[(1.0, 2.0)], others=[(1.0, 2.0)]))
    assert ev == []


def test_at_most_one_per_kind_per_tick():
    ev, _ = run(frames(8.0, door=[(1.0, 2.4), (4.0, 8.0)], others=[(1.9, 8.0)]))
    times = [(e.direction, e.t) for e in ev]
    assert len(times) == len(set(times))


# ---------------------------------------------------------------- several door links (A1.15, diamond layout)
DIAMOND = ["0-1", "2-3", "0-3", "0-2", "1-3"]
PHONE_LINKS = ["0-2", "2-3"]          # phone in front of the door -> C6 and -> CAM


def spans_run(until, spans, sm):
    """spans: {link: [(start, end), ...]} at 0.1 s steps; returns the crossings."""
    out = []
    for k in range(int(round(until * 10)) + 1):
        t = tk(k)
        active = {link: any(a - 1e-9 <= t <= b + 1e-9 for a, b in spans.get(link, [])) for link in DIAMOND}
        out += sm.update(active, t)
    return out


def test_door_links_list_counts_an_entry_through_both_phone_links():
    sm = DoorStateMachine(DIAMOND, door_link=PHONE_LINKS)
    ev = spans_run(6.0, {"0-2": [(1.0, 2.4)], "2-3": [(1.0, 2.4)], "0-3": [(1.9, 6.0)], "0-1": [(2.2, 6.0)]}, sm)
    assert [e.direction for e in ev] == ["in"]
    assert sm.door_links == PHONE_LINKS and sm.door_link == "0-2"


def test_one_door_link_misses_that_entry():
    # with only 0-2 as the door, 2-3 fires with it and reads as "inside": no outside signature, no IN
    sm = DoorStateMachine(DIAMOND, door_link="0-2")
    ev = spans_run(6.0, {"0-2": [(1.0, 2.4)], "2-3": [(1.0, 2.4)], "0-3": [(1.9, 6.0)], "0-1": [(2.2, 6.0)]}, sm)
    assert ev == []


def test_door_links_list_counts_an_exit():
    sm = DoorStateMachine(DIAMOND, door_link=PHONE_LINKS)
    ev = spans_run(8.0, {"0-3": [(0.0, 2.6)], "1-3": [(0.0, 2.6)], "2-3": [(2.5, 3.4)], "0-2": [(2.6, 3.4)]}, sm)
    assert [e.direction for e in ev] == ["out"]


def test_door_links_list_must_not_be_empty():
    with pytest.raises(ValueError):
        DoorStateMachine(DIAMOND, door_link=[])
# ---------------------------------------------------------------- occupied room (A3.4b)
def zframes(until, door=(), inside=()):
    """[(t, z)] at 0.1 s steps. `door`: (start, end, z) on 0-3; `inside`: (start, end, link, z) on other links."""
    out = []
    for k in range(int(round(until * 10)) + 1):
        t = tk(k)
        z = {link: 0.0 for link in LINKS}
        for a, b, v in door:
            if a - 1e-9 <= t <= b + 1e-9:
                z["0-3"] = v
        for a, b, link, v in inside:
            if a - 1e-9 <= t <= b + 1e-9:
                z[link] = v
        out.append((t, z))
    return out


def zrun(seq, use_z=True, sm=None):
    sm = sm or DoorStateMachine(LINKS)
    events = []
    for t, z in seq:
        active = {link: z[link] >= 5.0 for link in LINKS}
        events += sm.update(active, t, z=z if use_z else None)
    return events, sm


def test_occupied_second_person_in():
    # person 1 keeps moving on 0-2; person 2 crosses the door, then moves on 1-3 too
    seq = zframes(9.0, door=[(3.0, 4.0, 15.0)], inside=[(0.0, 9.0, "0-2", 6.0), (4.2, 9.0, "1-3", 6.0)])
    ev, _ = zrun(seq)
    assert [e.direction for e in ev] == ["in"]
    assert ev[0].confidence == pytest.approx(0.45)
    assert ev[0].t == pytest.approx(6.1)        # door fell at 4.1, decided compare_s later


def test_occupied_without_z_is_unchanged():
    seq = zframes(9.0, door=[(3.0, 4.0, 15.0)], inside=[(0.0, 9.0, "0-2", 6.0), (4.2, 9.0, "1-3", 6.0)])
    ev, _ = zrun(seq, use_z=False)
    assert ev == []


def test_occupied_one_of_two_leaves():
    seq = zframes(9.0, door=[(3.0, 4.0, 20.0)], inside=[(0.0, 9.0, "0-2", 6.0), (0.0, 2.9, "1-3", 6.0)])
    ev, _ = zrun(seq)
    assert [e.direction for e in ev] == ["out"]


def test_occupied_no_change_inside_counts_nothing():
    seq = zframes(9.0, door=[(3.0, 4.0, 15.0)], inside=[(0.0, 9.0, "0-2", 6.0)])
    ev, _ = zrun(seq)
    assert ev == []


def test_occupied_door_not_dominant_counts_nothing():
    seq = zframes(9.0, door=[(3.0, 4.0, 9.0)], inside=[(0.0, 9.0, "0-2", 6.0), (4.2, 9.0, "1-3", 6.0)])
    ev, _ = zrun(seq)
    assert ev == []


def test_occupied_short_blip_counts_nothing():
    seq = zframes(9.0, door=[(3.0, 3.1, 15.0)], inside=[(0.0, 9.0, "0-2", 6.0), (3.3, 9.0, "1-3", 6.0)])
    ev, _ = zrun(seq)
    assert ev == []


def test_empty_room_in_with_z_counts_once():
    # the normal IN (outside, then inside) must not also be counted by the occupied-room path
    seq = zframes(9.0, door=[(1.0, 2.4, 15.0)], inside=[(1.9, 9.0, "0-2", 6.0)])
    ev, _ = zrun(seq)
    assert [e.direction for e in ev] == ["in"]


def test_two_people_one_after_the_other():
    # 1st enters an empty room (normal IN), keeps moving; 2nd enters 5 s later (occupied-room IN)
    seq = zframes(14.0, door=[(1.0, 2.4, 15.0), (7.0, 8.0, 18.0)],
                  inside=[(1.9, 14.0, "0-2", 6.0), (8.2, 14.0, "1-3", 6.0)])
    ev, _ = zrun(seq)
    assert [e.direction for e in ev] == ["in", "in"]


def test_occupied_room_with_two_door_links():
    # A1.15 + A3.4b: person 1 keeps moving on 0-3; person 2 comes in past the phone (both door links), then moves on 1-3
    sm = DoorStateMachine(DIAMOND, door_link=PHONE_LINKS)
    events = []
    for k in range(91):
        t = tk(k)
        z = {link: 0.0 for link in DIAMOND}
        z["0-3"] = 6.0
        if 3.0 - 1e-9 <= t <= 4.0 + 1e-9:
            z["0-2"], z["2-3"] = 15.0, 14.0
        if t >= 4.2 - 1e-9:
            z["1-3"] = 6.0
        events += sm.update({link: z[link] >= 5.0 for link in DIAMOND}, t, z=z)
    assert [e.direction for e in events] == ["in"]
