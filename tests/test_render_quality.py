import shutil
import subprocess

import av
import numpy as np
import pytest

import main as pipeline


def _frame_at(path, seconds):
    with av.open(str(path)) as container:
        for frame in container.decode(video=0):
            if frame.time >= seconds:
                return frame.to_ndarray(format="rgb24")
    raise AssertionError(f"No frame at {seconds}s")


@pytest.mark.parametrize("position", [
    {"x": -0.1, "y": 0.5}, {"x": 0.5, "y": float("nan")},
    {"x": "0.5", "y": 0.5}, {"x": 0.5}, "center",
])
def test_invalid_dragged_meme_position_is_rejected(position):
    with pytest.raises(ValueError, match="Position du mème invalide"):
        pipeline.get_overlay_xy({"position_xy": position})


def test_normal_render_uses_single_full_height_video(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "source.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=blue:s=320x240:r=5",
        "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    monkeypatch.setattr(pipeline, "detect_facecam", lambda *args: pytest.fail("camera detection called"))
    output = tmp_path / "normal.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": "normal", "start_time": 0, "end_time": 1},
        {"cuts_to_keep": [{"start": 0, "end": 1}],
         "zoom_events": [{"start": 0, "end": 0.8, "scale": 1.1, "target": "facecam"}]},
        [], output, mode="normal",
    )
    with av.open(str(output)) as container:
        assert container.streams.video[0].codec_context.format.name == "yuv420p"
    frame = _frame_at(output, 0.4)
    assert frame.shape[:2] == (1920, 1080)
    assert frame[200, 540, 2] > 180 and frame[1700, 540, 2] > 180
    data = output.read_bytes()
    assert 0 <= data.find(b"moov") < data.find(b"mdat")


def test_normal_gameplay_render_keeps_both_edges_of_a_wide_source(tmp_path, monkeypatch):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    source = tmp_path / "source.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=black:s=640x360:r=10:d=1,"
        "drawbox=x=0:y=110:w=80:h=140:color=red:t=fill,"
        "drawbox=x=560:y=110:w=80:h=140:color=blue:t=fill",
        "-c:v", "libx264", str(source),
    ], check=True, capture_output=True)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "ENHANCEMENT_PRESET", "gaming")
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    out = tmp_path / "gameplay.mp4"
    pipeline.render_clip_with_ffmpeg(
        source, {"clip_id": "gameplay", "start_time": 0, "end_time": 1},
        {"cuts_to_keep": [{"start": 0, "end": 1}]}, [], out, mode="normal",
    )
    frame = _frame_at(out, 0.4)
    assert frame.shape[:2] == (1920, 1080)
    assert frame[950, 60, 0] > 170
    assert frame[950, 1020, 2] > 170


@pytest.mark.parametrize("preset", list(pipeline.enhancements.QUICK_UPGRADE_PRESETS))
def test_real_render_with_each_visual_style_keeps_size_and_duration(tmp_path, monkeypatch, preset):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "source.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=2",
        "-f", "lavfi", "-i", "sine=d=2", "-shortest",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    monkeypatch.setattr(pipeline, "ENHANCEMENT_PRESET", preset)
    plain = tmp_path / "plain.mp4"
    styled = tmp_path / "styled.mp4"
    words = [{"word": "Salut", "start": 0.2, "end": 0.6}, {"word": "tout", "start": 0.7, "end": 1.0}]
    for out, name in ((plain, ""), (styled, preset)):
        monkeypatch.setattr(pipeline, "ENHANCEMENT_PRESET", name)
        pipeline.render_clip_with_ffmpeg(
            video, {"clip_id": f"c_{out.stem}", "start_time": 0, "end_time": 2},
            {"cuts_to_keep": [{"start": 0, "end": 2}]}, words, out, mode="normal",
        )
    frame = _frame_at(styled, 1.0)
    assert frame.shape[:2] == (1920, 1080)
    assert abs(pipeline.get_video_duration(styled) - 2.0) < 0.25
    assert np.abs(frame.astype(int) - _frame_at(plain, 1.0).astype(int)).mean() > 0.5


def test_visual_style_is_off_by_default_and_filters_are_empty():
    assert pipeline.ENHANCEMENT_PRESET == ""
    assert pipeline.enhancements.build_video_filter(pipeline.enhancements.get_preset("")) == ""
    assert pipeline.enhancements.subtitle_animation_tags("") == ""


def test_streamer_reaction_gaming_gives_the_facecam_half_the_frame(tmp_path, monkeypatch):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    source = tmp_path / "source.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        "color=blue:s=320x180:r=15:d=1,drawbox=x=240:y=0:w=80:h=60:color=red:t=fill",
        "-c:v", "libx264", str(source),
    ], capture_output=True, check=True)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "ENHANCEMENT_PRESET", "streamer_reaction")
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    output = tmp_path / "reaction.mp4"
    pipeline.render_clip_with_ffmpeg(
        source, {"clip_id": "reaction", "start_time": 0, "end_time": 1},
        {"cuts_to_keep": [{"start": 0, "end": 1}]},
        [{"word": word, "start": i * 0.15, "end": (i + 1) * 0.15}
         for i, word in enumerate(("quelle", "action", "incroyable"))],
        output, detected_camera={"cam_x": 1440, "cam_y": 0, "cam_w": 480, "cam_h": 360}, mode="gaming",
    )
    frame = _frame_at(output, 0.13)
    assert frame[940, 540, 0] > 180 and frame[980, 540, 2] > 180
    red, green, blue = frame.transpose(2, 0, 1)
    yellow_rows, _ = np.where((red > 200) & (green > 150) & (blue < 130))
    assert yellow_rows.size > 500
    assert 960 < yellow_rows.min() <= yellow_rows.max() < 1120
    ass = (tmp_path / "reaction" / "subs.ass").read_text(encoding="utf-8")
    captions = [line.split(",", 9)[-1] for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(captions) == 2
    assert "QUELLE" in captions[0] and "ACTION" in captions[0] and "INCROYABLE" in captions[1]


def test_social_subtitles_stay_above_mobile_controls_and_highlight_only_spoken_word(tmp_path):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    ass = tmp_path / "subs.ass"
    pipeline.build_ass_subtitles(
        [{"word": "Gauche", "start": 0.0, "end": 0.2}, {"word": "Droite", "start": 0.4, "end": 0.6}],
        0, 1, ass, animation="slide_bottom",
    )
    video = tmp_path / "subs.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=gray:s=1080x1920:r=30:d=0.8",
        "-vf", "subtitles=subs.ass", "-c:v", "libx264", "-preset", "ultrafast", str(video),
    ], cwd=tmp_path, capture_output=True, check=True)

    for time, active_side in [(0.03, "left"), (0.3, None), (0.47, "right")]:
        frame = _frame_at(video, time)
        red, green, blue = frame.transpose(2, 0, 1)
        white = (red > 210) & (green > 210) & (blue > 210)
        yellow = (red > 200) & (green > 150) & (blue < 130)
        rows, _ = np.where(white | yellow)
        assert rows.size > 500
        assert rows.max() < 1600
        assert (yellow[:, :510].sum() > 200) == (active_side == "left")
        assert (yellow[:, 570:].sum() > 200) == (active_side == "right")


def test_gaming_rgb_accent_only_appears_at_spaced_zoom_starts(tmp_path):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    effect = pipeline.enhancements.build_effects_filter(
        ["glitch"], duration=3.2, accent_times=[2.9, 1.2, 0.8],
    )
    output = tmp_path / "accents.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        "color=gray:s=96x96:r=100:d=3.2,drawbox=x=38:y=10:w=20:h=76:color=white:t=fill",
        "-vf", effect, "-c:v", "libx264", "-preset", "ultrafast", str(output),
    ], capture_output=True, check=True)
    for time, active in [(0.01, False), (0.83, True), (1.23, False), (2.53, False), (2.93, True)]:
        pixels = _frame_at(output, time)[20:76].astype(int)
        assert ((np.ptp(pixels, axis=2) > 30).sum() > 100) == active


def test_dynamic_zoom_keeps_moving_after_old_cap_without_excessive_crop(tmp_path):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    effect = pipeline.enhancements.build_effects_filter(["cinematic_zoom"], 640, 360, duration=15)
    output = tmp_path / "zoom.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        "color=black:s=640x360:r=30:d=15,drawbox=x=120:y=90:w=400:h=180:color=white:t=fill",
        "-vf", effect, "-c:v", "libx264", "-preset", "ultrafast", str(output),
    ], capture_output=True, check=True)
    widths = [(_frame_at(output, t)[180, :, 0] > 200).sum() for t in (0, 6, 10, 14)]
    assert widths[0] < widths[1] < widths[2] < widths[3]
    assert widths[-1] / widths[0] == pytest.approx(1.06, abs=0.01)


@pytest.mark.parametrize("filename", ["../outside.mp4", r"..\outside.mp4", "folder/file.mp4"])
def test_asset_path_rejects_names_outside_the_library(tmp_path, filename):
    with pytest.raises(ValueError, match="dossier autorisé"):
        pipeline._resolve_asset_path(tmp_path, filename, "Mème")


def test_render_keeps_transcribed_audio_instead_of_silent_surround_track(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg") or shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    video = tmp_path / "source.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=blue:s=320x240:r=5",
        "-f", "lavfi", "-i", "sine=frequency=300",
        "-f", "lavfi", "-i", "anullsrc=cl=5.1",
        "-map", "0:v", "-map", "1:a", "-map", "2:a",
        "-disposition:a:0", "0", "-disposition:a:1", "default",
        "-t", "1.5", "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    output = tmp_path / "output.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": "clip", "start_time": 0, "end_time": 1.5},
        {"cuts_to_keep": [{"start": 0, "end": 1.5}]}, [], output, mode="normal",
    )
    with av.open(str(output)) as container:
        assert container.streams.audio[0].codec_context.channels == 1
        assert any(np.max(np.abs(frame.to_ndarray())) > 0.02 for frame in container.decode(audio=0))


@pytest.mark.parametrize("kind", ["png", "mp4", "gif"])
def test_real_render_keeps_memes_visible_and_syncs_cuts(tmp_path, monkeypatch, kind):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "source.mp4"
    memes = tmp_path / "memes"
    memes.mkdir()
    sfx = tmp_path / "sfx"
    sfx.mkdir()
    meme = memes / f"meme.{kind}"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        "color=blue:s=320x240:r=10,drawbox=x=160:y=0:w=160:h=240:color=yellow:t=fill",
        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if kind == "png":
        args = ["-frames:v", "1"]
        source = "color=red:s=160x120:r=10"
    else:
        args = ["-t", "1"]
        if kind == "mp4":
            args += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        source = "color=red:s=160x120:r=10,drawbox=color=green:t=fill:enable='gte(t,0.5)'"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", source, *args, str(meme)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "sine=frequency=880",
                    "-t", "0.5", str(sfx / "effect.wav")],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MEMES_DIR", memes)
    monkeypatch.setattr(pipeline, "SFX_DIR", sfx)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    output = tmp_path / "result.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": "clip", "start_time": 0, "end_time": 3},
        {"cuts_to_keep": [{"start": 0, "end": 1.25}, {"start": 2, "end": 3}],
         "overlays": [{"time": 2.2, "duration": 0.8, "position": "center",
                       "meme_file": meme.name, "sfx_file": "effect.wav"}]},
        [{"word": "apres", "start": 2.2, "end": 2.5}],
        output, {"cam_x": 960, "cam_y": 0, "cam_w": 960, "cam_h": 1080},
    )
    assert pipeline.get_video_duration(output) == pytest.approx(2.25, abs=0.15)
    subs = (tmp_path / "clip" / "subs.ass").read_text(encoding="utf-8")
    assert "0:00:01.45" in subs and "apres" in subs
    before = _frame_at(output, 0.8)[960, 540]
    during = _frame_at(output, 1.7)[960, 540]
    later = _frame_at(output, 2.0)[960, 540]
    camera = _frame_at(output, 0.8)[300, 540]
    assert camera[0] > 180 and camera[1] > 180 and camera[2] < 80
    assert during[0] > 180 and during[0] > before[0] + 80
    def audio_rms(path):
        samples = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(path), "-t", "0.5", "-ac", "1",
             "-f", "f32le", "-"], check=True, stdout=subprocess.PIPE,
        ).stdout
        return np.sqrt(np.mean(np.frombuffer(samples, dtype="<f4") ** 2))
    assert audio_rms(output) / audio_rms(video) > 0.8
    if kind == "png":
        assert later[0] > 180
    else:
        assert later[1] > later[0] + 40


def test_subtitles_map_only_words_in_kept_segments(tmp_path):
    cuts = [{"start": 0, "end": 1}, {"start": 3, "end": 4}]
    assert pipeline._map_interval_to_cuts(0.5, 3.5, cuts) == [(0.5, 1.0), (1.0, 1.5)]
    assert pipeline._map_interval_to_cuts(1.5, 2.5, cuts) == []
    assert pipeline._map_interval_to_cuts(3, 3, cuts, include_points=True) == [(1, 1)]
    assert pipeline._map_interval_to_cuts(1, 1, cuts, include_points=True) == []
    path = tmp_path / "subs.ass"
    pipeline.build_ass_subtitles([{"word": "fin", "start": 1.9, "end": 2.0}], 0, 2, path)
    assert "0:00:02.00" in path.read_text(encoding="utf-8")


def test_subtitles_group_rapid_speech_for_reading(tmp_path):
    words = [
        {"word": word, "start": start, "end": end}
        for word, start, end in [
            ("un", 0.0, 0.04), ("deux", 0.04, 0.08), ("trois", 0.08, 0.12),
            ("quatre", 0.15, 0.2), ("cinq", 0.2, 0.25), ("six", 0.25, 0.3),
        ]
    ]
    path = tmp_path / "subs.ass"
    pipeline.build_ass_subtitles(words, 0, 1, path)
    text = path.read_text(encoding="utf-8")
    events = [line.split(",", 9) for line in text.splitlines() if line.startswith("Dialogue:")]
    assert len(events) == 1
    assert events[0][2] >= "0:00:00.60"
    assert "un" in events[0][9] and "six" in events[0][9]


def test_subtitles_keep_a_short_sentence_together(tmp_path):
    words = [{"word": word, "start": i * 0.25, "end": i * 0.25 + 0.2}
             for i, word in enumerate(("I", "got", "two", "of", "them."))]
    path = tmp_path / "subs.ass"
    pipeline.build_ass_subtitles(words, 0, 2, path)
    events = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("Dialogue:")]
    assert len(events) == 1
    assert "two" in events[0] and "them." in events[0]


def test_subtitles_keep_punctuation_with_the_preceding_words_and_respect_pauses(tmp_path):
    words = [{"word": word, "start": start, "end": end} for word, start, end in [
        ("Je", 0, 0.10), ("pars", 0.10, 0.34), ("!", 0.34, 0.34),
        ("Je", 1.2, 1.35), ("reviens", 1.35, 1.47),
    ]]
    path = tmp_path / "subs.ass"
    pipeline.build_ass_subtitles(words, 0, 1.6, path)
    events = [line.split(",", 9) for line in path.read_text(encoding="utf-8").splitlines()
              if line.startswith("Dialogue:")]
    assert len(events) == 2
    assert "pars !" in events[0][9]
    assert events[0][2] < events[1][1]
    assert events[1][2] == "0:00:01.60"


def test_subtitles_keep_simultaneous_words_visible(tmp_path):
    words = [{"word": word, "start": 0.1, "end": 0.4}
             for word in ("un", "deux", "trois", "quatre")]
    path = tmp_path / "subs.ass"
    pipeline.build_ass_subtitles(words, 0, 1, path)
    events = [line for line in path.read_text(encoding="utf-8").splitlines()
              if line.startswith("Dialogue:")]
    assert len(events) == 1
    for word in ("un", "deux", "trois", "quatre"):
        assert word in events[0]


def test_ass_time_rolls_over_at_minute_and_hour():
    assert pipeline.format_ass_time(59.999) == "0:01:00.00"
    assert pipeline.format_ass_time(3599.999) == "1:00:00.00"


def test_speech_ducking_intervals_follow_cuts():
    cuts = [{"start": 0, "end": 1}, {"start": 3, "end": 4}]
    mapped = [
        {"start": start, "end": end}
        for word_start, word_end in [(0.8, 1.2), (2, 2.5), (3.1, 3.4)]
        for start, end in pipeline._map_interval_to_cuts(word_start, word_end, cuts)
    ]
    intervals = pipeline._speech_intervals(mapped)
    assert len(intervals) == 1
    assert intervals[0] == pytest.approx((0.8, 1.4))


def test_real_background_music_is_ducked_during_transcribed_speech(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "source.mp4"
    music = tmp_path / "music"
    music.mkdir()
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=blue:s=320x240:r=5",
        "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000", "-t", "2.4",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000",
        "-t", "0.5", str(music / "serious.wav"),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MUSIC_DIR", music)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    output = tmp_path / "output.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": "clip", "start_time": 0, "end_time": 2.4},
        {"cuts_to_keep": [{"start": 0, "end": 2.4}], "music_file": "serious.wav"},
        [{"word": "bonjour", "start": 0.1, "end": 1.0}], output, mode="normal",
    )
    assert pipeline.get_video_duration(output) == pytest.approx(2.4, abs=0.15)
    samples = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(output), "-ac", "1", "-ar", "48000",
         "-f", "f32le", "-"], check=True, stdout=subprocess.PIPE,
    ).stdout
    audio = np.frombuffer(samples, dtype="<f4")
    def relative_music(start):
        segment = audio[int(start * 48000):int((start + 0.5) * 48000)]
        spectrum = np.abs(np.fft.rfft(segment))
        return spectrum[500] / spectrum[110]
    assert relative_music(0.3) < relative_music(1.3) * 0.6


def test_real_background_music_works_with_video_without_audio(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "source.mp4"
    music = tmp_path / "music"
    music.mkdir()
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=blue:s=320x240:r=5",
        "-t", "1", "-c:v", "libx264", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "sine=frequency=1000",
        "-t", "0.2", str(music / "serious.wav"),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MUSIC_DIR", music)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    output = tmp_path / "output.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": "clip", "start_time": 0, "end_time": 1},
        {"cuts_to_keep": [{"start": 0, "end": 1}], "music_file": "serious.wav"},
        [], output, mode="normal",
    )
    with av.open(str(output)) as container:
        assert container.streams.audio
        assert container.duration / av.time_base == pytest.approx(1, abs=0.15)


def test_real_transition_fades_at_cut_without_shortening(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    parts = []
    for color in ("blue", "red"):
        part = tmp_path / f"{color}.mp4"
        subprocess.run([
            ffmpeg, "-y", "-f", "lavfi", "-i", f"color={color}:s=160x120:r=10",
            "-f", "lavfi", "-i", "sine=frequency=440", "-t", "1",
            "-c:v", "libx264", "-c:a", "aac", str(part),
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        parts.append(part)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    output = tmp_path / "transition.mp4"
    pipeline._merge_with_crossfades(parts, output, [{"at_cut": 0, "duration": 0.4}], 2)
    assert pipeline.get_video_duration(output) == pytest.approx(2, abs=0.15)
    assert _frame_at(output, 0.9)[60, 80, 2] < _frame_at(output, 0.2)[60, 80, 2] / 2
    assert _frame_at(output, 1.0)[60, 80, 0] < _frame_at(output, 1.6)[60, 80, 0] / 2


def test_elision_split_by_clip_start_keeps_its_first_letter():
    words = [{"word": "Maman,", "start": 0.2, "end": 0.6}, {"word": "c", "start": 0.8, "end": 1.0},
             {"word": "'est", "start": 1.05, "end": 1.3}, {"word": "un", "start": 1.3, "end": 1.5}]
    mapped = pipeline._map_words_to_cuts(words, 1.0, [{"start": 0, "end": 2}])
    assert [word["word"] for word in mapped] == ["c'est", "un"]


def _red_meme_render(tmp_path, monkeypatch, position):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    video, memes = tmp_path / "source.mp4", tmp_path / "memes"
    memes.mkdir()
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=blue:s=320x240:r=10", "-t", "1",
                    "-c:v", "libx264", str(video)], check=True, capture_output=True)
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=red:s=64x48", "-frames:v", "1",
                    str(memes / "red.png")], check=True, capture_output=True)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MEMES_DIR", memes)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    output = tmp_path / f"{position}.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": position, "start_time": 0, "end_time": 1},
        {"cuts_to_keep": [{"start": 0, "end": 1}],
         "overlays": [{"time": 0, "duration": 1, "meme_file": "red.png", "position": position}]},
        [{"word": "bonjour", "start": 0.1, "end": 0.9}], output, mode="normal",
    )
    column = _frame_at(output, 0.5)[:, 540].astype(int)
    red = (column[:, 0] > 180) & (column[:, 1] < 100) & (column[:, 2] < 100)
    return red, pipeline.subtitle_band()


@pytest.mark.parametrize("position", ["bottom_right", "bottom_left", "center"])
def test_preset_meme_positions_never_cover_subtitles(tmp_path, monkeypatch, position):
    red, (top, bottom) = _red_meme_render(tmp_path, monkeypatch, position)
    assert red.any()
    assert not red[top:bottom].any()


def test_gaming_render_without_webcam_uses_full_gameplay_with_square_pixels(tmp_path, monkeypatch):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    source = tmp_path / "source.mp4"
    # Zone rouge à l'emplacement de la webcam par défaut : elle ne doit pas remplir le haut du rendu
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        "color=green:s=1280x720:r=10:d=1,drawbox=x=880:y=533:w=220:h=187:color=red:t=fill",
        "-c:v", "libx264", str(source),
    ], check=True, capture_output=True)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    monkeypatch.setattr(pipeline, "detect_facecam", lambda *args: None)
    output = tmp_path / "nocam.mp4"
    pipeline.render_clip_with_ffmpeg(
        source, {"clip_id": "nocam", "start_time": 0, "end_time": 1},
        {"cuts_to_keep": [{"start": 0, "end": 1}]}, [], output, mode="gaming",
    )
    frame = _frame_at(output, 0.5)
    assert frame[300, 540, 0] < 150
    assert frame[960, 300, 1] > 100
    with av.open(str(output)) as container:
        assert container.streams.video[0].sample_aspect_ratio in (None, 1)


def test_gaming_render_with_webcam_has_square_pixels(tmp_path, monkeypatch):
    ffmpeg = shutil.which(pipeline.FFMPEG)
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    source = tmp_path / "source.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=10:d=1",
                    "-c:v", "libx264", str(source)], check=True, capture_output=True)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    output = tmp_path / "cam.mp4"
    pipeline.render_clip_with_ffmpeg(
        source, {"clip_id": "cam", "start_time": 0, "end_time": 1},
        {"cuts_to_keep": [{"start": 0, "end": 1}]}, [], output,
        detected_camera={"cam_x": 1590, "cam_y": 99, "cam_w": 330, "cam_h": 340}, mode="gaming",
    )
    with av.open(str(output)) as container:
        assert container.streams.video[0].sample_aspect_ratio in (None, 1)
