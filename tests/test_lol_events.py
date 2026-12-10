import json
import threading

import pytest

import lol_events


def test_live_events_keep_timestamps_and_assist_count_without_names():
    class Response:
        status_code = 200
        is_redirect = False

        def __init__(self, value):
            self.value = value

        def raise_for_status(self):
            pass

        def json(self):
            return self.value

    class Session:
        def get(self, url, **kwargs):
            if url.endswith("/gamestats"):
                return Response({"gameTime": 100})
            return Response({"Events": [
                {"EventName": "ChampionKill", "EventID": 3, "EventTime": 95,
                 "KillerName": "private", "Assisters": ["private", "private"]},
                {"EventName": "ChampionKill", "EventID": 4, "EventTime": 120,
                 "Assisters": []},
                {"EventName": "GameStart", "EventID": 0, "EventTime": 0},
            ]})

    now, events = lol_events.read_live_events(Session())
    assert now == 100
    assert events == [{"id": 3, "time": 95.0, "type": "kill", "assists": 2}]


def test_live_events_reject_redirects():
    class Response:
        status_code = 302
        is_redirect = True

        def raise_for_status(self):
            pass

    class Session:
        def get(self, url, **kwargs):
            assert kwargs["allow_redirects"] is False
            return Response()

    with pytest.raises(ValueError, match="[Rr]edirection"):
        lol_events.read_live_events(Session())


def test_recorded_events_align_to_video_and_filter_outside(tmp_path):
    path = tmp_path / "events.json"
    events = [{"id": n, "time": t, "type": "kill", "assists": 1}
              for n, t in enumerate((220, 238, 254.3, 273))]
    lol_events.save_events(path, events)
    assert [event["time"] for event in lol_events.load_video_events(path, 238, 35)] == pytest.approx([0, 16.3])
    assert json.loads(path.read_text(encoding="utf-8"))["source"] == "league_live"


def test_monitor_saves_events_and_stops(tmp_path, monkeypatch):
    stop = threading.Event()
    monkeypatch.setattr(lol_events, "read_live_events", lambda session: (
        100, [{"id": 1, "time": 90.0, "type": "kill", "assists": 1}]))
    path = tmp_path / "events.json"
    lol_events.monitor_live_events(path, stop, lambda seconds, count: stop.set())
    assert lol_events.load_video_events(path, 30, 100)[0]["time"] == 60


def test_monitor_rejects_replay_seek_and_keeps_saved_events(tmp_path, monkeypatch):
    class Stop:
        def is_set(self):
            return False

        def wait(self, _):
            pass

    responses = iter([
        (100, [{"id": 1, "time": 90.0, "type": "kill", "assists": 1}]),
        (70, []),
    ])
    monkeypatch.setattr(lol_events, "read_live_events", lambda session: next(responses))
    path = tmp_path / "events.json"
    with pytest.raises(ValueError, match="reculé"):
        lol_events.monitor_live_events(path, Stop(), lambda *args: None)
    assert lol_events.load_video_events(path, 30, 100)[0]["time"] == 60


def test_events_create_protected_bounded_clip():
    events = [{"time": 200, "type": "kill", "assists": 1},
              {"time": 211, "type": "kill", "assists": 0}]
    clips = lol_events.add_event_clips([], events, 300)
    assert len(clips) == 1
    assert clips[0]["start_time"] == 125
    assert clips[0]["end_time"] == 219
    assert clips[0]["protected_game_event"]
    assert clips[0]["end_time"] - clips[0]["start_time"] <= 180


def test_covered_event_preserves_context_in_existing_clip():
    clips = [{"clip_id": "clip_01", "start_time": 190, "end_time": 220}]
    result = lol_events.add_event_clips(clips, [{"time": 200}], 300)
    assert len(result) == 1
    assert result[0]["start_time"] == 125
    assert result[0]["protected_game_event"]


def test_event_merges_all_overlapping_clips_without_duplicates():
    clips = [{"clip_id": "clip_01", "start_time": 100, "end_time": 120},
             {"clip_id": "clip_02", "start_time": 130, "end_time": 140}]
    result = lol_events.add_event_clips(clips, [{"time": 160}], 300)
    assert len(result) == 1
    assert (result[0]["start_time"], result[0]["end_time"]) == (85, 168)
    assert result[0]["protected_game_event"]


def test_long_overlapping_events_are_split_without_cutting_events():
    clips = [{"clip_id": "clip_01", "start_time": 0, "end_time": 180},
             {"clip_id": "clip_02", "start_time": 180, "end_time": 360}]
    events = [{"time": 170}, {"time": 200}, {"time": 300}]
    result = sorted(lol_events.add_event_clips(clips, events, 400), key=lambda clip: clip["start_time"])
    assert len({clip["clip_id"] for clip in result}) == len(result)
    assert all(clip["end_time"] - clip["start_time"] <= 180 for clip in result)
    assert all(left["end_time"] <= right["start_time"] for left, right in zip(result, result[1:]))
    for event in events:
        assert any(clip["start_time"] <= event["time"] and clip["end_time"] >= event["time"] + 8
                   and clip["protected_game_event"] for clip in result)


@pytest.mark.parametrize(("text", "expected"), [
    ("Player has slain Opponent!", True),
    ("ENNEMI TUÉ", True),
    ("Double Kill!", True),
    ("slain minions in chat", False),
])
def test_lol_announcement_detection(text, expected):
    assert lol_events._is_kill_announcement(text) is expected
