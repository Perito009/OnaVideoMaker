import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from openai import OpenAI
from PySide6.QtCore import QPoint, QThread, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import desktop_app
import llm_providers
import main as pipeline


def test_release_version_is_consistent_across_app_installer_and_build():
    root = Path(__file__).parent.parent
    installer = (root / "installer.iss").read_text(encoding="utf-8-sig")
    build = (root / "build.ps1").read_text(encoding="utf-8-sig")
    version_info = (root / "version_info.txt").read_text(encoding="utf-8-sig")
    version = re.search(r"^AppVersion=(.+)$", installer, re.MULTILINE)
    assert version is not None and version.group(1).strip() == desktop_app.APP_VERSION
    assert f"Building OnaVideoMaker v{desktop_app.APP_VERSION}" in build
    for field in ("FileVersion", "ProductVersion"):
        assert f"StringStruct('{field}', '{desktop_app.APP_VERSION}')" in version_info
    version_tuple = tuple(map(int, desktop_app.APP_VERSION.split("."))) + (0,)
    for field in ("filevers", "prodvers"):
        assert re.search(rf"\b{field}=\s*{re.escape(str(version_tuple))}", version_info)
    assert desktop_app._is_newer_version(desktop_app.APP_VERSION, "1.0.7")
    assert not desktop_app._is_newer_version("v1.0.7", desktop_app.APP_VERSION)


def test_build_refuses_to_delete_existing_output(tmp_path):
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        pytest.skip("PowerShell unavailable")
    app_dir = tmp_path / "OnaVideoMaker"
    app_dir.mkdir()
    existing = app_dir / "keep.txt"
    existing.write_text("existing output", encoding="utf-8")
    script = Path(__file__).parent.parent / "build.ps1"
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-File", str(script),
         "-OutputDirectory", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "Build output already exists" in result.stderr
    assert existing.read_text(encoding="utf-8") == "existing output"


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, monkeypatch):
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: {})
    for config in llm_providers.PROVIDERS.values():
        monkeypatch.delenv(config["env_key"], raising=False)
    win = desktop_app.MainWindow()
    yield win
    win.close()


@pytest.mark.parametrize("provider", list(llm_providers.PROVIDERS))
def test_worker_routes_both_agents_to_selected_provider(provider, tmp_path, monkeypatch):
    requests = []
    clip = {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test"}
    replies = [{"clips": [clip]}, {"cuts_to_keep": [{"start": 0, "end": 1}]}]

    def handle(request):
        requests.append(request)
        body = {
            "id": "test", "object": "chat.completion", "created": 0, "model": "test",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(replies[len(requests) - 1])}}],
        }
        return httpx.Response(200, json=body)

    def client_factory(**kwargs):
        return OpenAI(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle)))

    monkeypatch.setattr(llm_providers, "OpenAI", client_factory)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 0, "end": 0.5}
    ])
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {"available_memes": [], "available_sfx": []})
    cfg = {
        "provider": provider, "llm_key": "test-key", 
        "model": llm_providers.PROVIDERS[provider]["models"][0], "cam_w": 360,
        "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    }
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, cfg)
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()

    assert finished == [(True, "Terminé !")]
    assert len(requests) == 2
    for request in requests:
        assert str(request.url) == llm_providers.PROVIDERS[provider]["base_url"].rstrip("/") + "/chat/completions"
        if provider == "Mistral AI":
            assert str(request.url) == "https://api.mistral.ai/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == cfg["model"]
        assert body["response_format"] == {"type": "json_object"}
    assert rendered[0][1] == clip
    assert rendered[0][5] == {"cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20}
    assert json.loads((tmp_path / "clip_01_plan.json").read_text(encoding="utf-8"))["cuts_to_keep"]


@pytest.mark.parametrize(
    "agent_clips",
    [
        [],
        [{"clip_id": "clip_01", "start_time": 5, "end_time": 20,
          "hook_title": "Moment discret", "viral_score": 4.0}],
    ],
)
def test_worker_continues_montage_and_warns_for_low_potential(agent_clips, tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 1, "end": 2},
        {"word": "fin", "start": 30, "end": 31},
    ])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 42.0)
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: agent_clips)
    events = []

    def create_plan(clip, *args, **kwargs):
        events.append("montage")
        return {"cuts_to_keep": [{"start": 0, "end": clip["end_time"] - clip["start_time"]}]}

    rendered = []
    monkeypatch.setattr(pipeline, "run_agent_2", create_plan)
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {
        "available_memes": [], "available_sfx": [],
    })
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "model": "test-model",
        "cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    warnings = []
    worker.low_potential.connect(lambda message: (warnings.append(message), events.append("warning")))
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()

    assert finished == [(True, "Terminé !")]
    assert len(rendered) == 1
    assert warnings and events.index("warning") < events.index("montage")
    clip = rendered[0][1]
    assert clip["start_time"] >= 0 and clip["end_time"] <= 42
    if not agent_clips:
        assert clip["hook_title"] == "Extrait de secours"
        assert clip["end_time"] - clip["start_time"] == 35


def test_provider_keys_and_models_do_not_cross(window):
    window.llm_key.setText("openai-key")
    window.model.setCurrentText("custom-openai")
    window.provider.setCurrentText("Groq")
    assert window.llm_key.text() == ""
    assert window.model.currentText() == llm_providers.PROVIDERS["Groq"]["models"][0]
    window.llm_key.setText("groq-key")
    window.model.setCurrentText("custom-groq")
    window.provider.setCurrentText("OpenAI")
    assert window.llm_key.text() == "openai-key"
    assert window.model.currentText() == "custom-openai"
    window.provider.setCurrentText("Groq")
    assert window.llm_key.text() == "groq-key"
    assert window.model.currentText() == "custom-groq"


def test_mistral_selection_loads_environment_key_and_preserves_provider_keys(window, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "mistral-key")
    window.llm_key.setText("openai-key")
    window.provider.setCurrentText("Mistral AI")
    assert window.provider.currentText() == "Mistral AI"
    assert window.llm_key.text() == "mistral-key"
    assert window.model.currentText() == "mistral-small-latest"
    window.llm_key.setText("updated-mistral-key")
    window.provider.setCurrentText("OpenAI")
    assert window.llm_key.text() == "openai-key"
    window.provider.setCurrentText("Mistral AI")
    assert window.llm_key.text() == "updated-mistral-key"


def test_chat_completion_adapts_to_models_with_restricted_parameters():
    seen = []

    def handle(request):
        body = json.loads(request.content)
        seen.append(body)
        for param, code in (("max_tokens", "unsupported_parameter"), ("temperature", "unsupported_value")):
            if param in body:
                return httpx.Response(400, json={"error": {
                    "message": f"{param} not supported", "type": "invalid_request_error",
                    "param": param, "code": code}})
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 0, "model": "test",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]})

    client = OpenAI(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    reply = llm_providers.chat_completion(
        client, model="m", messages=[{"role": "user", "content": "x"}], max_tokens=1, temperature=0.5)
    assert reply.choices[0].message.content == "ok"
    assert "max_completion_tokens" in seen[-1] and "max_tokens" not in seen[-1] and "temperature" not in seen[-1]


def test_chat_completion_does_not_hide_other_errors():
    def handle(request):
        return httpx.Response(400, json={"error": {"message": "bad", "type": "invalid_request_error",
                                                   "param": "model", "code": "model_not_found"}})

    client = OpenAI(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    with pytest.raises(Exception, match="bad"):
        llm_providers.chat_completion(client, model="m", messages=[], max_tokens=1)


def test_start_accepts_reasoning_model_that_exhausts_the_probe_budget(window, tmp_path, monkeypatch):
    client = MagicMock()
    client.chat.completions.create.side_effect = Exception(
        "Could not finish the message because max_tokens or model output limit was reached.")
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: client)
    monkeypatch.setattr(desktop_app, "save_settings", lambda data: None)
    monkeypatch.setattr(desktop_app, "QThread", MagicMock())
    worker_class = MagicMock()
    monkeypatch.setattr(desktop_app, "Worker", worker_class)
    critical = MagicMock()
    monkeypatch.setattr(desktop_app.QMessageBox, "critical", critical)
    video = tmp_path / "video.mp4"
    video.touch()
    window.video_edit.setText(str(video))
    window.llm_key.setText("key")
    window._start()
    critical.assert_not_called()
    worker_class.assert_called_once()
    window.thread = None
    window.worker = None


def _fake_llm(plan):
    client = MagicMock()
    client.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content=json.dumps(plan)))]
    return client


def test_used_memes_and_sounds_rotate_until_the_library_is_exhausted():
    memes, sounds = ["a.mp4", "b.mp4", "c.mp4"], ["laugh.mp3", "gasp.mp3"]
    used = {"memes": set(), "sfx": set(), "history": {"memes": {"a.mp4": 5, "b.mp4": 1}, "sfx": {}}}
    offered, picks = [], ["b.mp4", "a.mp4", "c.mp4", "a.mp4"]
    for meme in picks:
        client = _fake_llm({"overlays": [{"time": 1, "duration": 2, "meme_file": meme,
                                          "sfx_file": "laugh.mp3", "position": "bottom_right"}]})
        plan = pipeline.run_agent_2({"start_time": 0, "end_time": 10}, [],
                                    {"available_memes": memes, "available_sfx": sounds},
                                    used_assets=used, llm_client=client)
        payload = json.loads(client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
        offered.append((payload["assets"]["available_memes"], plan["overlays"][0]["meme_file"],
                        payload["assets"]["available_sfx"], plan["overlays"][0]["sfx_file"]))

    # Clip 1 : bibliothèque complète, du moins au plus utilisé sur les vidéos précédentes
    assert offered[0] == (["c.mp4", "b.mp4", "a.mp4"], "b.mp4", ["gasp.mp3", "laugh.mp3"], "laugh.mp3")
    # Clip 2 : b et le rire ne sont plus proposés ; le rire redemandé est retiré
    assert offered[1] == (["c.mp4", "a.mp4"], "a.mp4", ["gasp.mp3"], "")
    assert offered[2] == (["c.mp4"], "c.mp4", ["gasp.mp3"], "")
    # Bibliothèque épuisée : nouveau cycle, sans reprendre le mème du clip précédent
    assert offered[3] == (["b.mp4", "a.mp4"], "a.mp4", ["gasp.mp3"], "")


def test_same_meme_or_sound_is_not_used_twice_in_one_clip():
    plan = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10}, [],
        {"available_memes": ["a.mp4", "b.mp4"], "available_sfx": ["laugh.mp3"]},
        llm_client=_fake_llm({"overlays": [
            {"time": 1, "duration": 2, "meme_file": "a.mp4", "sfx_file": "laugh.mp3"},
            {"time": 5, "duration": 2, "meme_file": "a.mp4", "sfx_file": "laugh.mp3"}]}),
    )
    assert [(o["meme_file"], o["sfx_file"]) for o in plan["overlays"]] == [("a.mp4", "laugh.mp3"), ("", "")]


def test_asset_usage_history_is_saved_across_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    assert pipeline.load_asset_usage() == {"memes": {}, "sfx": {}}
    pipeline.record_asset_usage({"overlays": [{"meme_file": "a.mp4", "sfx_file": "laugh.mp3"}, {"meme_file": "b.mp4"}]})
    pipeline.record_asset_usage({"overlays": [{"meme_file": "a.mp4", "sfx_file": ""}]})
    assert pipeline.load_asset_usage() == {"memes": {"a.mp4": 2, "b.mp4": 1}, "sfx": {"laugh.mp3": 1}}
    (tmp_path / pipeline.ASSET_USAGE_FILE).write_text("{corrompu", encoding="utf-8")
    assert pipeline.load_asset_usage() == {"memes": {}, "sfx": {}}


def test_cut_ending_on_clip_end_survives_float_rounding():
    clip_duration = 71.58 - 33.68
    assert pipeline.validate_cut_times([{"start": 30.68, "end": 37.9}], clip_duration) > 0
    with pytest.raises(ValueError):
        pipeline.validate_cut_times([{"start": 30.68, "end": 38.5}], clip_duration)


def test_small_ai_overshoot_of_a_cut_is_clamped_but_large_one_is_rejected():
    assert pipeline._clamp_cut_overshoot([{"start": 10, "end": 30.23}], 30.2) == [{"start": 10, "end": 30.2}]
    far = [{"start": 10, "end": 31.0}]
    assert pipeline._clamp_cut_overshoot(far, 30.2) == far
    with pytest.raises(ValueError):
        pipeline.validate_cut_times(far, 30.2)


def test_disable_sfx_removes_meme_sounds_from_the_ai_plan():
    plan = {"overlays": [{"time": 1, "duration": 2, "meme_file": "",
                          "sfx_file": "boom.mp3", "position": "bottom_right"}]}
    result = pipeline.run_agent_2({"start_time": 0, "end_time": 10}, [], {"available_memes": [], "available_sfx": ["boom.mp3"]},
                                  llm_client=_fake_llm(plan), disable_sfx=True)
    assert result["overlays"][0]["sfx_file"] == ""


def test_invisible_memes_are_pruned_but_visible_ones_and_sounds_stay(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    (tmp_path / "ok.png").touch()
    plan = {"cuts_to_keep": [{"start": 0, "end": 5}], "overlays": [
        {"time": 1, "duration": 1, "meme_file": "ok.png", "sfx_file": "a.mp3"},
        {"time": 1, "duration": 1, "meme_file": "missing.png", "sfx_file": "b.mp3"},
        {"time": 8, "duration": 1, "meme_file": "ok.png"},
        {"time": 4.9, "duration": 2, "meme_file": "ok.png"},
        {"time": 2, "duration": 1, "meme_file": "", "sfx_file": "solo.mp3"},
    ]}
    assert pipeline.prune_invisible_overlays(plan, 5) == 3
    assert [(o["meme_file"], o["sfx_file"]) for o in plan["overlays"]] == [
        ("ok.png", "a.mp3"), ("", "solo.mp3")]


def test_dialog_adds_chosen_meme_sound_at_playhead(qt_app, tmp_path, monkeypatch):
    sfx = tmp_path / "sfx"
    sfx.mkdir()
    (sfx / "boom.wav").touch()
    monkeypatch.setattr(pipeline, "SFX_DIR", sfx)
    dialog = desktop_app.PlanPreviewDialog(
        "Clip", {"cuts_to_keep": [{"start": 2, "end": 6}], "overlays": []}, "")
    dialog._add_sound()
    sound = dialog.sound_placements[0]
    sound.sound.setCurrentIndex(sound.sound.findData("boom.wav"))
    sound.time.setValue(1.0)
    added = dialog.selected_plan()["overlays"]
    assert added == [{"time": 3.0, "timeline_time": 1.0, "duration": 0.5, "position": "bottom_right",
                      "meme_file": "", "sfx_file": "boom.wav"}]
    muted = desktop_app.PlanPreviewDialog(
        "Clip", {"cuts_to_keep": [{"start": 0, "end": 4}], "overlays": []}, "", sfx_enabled=False)
    assert not hasattr(muted, "sounds_layout")


def test_serious_clip_drops_humorous_sfx_and_provides_context_to_llm():
    client = _fake_llm({
        "clip_tone": "serious",
        "overlays": [
            {"time": 1, "duration": 2, "meme_file": "funny_reaction.mp4",
             "sfx_file": "A_raucous_crowd_laughing.mp3", "position": "bottom_right"},
            {"time": 4, "duration": 2, "meme_file": "",
             "sfx_file": "cinematic_drone.wav", "position": "top_right"},
        ],
    })
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10, "hook_title": "Un moment tendu",
         "reason": "Le joueur perd une partie importante."},
        [{"word": "incroyable", "start": 1, "end": 2}],
        {"available_memes": ["123456.mp4"],
         "available_sfx": ["A_raucous_crowd_laughing.mp3", "cinematic_drone.wav"]},
        llm_client=client,
    )

    assert result["overlays"][0]["sfx_file"] == ""
    assert result["overlays"][0]["meme_file"] == ""
    assert result["overlays"][1]["sfx_file"] == "cinematic_drone.wav"
    messages = client.chat.completions.create.call_args.kwargs["messages"]
    user_payload = json.loads(messages[1]["content"])
    assert user_payload["clip_reason"] == "Le joueur perd une partie importante."
    assert "serious" in messages[0]["content"]
    assert "zéro overlay" in messages[0]["content"]


def test_gameplay_plan_keeps_a_continuous_passage_and_finishes_the_reaction():
    client = _fake_llm({
        "cuts_to_keep": [{"start": 2, "end": 4}, {"start": 9, "end": 11}],
        "crossfades": [{"at_cut": 0, "duration": 0.3}],
        "zoom_events": [{"start": 3, "end": 4, "target": "facecam"}],
    })
    plan = pipeline.run_agent_2(
        {"start_time": 100, "end_time": 116},
        [{"word": "Look", "start": 101.5, "end": 102.2},
         {"word": "Wow!", "start": 110.8, "end": 111.4}],
        {}, llm_client=client, continuous_gameplay=True,
    )
    (cut,) = plan["cuts_to_keep"]
    assert (cut["start"], cut["end"]) == pytest.approx((1.4, 11.7))
    assert not plan["crossfades"] and not plan["zoom_events"]
    messages = client.chat.completions.create.call_args.kwargs["messages"]
    assert json.loads(messages[1]["content"])["continuous_gameplay"] is True


def test_funny_clip_keeps_matching_laughter_sfx():
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10, "hook_title": "La blague du clip"},
        [],
        {"available_memes": [], "available_sfx": ["crowd_laughing.mp3"]},
        llm_client=_fake_llm({
            "clip_tone": "funny",
            "overlays": [{"time": 1, "duration": 2, "meme_file": "",
                          "sfx_file": "crowd_laughing.mp3", "position": "bottom_right"}],
        }),
    )

    assert result["overlays"][0]["sfx_file"] == "crowd_laughing.mp3"


def test_asset_descriptions_are_sent_to_llm_and_override_opaque_filenames(tmp_path, monkeypatch):
    descriptions = tmp_path / "descriptions.json"
    descriptions.write_text(json.dumps({
        "memes": {"123.mp4": {"description": "Un joueur triste", "tone": "serious"}},
        "sfx": {"track.mp3": {"description": "Musique tendue", "tone": "serious"}},
    }), encoding="utf-8")
    monkeypatch.setattr(pipeline, "ASSET_DESCRIPTIONS_PATH", descriptions)
    client = _fake_llm({"clip_tone": "serious", "overlays": [
        {"meme_file": "123.mp4", "sfx_file": "track.mp3"}]})
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10}, [],
        {"available_memes": ["123.mp4"], "available_sfx": ["track.mp3"]},
        llm_client=client,
    )
    assert result["overlays"][0]["sfx_file"] == "track.mp3"
    payload = json.loads(client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
    assert payload["asset_descriptions"]["memes"]["123.mp4"]["description"] == "Un joueur triste"


def test_invalid_asset_descriptions_are_reported(tmp_path, monkeypatch):
    descriptions = tmp_path / "descriptions.json"
    descriptions.write_text('{"sfx": {"track.mp3": {"tone": "unknown"}}}', encoding="utf-8")
    monkeypatch.setattr(pipeline, "ASSET_DESCRIPTIONS_PATH", descriptions)
    with pytest.raises(ValueError, match="Description de média invalide"):
        pipeline.run_agent_2(
            {"start_time": 0, "end_time": 10}, [],
            {"available_memes": [], "available_sfx": []}, llm_client=_fake_llm({}),
        )


def test_plan_preview_disables_selected_effects_without_mutating_original(qt_app):
    plan = {"music_file": "music.mp3", "cuts_to_keep": [{"start": 0.0, "end": 10.0}], "overlays": [
        {"time": 1, "meme_file": "meme.mp4", "sfx_file": "laugh.mp3"},
        {"time": 4, "meme_file": "", "sfx_file": "boom.mp3"},
    ]}
    dialog = desktop_app.PlanPreviewDialog("Clip", plan, "Bonjour")
    dialog.choices[0][0].setChecked(False)
    dialog.choices[1][1].setChecked(False)
    dialog.music_check.setChecked(False)
    selected = dialog.selected_plan()
    assert selected["overlays"][0]["meme_file"] == ""
    assert selected["overlays"][0]["sfx_file"] == "laugh.mp3"
    assert selected["overlays"][1]["sfx_file"] == ""
    assert selected["music_file"] == ""
    assert plan["overlays"][0]["meme_file"] == "meme.mp4"
    assert plan["music_file"] == "music.mp3"
    dialog.close()


def test_manual_meme_placement_maps_clip_time_and_checks_cuts(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    (tmp_path / "reaction.gif").touch()
    plan = {"cuts_to_keep": [{"start": 1, "end": 3}, {"start": 5, "end": 8}],
            "overlays": [{"time": 1, "sfx_file": "sound.mp3"}]}
    dialog = desktop_app.PlanPreviewDialog("Clip", plan, "Bonjour", manual_memes=True)
    dialog._add_placement()
    placement = dialog.placements[0]
    with pytest.raises(ValueError, match="Choisis un mème"):
        placement.overlay()
    placement.meme.setCurrentIndex(placement.meme.findData("reaction.gif"))
    placement.time.setValue(2.5)
    placement.duration.setValue(1)
    placement.position.setCurrentIndex(placement.position.findData("top_left"))
    selected = dialog.selected_plan()
    assert selected["overlays"][1] == {
        "time": 5.5, "timeline_time": 2.5, "duration": 1.0, "position": "top_left",
        "meme_file": "reaction.gif", "sfx_file": "",
    }
    assert len(plan["overlays"]) == 1
    placement.time.setValue(1.5)
    assert placement.overlay()["timeline_time"] == 1.5
    placement.time.setValue(4.5)
    with pytest.raises(ValueError, match="dépasse"):
        placement.overlay()
    placement.time.setValue(5)
    with pytest.raises(ValueError, match="avant la fin"):
        placement.overlay()
    dialog._remove_placement(placement)
    assert dialog.selected_plan()["overlays"] == plan["overlays"]
    dialog.close()


def test_manual_meme_can_be_imported_from_preview(qt_app, tmp_path, monkeypatch):
    library = tmp_path / "library"
    library.mkdir()
    source = tmp_path / "reaction.png"
    source.write_bytes(b"image")
    monkeypatch.setattr(pipeline, "MEMES_DIR", library)
    monkeypatch.setattr(desktop_app.QFileDialog, "getOpenFileNames",
                        lambda *args: ([str(source)], ""))
    placement = desktop_app.MemePlacement([{"start": 0, "end": 3}])
    placement._import()
    assert placement.meme.currentData() == "reaction.png"
    assert placement.overlay()["meme_file"] == "reaction.png"
    assert (library / "reaction.png").read_bytes() == b"image"
    placement.close()


def test_visual_editor_dragging_updates_placement_and_timeline(qt_app, tmp_path, monkeypatch):
    from PySide6.QtGui import QImage, QColor

    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    image = QImage(160, 120, QImage.Format_RGB32)
    image.fill(QColor("red"))
    assert image.save(str(tmp_path / "reaction.png"))
    dialog = desktop_app.PlanPreviewDialog(
        "Clip", {"cuts_to_keep": [{"start": 0, "end": 8}], "overlays": []},
        "Une transcription qui ne doit pas être affichée", manual_memes=True)
    dialog.show()
    dialog._add_placement()
    placement = dialog.placements[0]
    placement.meme.setCurrentIndex(placement.meme.findData("reaction.png"))
    placement.duration.setValue(1)
    QTest.qWait(30)
    assert not dialog.findChildren(desktop_app.QPlainTextEdit)
    canvas = dialog.canvas
    layer = canvas.layers[0]
    start = canvas._meme_rect(canvas._canvas_rect(), layer).center().toPoint()
    target = start + QPoint(-30, -60)
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(canvas, target, 10)
    QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, target)
    assert placement.position_xy is not None
    assert dialog.selected_plan()["overlays"][0]["position_xy"] == placement.position_xy
    timeline = dialog.timeline
    start = QPoint(int(timeline._x(0.5)), 60)
    target = QPoint(int(timeline._x(3.5)), 60)
    QTest.mousePress(timeline, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(timeline, target, 10)
    QTest.mouseRelease(timeline, Qt.LeftButton, Qt.NoModifier, target)
    assert placement.time.value() == pytest.approx(3, abs=0.1)
    dialog.close()


def test_moving_auto_meme_preserves_original_sound(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    (tmp_path / "meme.png").touch()
    plan = {"cuts_to_keep": [{"start": 0, "end": 5}],
            "overlays": [{"time": 1, "duration": 1, "meme_file": "meme.png", "sfx_file": "sound.mp3"}]}
    dialog = desktop_app.PlanPreviewDialog("Clip", plan, "")
    dialog._move_auto_time(0, 3)
    dialog._move_meme(0, 0.2, 0.3)
    selected = dialog.selected_plan()
    assert selected["overlays"][0]["sfx_file"] == "sound.mp3"
    assert selected["overlays"][0]["time"] == 1
    assert selected["overlays"][0]["meme_file"] == ""
    moved = selected["overlays"][1]
    assert moved["meme_file"] == "meme.png"
    assert moved["sfx_file"] == ""
    assert moved["timeline_time"] == 3
    assert moved["position_xy"] == {"x": 0.2, "y": 0.3}
    assert plan["overlays"][0]["meme_file"] == "meme.png"
    dialog.close()


def test_preview_shows_all_active_memes_and_respects_disabled_effects(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    for name in ("first.png", "second.png", "manual.png"):
        (tmp_path / name).touch()
    plan = {"cuts_to_keep": [{"start": 0, "end": 5}], "overlays": [
        {"time": 0, "duration": 2, "meme_file": "first.png"},
        {"time": 0, "duration": 2, "meme_file": "second.png"},
    ]}
    dialog = desktop_app.PlanPreviewDialog("Clip", plan, "", manual_memes=True)
    dialog._add_placement()
    placement = dialog.placements[0]
    placement.meme.setCurrentIndex(placement.meme.findData("manual.png"))
    assert {layer["name"] for layer in dialog.canvas.layers} == {"first.png", "second.png", "manual.png"}
    dialog.choices[0][0].setChecked(False)
    assert {layer["name"] for layer in dialog.canvas.layers} == {"second.png", "manual.png"}
    dialog._seek(3)
    assert dialog.canvas.layers == []
    dialog.close()


def test_manual_meme_option_is_optional_and_respects_disable(window):
    assert not window.manual_memes.isChecked()
    window.manual_memes.setChecked(True)
    window.disable_memes.setChecked(True)
    assert not window.manual_memes.isEnabled()
    window.disable_memes.setChecked(False)
    assert window.manual_memes.isEnabled()
    assert window.manual_memes.isChecked()


def test_manual_meme_mode_requests_review_and_renders_user_choice(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 5.2, "end": 5.5}])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 8.0)
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: [
        {"clip_id": "clip_01", "start_time": 0, "end_time": 8, "hook_title": "Test", "viral_score": 8}])
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {
        "available_memes": ["reaction.gif"], "available_sfx": []})
    def create_plan(clip, words, assets, **kwargs):
        assert kwargs["disable_memes"] is True
        return {"cuts_to_keep": [{"start": 1, "end": 3}, {"start": 5, "end": 8}], "overlays": []}
    monkeypatch.setattr(pipeline, "run_agent_2", create_plan)
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args, **kwargs: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "model": "test-model",
        "mode": "normal", "preview_plan": False, "manual_memes": True,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    def review(title, plan, transcript):
        assert transcript == "2.20 s — bonjour"
        plan["overlays"].append({"time": 5.5, "duration": 1, "position": "top_left",
                                 "meme_file": "reaction.gif", "sfx_file": ""})
        worker.submit_preview(plan)
    worker.plan_preview.connect(review)
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert rendered[0][2]["overlays"][0]["time"] == 5.5
    saved = json.loads((tmp_path / "clip_01_plan.json").read_text(encoding="utf-8"))
    assert saved["overlays"][0]["meme_file"] == "reaction.gif"


def test_manual_meme_renders_at_selected_final_clip_time(qt_app, tmp_path, monkeypatch):
    from PySide6.QtGui import QImage, QColor

    ffmpeg = Path(__file__).parent.parent / "bin" / "ffmpeg.exe"
    if not ffmpeg.is_file():
        pytest.skip("FFmpeg absent")
    video = tmp_path / "source.mp4"
    subprocess.run([str(ffmpeg), "-y", "-f", "lavfi", "-i", "color=blue:s=320x240:r=10",
                    "-t", "2.4", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    image = QImage(160, 120, QImage.Format_RGB32)
    image.fill(QColor("red"))
    assert image.save(str(tmp_path / "reaction.png"))
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "FFMPEG", str(ffmpeg))
    monkeypatch.setattr(pipeline, "export_profile", "fast")
    plan = {"cuts_to_keep": [{"start": 0, "end": 0.8}, {"start": 1.4, "end": 2.2}], "overlays": []}
    dialog = desktop_app.PlanPreviewDialog("Clip", plan, "", manual_memes=True)
    dialog._add_placement()
    placement = dialog.placements[0]
    placement.meme.setCurrentIndex(placement.meme.findData("reaction.png"))
    placement.time.setValue(0.6)
    placement.duration.setValue(0.8)
    placement.position.setCurrentIndex(placement.position.findData("center"))
    placement.position_xy = {"x": 0.0, "y": 0.0}
    output = tmp_path / "result.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": "clip", "start_time": 0, "end_time": 2.4},
        dialog.selected_plan(), [], output, mode="normal")
    with pipeline.av.open(str(output)) as container:
        frames = {round(frame.time, 1): frame.to_ndarray(format="rgb24")
                  for frame in container.decode(video=0)
                  if frame.time is not None and round(frame.time, 1) in (0.4, 0.7, 1.2)}
    before, during, later = (frames[t][100, 100] for t in (0.4, 0.7, 1.2))
    assert before[2] > before[0] + 80
    assert during[0] > 70 and during[2] < before[2] - 50
    assert later[0] > later[2] + 80
    assert frames[1.2][1500, 900, 2] > frames[1.2][1500, 900, 0] + 80
    dialog.close()


def test_visual_editor_loads_source_and_seeks_across_cuts(qt_app, tmp_path):
    if desktop_app.QMediaPlayer is None:
        pytest.skip("Qt Multimedia absent")
    ffmpeg = Path(__file__).parent.parent / "bin" / "ffmpeg.exe"
    if not ffmpeg.is_file():
        pytest.skip("FFmpeg absent")
    video = tmp_path / "source.mp4"
    subprocess.run([str(ffmpeg), "-y", "-f", "lavfi", "-i", "color=blue:s=160x120:r=10",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2.4", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    dialog = desktop_app.PlanPreviewDialog(
        "Clip", {"cuts_to_keep": [{"start": 0.2, "end": 0.6}, {"start": 1.0, "end": 1.4}],
                 "overlays": []}, "", source_video=video,
        clip={"start_time": 0.4, "end_time": 2.4}, cfg={"mode": "normal"})
    dialog.show()
    deadline = time.monotonic() + 8
    while (not dialog.play_button.isEnabled() or dialog.canvas.frame.isNull()) and time.monotonic() < deadline:
        QTest.qWait(50)
    assert dialog.play_button.isEnabled(), dialog.preview_status.text()
    assert not dialog.canvas.frame.isNull()
    dialog._seek(0.6)
    deadline = time.monotonic() + 4
    while abs(dialog.player.position() - 1600) > 200 and time.monotonic() < deadline:
        QTest.qWait(50)
    assert dialog.cut_index == 1
    assert dialog.player.position() == pytest.approx(1600, abs=200)
    dialog._seek(0.3)
    dialog._toggle_playback()
    deadline = time.monotonic() + 4
    while dialog.cut_index == 0 and time.monotonic() < deadline:
        QTest.qWait(50)
    assert dialog.cut_index == 1, (dialog.player.position(), dialog.player.playbackState(),
                                   dialog.playhead, dialog.preview_status.text())
    deadline = time.monotonic() + 4
    while dialog.playhead < dialog.duration and time.monotonic() < deadline:
        QTest.qWait(50)
    assert dialog.playhead == pytest.approx(dialog.duration)
    dialog.close()


@pytest.mark.parametrize(("frozen", "help_text"), [
    (False, "pip install"),
    (True, "programme d'installation officiel"),
])
def test_missing_qt_multimedia_is_explained_without_breaking_editor(
        qt_app, tmp_path, monkeypatch, frozen, help_text):
    monkeypatch.setattr(desktop_app, "QMediaPlayer", None)
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    video = tmp_path / "source.mp4"
    video.touch()
    dialog = desktop_app.PlanPreviewDialog(
        "Clip", {"cuts_to_keep": [{"start": 0, "end": 1}], "overlays": []}, "", source_video=video)
    assert not dialog.play_button.isEnabled()
    assert "Qt Multimedia est absent" in dialog.preview_status.text()
    assert help_text in dialog.preview_status.text()
    assert dialog.selected_plan()["cuts_to_keep"] == [{"start": 0, "end": 1}]
    dialog.close()


def test_worker_uses_the_reviewed_plan_before_rendering(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 0, "end": 0.5}])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: [
        {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test", "viral_score": 8}])
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {"available_memes": [], "available_sfx": []})
    monkeypatch.setattr(pipeline, "MUSIC_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    (tmp_path / "meme.mp4").touch()
    (tmp_path / "serious.mp3").touch()
    def create_plan(clip, words, assets, **kwargs):
        assert assets["available_music"] == ["serious.mp3"]
        return {
            "cuts_to_keep": [{"start": 0, "end": 1}], "music_file": "serious.mp3",
            "overlays": [{"time": 0, "meme_file": "meme.mp4", "sfx_file": "sound.mp3"}],
        }
    monkeypatch.setattr(pipeline, "run_agent_2", create_plan)
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args, **kwargs: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "model": "test-model",
        "mode": "normal", "manual_memes": True, "background_music": True,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    def review(title, plan, transcript):
        assert transcript == "0.00 s — bonjour"
        dialog = desktop_app.PlanPreviewDialog(title, plan, transcript, manual_memes=True)
        dialog.choices[0][1].setChecked(False)
        worker.submit_preview(dialog.selected_plan())
        dialog.close()
    worker.plan_preview.connect(review)
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert rendered[0][2]["overlays"][0]["sfx_file"] == ""
    assert rendered[0][2]["music_file"] == "serious.mp3"
    saved = json.loads((tmp_path / "clip_01_plan.json").read_text(encoding="utf-8"))
    assert saved["overlays"][0]["sfx_file"] == ""


@pytest.mark.parametrize("disable_memes", [False, True])
def test_worker_meme_option_applies_to_preview_and_render(tmp_path, monkeypatch, disable_memes):
    client = _fake_llm({"clip_tone": "neutral", "overlays": [
        {"time": 0, "meme_file": "local.mp4", "sfx_file": "sound.mp3"},
        {"time": 0.5, "meme_file": "local.mp4", "sfx_file": ""},
    ]})
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: client)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    (tmp_path / "local.mp4").touch()
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: [
        {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test", "viral_score": 8}])
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {
        "available_memes": ["local.mp4"], "available_sfx": ["sound.mp3"]})
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args, **kwargs: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "model": "test-model",
        "mode": "normal", "disable_memes": disable_memes,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    previews = []
    worker.plan_preview.connect(lambda *args: previews.append(args))
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()

    assert finished == [(True, "Terminé !")]
    assert previews == []
    saved = json.loads((tmp_path / "clip_01_plan.json").read_text(encoding="utf-8"))
    for plan in (saved, rendered[0][2]):
        assert plan["overlays"][0]["meme_file"] == ("" if disable_memes else "local.mp4")
        assert len(plan["overlays"]) == 1
        assert plan["overlays"][0]["sfx_file"] == "sound.mp3"
    messages = client.chat.completions.create.call_args.kwargs["messages"]
    payload = json.loads(messages[1]["content"])
    assert payload["assets"]["available_memes"] == ([] if disable_memes else ["local.mp4"])
    assert ("Les mèmes sont désactivés" in messages[0]["content"]) == disable_memes


def test_cancelling_plan_preview_stops_the_worker(tmp_path):
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {})
    worker.plan_preview.connect(lambda title, plan, transcript: worker.submit_preview(None))
    with pytest.raises(desktop_app.Cancelled):
        worker._review_plan("Clip", {}, "")


def test_preview_coordinates_worker_thread_and_dialog(window, tmp_path, monkeypatch):
    class PreviewWorker(desktop_app.Worker):
        def run(self):
            try:
                self.result = self._review_plan("Clip", {
                    "cuts_to_keep": [{"start": 0, "end": 1}],
                    "overlays": [{"time": 0, "meme_file": "meme.mp4"}],
                }, "bonjour")
            finally:
                self.finished.emit(True, "Terminé")

    def accept_without_meme(dialog):
        dialog.choices[0][0].setChecked(False)
        return desktop_app.QDialog.Accepted

    monkeypatch.setattr(desktop_app.PlanPreviewDialog, "exec", accept_without_meme)
    thread = QThread()
    worker = PreviewWorker(tmp_path / "video.mp4", None, {})
    worker.moveToThread(thread)
    window.worker = worker
    thread.started.connect(worker.run)
    worker.plan_preview.connect(window._show_plan_preview)
    worker.finished.connect(thread.quit)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while thread.isRunning() and time.monotonic() < deadline:
            QTest.qWait(20)
        assert not thread.isRunning()
        assert worker.result["overlays"][0]["meme_file"] == ""
    finally:
        worker.cancel()
        thread.quit()
        thread.wait(5000)
        window.worker = None


def test_new_options_are_disabled_by_default(window):
    assert not hasattr(window, "preview_plan")
    assert not window.disable_memes.isChecked()
    assert not window.background_music.isChecked()


def test_meme_library_imports_without_overwriting_and_keeps_selection(qt_app, tmp_path, monkeypatch):
    library = tmp_path / "memes"
    library.mkdir()
    (library / "reaction.gif").write_bytes(b"existing")
    source = tmp_path / "reaction.gif"
    source.write_bytes(b"new")
    monkeypatch.setattr(pipeline, "MEMES_DIR", library)
    monkeypatch.setattr(desktop_app.QFileDialog, "getOpenFileNames",
                        lambda *args: ([str(source)], ""))
    dialog = desktop_app.MemeLibraryDialog([], None)
    assert dialog.selected_names() == []
    dialog._add()
    assert dialog.selected_names() == ["reaction (2).gif"]
    assert (library / "reaction.gif").read_bytes() == b"existing"
    assert (library / "reaction (2).gif").read_bytes() == b"new"
    dialog.close()


def test_tutorial_shows_on_startup_until_user_opts_out(qt_app, tmp_path, monkeypatch):
    settings = tmp_path / "settings.json"
    monkeypatch.setattr(desktop_app, "SETTINGS_FILE", settings)
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    shown = []

    def fake_exec(dialog):
        shown.append((dialog.video, dialog.startup.isChecked()))
        dialog.startup.setChecked(False)
        dialog.done(0)
        return 0

    monkeypatch.setattr(desktop_app.TutorialDialog, "exec", fake_exec)
    window = desktop_app.MainWindow()
    window.show_tutorial_on_startup()
    window.show_tutorial_on_startup()
    assert shown == [(desktop_app.TUTORIAL_VIDEO, True)]
    assert desktop_app.load_settings()["hide_tutorial"] is True
    window.close()


def test_tutorial_video_is_shipped_and_plays_in_dialog(qt_app):
    assert desktop_app.TUTORIAL_VIDEO.is_file()
    if desktop_app.QMediaPlayer is None:
        pytest.skip("Qt Multimedia unavailable")
    dialog = desktop_app.TutorialDialog(desktop_app.TUTORIAL_VIDEO, True)
    deadline = time.monotonic() + 10
    while dialog.canvas.frame.isNull() and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.02)
    assert not dialog.canvas.frame.isNull()
    dialog.done(0)


def test_music_import_selection_and_missing_saved_track(qt_app, tmp_path, monkeypatch):
    library = tmp_path / "music"
    library.mkdir()
    source = tmp_path / "track.mp3"
    source.write_bytes(b"music")
    settings = tmp_path / "settings.json"
    monkeypatch.setattr(pipeline, "MUSIC_DIR", library)
    monkeypatch.setattr(desktop_app, "SETTINGS_FILE", settings)
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    monkeypatch.setattr(desktop_app.QFileDialog, "getOpenFileNames",
                        lambda *args: ([str(source)], ""))
    window = desktop_app.MainWindow()
    window.background_music.setChecked(True)
    window._add_music()
    assert window.music_choice.currentData() == "track.mp3"
    assert (library / "track.mp3").read_bytes() == b"music"
    assert desktop_app.load_settings()["selected_music"] == "track.mp3"
    window.music_choice.setCurrentIndex(0)
    assert desktop_app.load_settings()["selected_music"] == ""
    window._refresh_music_choices("missing.mp3")
    assert window.music_choice.currentData() == "missing.mp3"
    assert "Introuvable" in window.music_choice.currentText()
    window.close()


def test_worker_applies_chosen_media_before_review_and_render(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MUSIC_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    (tmp_path / "allowed.gif").touch()
    (tmp_path / "track.mp3").touch()
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: [
        {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test", "viral_score": 8}])
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {
        "available_memes": ["allowed.gif", "excluded.gif"], "available_sfx": []})
    def create_plan(clip, words, assets, **kwargs):
        assert assets["available_memes"] == ["allowed.gif"]
        return {"music_file": "", "cuts_to_keep": [{"start": 0, "end": 1}], "overlays": [
            {"meme_file": "excluded.gif"}, {"meme_file": "allowed.gif"}]}
    monkeypatch.setattr(pipeline, "run_agent_2", create_plan)
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args, **kwargs: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "model": "test-model",
        "mode": "normal", "background_music": True,
        "selected_memes": ["allowed.gif"], "selected_music": "track.mp3",
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    previews = []
    worker.plan_preview.connect(lambda *args: previews.append(args))
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert previews == []
    for plan in (rendered[0][2],
                 json.loads((tmp_path / "clip_01_plan.json").read_text(encoding="utf-8"))):
        assert plan["music_file"] == "track.mp3"
        assert [overlay["meme_file"] for overlay in plan["overlays"]] == ["allowed.gif"]


def test_llm_background_music_is_optional_and_must_match_tone(tmp_path, monkeypatch):
    descriptions = tmp_path / "descriptions.json"
    descriptions.write_text(json.dumps({
        "music": {"track.mp3": {"description": "Suspense discret", "tone": "serious"}}
    }), encoding="utf-8")
    monkeypatch.setattr(pipeline, "ASSET_DESCRIPTIONS_PATH", descriptions)
    clip = {"start_time": 0, "end_time": 10}
    assets = {"available_memes": [], "available_sfx": [], "available_music": ["track.mp3"]}
    plan = {"clip_tone": "serious", "music_file": "track.mp3"}
    result = pipeline.run_agent_2(clip, [], assets, llm_client=_fake_llm(plan))
    assert result["music_file"] == "track.mp3"
    result = pipeline.run_agent_2(clip, [], assets, llm_client=_fake_llm({**plan, "clip_tone": "funny"}))
    assert result["music_file"] == ""
    result = pipeline.run_agent_2(clip, [], assets, llm_client=_fake_llm({**plan, "music_file": "../track.mp3"}))
    assert result["music_file"] == ""
    result = pipeline.run_agent_2(clip, [], {"available_memes": [], "available_sfx": []},
                                  llm_client=_fake_llm(plan))
    assert "music_file" not in result


def test_llm_plan_cannot_reference_media_outside_the_asset_inventories():
    plan = {"clip_tone": "neutral", "cuts_to_keep": [{"start": 0, "end": 10}], "overlays": [{
        "time": 1, "duration": 2, "meme_file": "../outside.mp4",
        "sfx_file": "../outside.wav",
    }]}
    assets = {"available_memes": ["allowed.mp4"], "available_sfx": ["allowed.wav"]}
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10}, [], assets, llm_client=_fake_llm(plan)
    )
    assert result["overlays"][0]["meme_file"] == ""
    assert result["overlays"][0]["sfx_file"] == ""


def _fake_segments():
    word = MagicMock(word=" salut ", start=0.123, end=0.456)
    return [MagicMock(words=[word]), MagicMock(words=None)]


def test_whisper_retries_unreadable_native_model_with_python_stream(tmp_path, monkeypatch):
    (tmp_path / "model.bin").write_bytes(b"weights")
    (tmp_path / "config.json").write_bytes(b"{}")
    (tmp_path / "tokenizer.json").write_bytes(b"tokenizer")
    calls = []
    expected = object()

    def load_model(path, **kwargs):
        calls.append((path, kwargs))
        if len(calls) == 1:
            raise RuntimeError("Unable to open file 'model.bin' in model")
        assert kwargs["files"]["model.bin"].read() == b"weights"
        assert kwargs["files"]["config.json"] == b"{}"
        assert kwargs["files"]["tokenizer.json"] == b"tokenizer"
        return expected

    monkeypatch.setattr(pipeline, "WhisperModel", load_model)
    monkeypatch.setattr(pipeline, "download_model", lambda size: str(tmp_path))
    assert pipeline._load_whisper_cpu("tiny", 2) is expected
    assert calls[0][0] == "tiny"
    assert calls[1][0] == str(tmp_path)
    assert calls[1][1]["cpu_threads"] == 2
    assert (tmp_path / "model.bin").read_bytes() == b"weights"


def test_whisper_does_not_retry_unrelated_native_errors(monkeypatch):
    monkeypatch.setattr(pipeline, "WhisperModel", MagicMock(side_effect=RuntimeError("out of memory")))
    download = MagicMock()
    monkeypatch.setattr(pipeline, "download_model", download)
    with pytest.raises(RuntimeError, match="out of memory"):
        pipeline._load_whisper_cpu("tiny", 1)
    download.assert_not_called()


@pytest.mark.parametrize("failure_point", ["native", "python"])
def test_whisper_redownloads_isolated_after_untrusted_cache_link(
    tmp_path, monkeypatch, failure_point
):
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "model.bin").write_bytes(b"shared")
    (shared / "config.json").write_bytes(b"{}")
    marker = shared / "keep.incomplete"
    marker.write_text("shared", encoding="utf-8")
    monkeypatch.setattr(pipeline, "BASE_DIR", tmp_path / "app")
    error = OSError("untrusted mount point")
    error.winerror = 448
    expected = object()
    loads = []
    downloads = []
    read_bytes = Path.read_bytes

    def read_shared(path):
        if path == shared / "config.json":
            raise error
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read_shared)

    def load_model(path, **kwargs):
        loads.append(path)
        if len(loads) == 1:
            if failure_point == "native":
                raise error
            raise RuntimeError("Unable to open file 'model.bin' in model")
        assert Path(path).is_dir()
        return expected

    def download(size, **kwargs):
        downloads.append(kwargs)
        if not kwargs:
            return str(shared)
        output = Path(kwargs["output_dir"])
        output.mkdir(parents=True)
        (output / "model.bin").write_bytes(b"isolated")
        return str(output)

    monkeypatch.setattr(pipeline, "WhisperModel", load_model)
    monkeypatch.setattr(pipeline, "download_model", download)
    assert pipeline._load_whisper_cpu("small", 2) is expected
    isolated = downloads[-1]
    assert Path(isolated["output_dir"]).is_relative_to(pipeline.BASE_DIR)
    assert Path(isolated["cache_dir"]).is_relative_to(pipeline.BASE_DIR)
    assert loads[-1] == isolated["output_dir"]
    assert marker.read_text(encoding="utf-8") == "shared"


def test_whisper_does_not_redownload_for_other_filesystem_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WhisperModel", MagicMock(
        side_effect=RuntimeError("Unable to open file 'model.bin' in model")))
    download = MagicMock(side_effect=PermissionError("access denied"))
    monkeypatch.setattr(pipeline, "download_model", download)
    with pytest.raises(PermissionError, match="access denied"):
        pipeline._load_whisper_cpu("small", 1)
    download.assert_called_once_with("small")


def test_whisper_isolated_model_retains_python_stream_fallback(tmp_path, monkeypatch):
    error = OSError("untrusted mount point")
    error.winerror = 448
    expected = object()
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    (model_dir / "model.bin").write_bytes(b"weights")
    (model_dir / "config.json").write_bytes(b"{}")
    calls = []

    def load_model(path, **kwargs):
        calls.append(path)
        if len(calls) == 1:
            raise error
        if "files" not in kwargs:
            raise RuntimeError("Unable to open file 'model.bin' in model")
        assert kwargs["files"]["model.bin"].read() == b"weights"
        return expected

    monkeypatch.setattr(pipeline, "BASE_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "WhisperModel", load_model)
    monkeypatch.setattr(pipeline, "download_model", lambda *args, **kwargs: str(model_dir))
    assert pipeline._load_whisper_cpu("tiny", 2) is expected
    assert calls == ["tiny", str(model_dir), str(model_dir)]


def test_whisper_logs_loading_errors_without_deleting_shared_cache(tmp_path, monkeypatch, capsys):
    cache = tmp_path / "cache"
    cache.mkdir()
    marker = cache / "keep.incomplete"
    marker.write_text("shared", encoding="utf-8")
    monkeypatch.setenv("HF_HUB_CACHE", str(cache))
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "_load_whisper_cpu", MagicMock(side_effect=RuntimeError("disk unavailable")))
    with pytest.raises(RuntimeError, match="disk unavailable"):
        pipeline.transcribe_video(tmp_path / "video.mp4", model_size="medium", device="cpu")
    assert marker.read_text(encoding="utf-8") == "shared"
    output = capsys.readouterr().out
    assert all(f"Erreur {model}: disk unavailable" in output for model in ("medium", "small", "tiny"))


def test_transcription_cache_is_specific_to_each_video(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    first, second = tmp_path / "a" / "video.mp4", tmp_path / "b" / "video.mp4"
    for index, path in enumerate((first, second)):
        path.parent.mkdir()
        path.write_bytes(b"x" * (index + 1))
    monkeypatch.setattr(pipeline, "_load_whisper_cpu", MagicMock(return_value=object()))
    monkeypatch.setattr(pipeline, "_transcribe_words", lambda model, path, on_gpu: [{"word": path.parent.name}])
    assert pipeline.transcribe_video(first, "tiny", "cpu") == [{"word": "a"}]
    assert pipeline.transcribe_video(second, "tiny", "cpu") == [{"word": "b"}]


def test_transcription_does_not_reuse_the_french_only_cache(tmp_path, monkeypatch):
    video = tmp_path / "source.mp4"
    video.touch()
    stat = video.stat()
    signature = f"{video.resolve()}|{stat.st_size}|{stat.st_mtime_ns}"
    old_key = hashlib.sha1(signature.encode("utf-8")).hexdigest()[:10]
    (tmp_path / f"source_{old_key}_medium_words.json").write_text("[]", encoding="utf-8")
    words = [{"word": "Hello!", "start": 0.1, "end": 0.5}]
    transcribe = MagicMock(return_value=words)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "_load_whisper_cpu", MagicMock())
    monkeypatch.setattr(pipeline, "_transcribe_words", transcribe)
    assert pipeline.transcribe_video(video, "medium", "cpu") == words
    assert pipeline.transcribe_video(video, "medium", "cpu") == words
    transcribe.assert_called_once()


def test_whisper_uses_batched_pipeline_with_fast_options(monkeypatch):
    calls = {}

    class FakeBatched:
        def __init__(self, model):
            calls["model"] = model

        def transcribe(self, path, **kwargs):
            calls["kwargs"] = kwargs
            return _fake_segments(), None

    monkeypatch.setattr(pipeline, "BatchedInferencePipeline", FakeBatched)
    model = MagicMock()
    words = pipeline._transcribe_words(model, Path("v.mp4"), on_gpu=False)
    assert words == [{"word": "salut", "start": 0.12, "end": 0.46}]
    assert calls["model"] is model
    assert calls["kwargs"]["batch_size"] == 8 and calls["kwargs"]["beam_size"] == 1
    assert calls["kwargs"]["without_timestamps"] is False
    assert calls["kwargs"]["language"] is None


def test_whisper_falls_back_to_standard_mode_with_vad(monkeypatch):
    class BrokenBatched:
        def __init__(self, model):
            raise RuntimeError("no batch")

    monkeypatch.setattr(pipeline, "BatchedInferencePipeline", BrokenBatched)
    model = MagicMock()
    model.transcribe.return_value = (_fake_segments(), None)
    words = pipeline._transcribe_words(model, Path("v.mp4"), on_gpu=True)
    assert [w["word"] for w in words] == ["salut"]
    kwargs = model.transcribe.call_args.kwargs
    assert kwargs["vad_filter"] is True and kwargs["beam_size"] == 1
    assert kwargs["language"] is None


def test_minimum_three_clips_even_without_potential():
    words = [{"word": "mot", "start": float(t), "end": t + 0.5} for t in range(0, 600, 2)]
    ai_clip = {"clip_id": "clip_01", "start_time": 100.0, "end_time": 140.0, "hook_title": "IA", "viral_score": 4.0}
    clips = pipeline.ensure_minimum_clips([ai_clip], words, [], 600.0)
    assert len(clips) == 3
    assert clips[0] is ai_clip
    assert len({c["clip_id"] for c in clips}) == 3
    spans = sorted((c["start_time"], c["end_time"]) for c in clips)
    assert all(a_end <= b_start for (_, a_end), (b_start, _) in zip(spans, spans[1:]))
    assert all(0 <= c["start_time"] and c["end_time"] <= 600 for c in clips)
    assert pipeline.ensure_minimum_clips(clips, words, [], 600.0) == clips
    assert len(pipeline.ensure_minimum_clips([], words, [], 600.0)) == 3


def test_requested_clip_count_reaches_the_prompt_and_the_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    client = _fake_llm({"clips": []})
    pipeline.run_agent_1("texte", llm_client=client, model_name="m", min_clips=7)
    system = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "7 vidéos" in system
    pipeline.run_agent_1("texte", llm_client=client, model_name="m")
    assert "vidéos" not in client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    words = [{"word": "mot", "start": float(t), "end": t + 0.5} for t in range(0, 900, 2)]
    assert len(pipeline.ensure_minimum_clips([], words, [], 900.0, 7)) == 7
    clips = pipeline.ensure_minimum_clips([], words, [], 900.0, desktop_app.MAX_CLIP_COUNT)
    assert len(clips) == 20 and len({c["clip_id"] for c in clips}) == 20
    spans = sorted((c["start_time"], c["end_time"]) for c in clips)
    assert all(end <= next_start for (_, end), (next_start, _) in zip(spans, spans[1:]))


def test_agent_1_assigns_local_clip_ids_before_saving(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    client = _fake_llm({"clips": [
        {"clip_id": "Identifiant externe", "start_time": 0, "end_time": 20},
        {"clip_id": "Identifiant externe", "start_time": 20, "end_time": 40},
        {"start_time": 40, "end_time": 60},
    ]})
    clips = pipeline.run_agent_1("texte", llm_client=client, model_name="m", video_duration=60)
    assert [clip["clip_id"] for clip in clips] == ["clip_01", "clip_02", "clip_03"]
    assert json.loads((tmp_path / "agent1_clips.json").read_text(encoding="utf-8")) == clips


def test_minimum_clips_prefers_busy_windows_and_chat_peaks():
    words = [{"word": "x", "start": float(t), "end": t + 0.4} for t in range(300, 340)]
    peaks = [{"start_sec": 500.0, "end_sec": 520.0, "hype_score": 50}]
    clips = pipeline.ensure_minimum_clips([], words, peaks, 600.0, minimum=2)
    starts = [c["start_time"] for c in clips]
    assert any(s <= 340 and s + 35 >= 300 for s in starts)
    assert any(s <= 510 <= s + 35 for s in starts)


def test_subtitles_glue_elisions_back_to_the_previous_word(tmp_path):
    words = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
             for i, w in enumerate(["raconte", "l", "'histoire", "j", "'ai", "dit"])]
    ass = tmp_path / "s.ass"
    pipeline.build_ass_subtitles(words, 0.0, 10.0, ass)
    text = ass.read_text(encoding="utf-8")
    assert "l'histoire" in text and "j'ai" in text and " 'histoire" not in text and " 'ai" not in text


def _ffmpeg_path():
    candidate = shutil.which("ffmpeg") or pipeline.FFMPEG
    return candidate if candidate and (shutil.which(candidate) or Path(candidate).exists()) else None


def test_render_normalizes_voice_to_platform_loudness(tmp_path, monkeypatch):
    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    video = tmp_path / "quiet.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=5",
        "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=44100", "-af", "volume=-30dB", "-t", "8",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    output = tmp_path / "out.mp4"
    pipeline.render_clip_with_ffmpeg(video, {"clip_id": "c", "start_time": 0, "end_time": 8},
                                     {"cuts_to_keep": [{"start": 0, "end": 8}]}, [], output)
    report = subprocess.run([ffmpeg, "-hide_banner", "-i", str(output), "-af", "ebur128=peak=true", "-f", "null", "-"],
                            capture_output=True, text=True).stderr
    summary = report[report.rindex("Summary:"):]
    loudness = float(re.search(r"I:\s+(-?\d+\.\d+) LUFS", summary).group(1))
    true_peak = float(re.search(r"Peak:\s+(-?\d+\.\d+) dBFS", summary).group(1))
    assert -15 <= loudness <= -13
    assert true_peak <= -1.0


def _loudness_report(ffmpeg, path, start=None, duration=None):
    trim = ["-ss", str(start), "-t", str(duration)] if start is not None else []
    report = subprocess.run([ffmpeg, "-hide_banner", *trim, "-i", str(path), "-af", "ebur128=peak=true",
                             "-f", "null", "-"], capture_output=True, text=True).stderr
    summary = report[report.rindex("Summary:"):]
    return (float(re.search(r"I:\s+(-?\d+\.\d+) LUFS", summary).group(1)),
            float(re.search(r"Peak:\s+(-?\d+\.\d+) dBFS", summary).group(1)))


def test_loud_meme_sound_stays_under_the_voice_and_final_level_hits_target(tmp_path, monkeypatch):
    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "SFX_DIR", tmp_path)
    video = tmp_path / "quiet.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=5",
        "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=44100", "-af", "volume=-30dB", "-t", "10",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    # Son de mème saturé, comme les bruitages générés trop forts de la bibliothèque
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=1:duration=2",
                    "-af", "volume=6dB", str(tmp_path / "loud.wav")],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    output = tmp_path / "out.mp4"
    pipeline.render_clip_with_ffmpeg(
        video, {"clip_id": "c", "start_time": 0, "end_time": 10},
        {"cuts_to_keep": [{"start": 0, "end": 10}],
         "overlays": [{"time": 5, "duration": 2, "meme_file": "", "sfx_file": "loud.wav"}]},
        [], output, mode="normal")

    loudness, true_peak = _loudness_report(ffmpeg, output)
    voice_only, _ = _loudness_report(ffmpeg, output, 1, 3)
    with_sfx, _ = _loudness_report(ffmpeg, output, 5, 2)
    assert -15 <= loudness <= -13
    assert true_peak <= -1.0
    assert with_sfx - voice_only <= 3


def test_camera_preview_draws_the_zone_on_a_real_video_frame(qt_app, tmp_path):
    dialog = desktop_app.CameraPreviewDialog(None, None)
    dialog.update_preview(330, 280, 1320, 800)
    assert dialog.canvas.pixmap().width() == 640 and dialog.frame is None

    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    video = tmp_path / "v.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=5", "-t", "2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    with_video = desktop_app.CameraPreviewDialog(None, video)
    with_video.update_preview(330, 280, 1320, 800)
    assert with_video.frame is not None and not with_video.canvas.pixmap().isNull()


@pytest.mark.parametrize(("destination", "expected"), [
    (QPoint(140, 130), (390, 360)),
    (QPoint(1, 1), (0, 0)),
    (QPoint(639, 359), (1590, 800)),
])
def test_camera_preview_drag_updates_and_clamps_position(qt_app, destination, expected):
    dialog = desktop_app.CameraPreviewDialog(None, None)
    dialog.update_preview(330, 280, 300, 300)
    dialog.show()
    qt_app.processEvents()
    QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(110, 110))
    QTest.mouseMove(dialog.canvas, destination)
    QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=destination)
    assert (dialog.region["cam_x"].value(), dialog.region["cam_y"].value()) == expected
    assert (dialog.region["cam_w"].value(), dialog.region["cam_h"].value()) == (330, 280)
    dialog.close()


def test_camera_preview_click_outside_does_not_drag(qt_app):
    dialog = desktop_app.CameraPreviewDialog(None, None)
    dialog.update_preview(330, 280, 300, 300)
    dialog.show()
    qt_app.processEvents()
    QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(10, 10))
    QTest.mouseMove(dialog.canvas, QPoint(140, 130))
    QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=QPoint(140, 130))
    assert (dialog.region["cam_x"].value(), dialog.region["cam_y"].value()) == (300, 300)
    dialog.close()


def test_preview_saves_manual_camera_settings(window, monkeypatch, tmp_path):
    settings_file = tmp_path / "settings.json"
    monkeypatch.setattr(desktop_app, "SETTINGS_FILE", settings_file)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: json.loads(settings_file.read_text(encoding="utf-8")))
    desktop_app.save_settings({"provider": "Groq"})

    def accept_with_changes(dialog):
        dialog.show()
        QApplication.processEvents()
        QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(450, 276))
        QTest.mouseMove(dialog.canvas, QPoint(410, 216))
        QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=QPoint(410, 216))
        return desktop_app.QDialog.Accepted

    monkeypatch.setattr(desktop_app.CameraPreviewDialog, "exec", accept_with_changes)
    window._show_camera_preview()
    saved = desktop_app.load_settings()
    assert saved["provider"] == "Groq"
    assert saved["cam_x"] == window.cam["cam_x"].value() == 1200
    assert saved["cam_y"] == window.cam["cam_y"].value() == 620
    assert not saved["auto_cam"] and not window.auto_cam.isChecked()


def test_preview_cancel_does_not_save_drag(window, monkeypatch):
    monkeypatch.setattr(desktop_app, "save_settings", lambda settings: pytest.fail("unexpected save"))

    def cancel_after_drag(dialog):
        dialog.show()
        QApplication.processEvents()
        QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(450, 276))
        QTest.mouseMove(dialog.canvas, QPoint(410, 216))
        QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=QPoint(410, 216))
        return desktop_app.QDialog.Rejected

    monkeypatch.setattr(desktop_app.CameraPreviewDialog, "exec", cancel_after_drag)
    window._show_camera_preview()
    assert (window.cam["cam_x"].value(), window.cam["cam_y"].value()) == (1320, 800)
    assert window.auto_cam.isChecked()


def test_modes_hide_camera_settings(window):
    assert not window.cam_box.isHidden() and not window.game_box.isHidden()
    assert not window.lol_box.isHidden()
    window.mode.setCurrentIndex(1)
    assert window.cam_box.isHidden() and window.game_box.isHidden() and window.lol_box.isHidden()
    window.mode.setCurrentIndex(0)
    assert not window.cam_box.isHidden() and not window.game_box.isHidden() and not window.lol_box.isHidden()


def test_lol_capture_worker_surfaces_connection_errors(qt_app, tmp_path, monkeypatch):
    def fail(*args):
        raise OSError("API indisponible")
    monkeypatch.setattr(desktop_app.lol_events, "monitor_live_events", fail)
    worker = desktop_app.LiveEventWorker(tmp_path / "events.json")
    result = []
    worker.finished.connect(lambda ok, message: result.append((ok, message)))
    worker.run()
    assert result and result[0][0] is False and "API indisponible" in result[0][1]


def test_closing_window_stops_active_lol_capture(window, tmp_path, monkeypatch):
    entered = threading.Event()
    stopped = threading.Event()

    def monitor(path, stop, update):
        entered.set()
        if stop.wait(5):
            stopped.set()

    monkeypatch.setattr(desktop_app.lol_events, "monitor_live_events", monitor)
    worker = desktop_app.LiveEventWorker(tmp_path / "events.json")
    thread = QThread(window)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    window.lol_worker, window.lol_thread = worker, thread
    thread.start()
    assert entered.wait(5)
    try:
        window.close()
        assert stopped.is_set()
        assert not thread.isRunning()
    finally:
        worker.stop()
        thread.quit()
        thread.wait(5000)


def test_cancel_editing_does_not_stop_lol_capture(window):
    window.worker = MagicMock()
    window.lol_worker = MagicMock()
    window.lol_thread = MagicMock()
    window.lol_thread.isRunning.return_value = True
    try:
        window._cancel()
        window.worker.cancel.assert_called_once()
        window.lol_worker.stop.assert_not_called()
    finally:
        window.worker = window.lol_worker = window.lol_thread = None


@pytest.mark.parametrize("style", ["", "gaming"])
def test_normal_worker_does_not_require_camera(tmp_path, monkeypatch, style):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "ENHANCEMENT_PRESET", "")
    monkeypatch.setattr(pipeline, "detect_facecam", lambda *args: pytest.fail("camera detection called"))
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    clip = {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "viral_score": 8}
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: [clip])
    plan_agent = MagicMock(return_value={
        "cuts_to_keep": [{"start": 0, "end": 1}]
    })
    monkeypatch.setattr(pipeline, "run_agent_2", plan_agent)
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {})
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args, **kwargs: rendered.append(kwargs))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "mode": "normal", "enhancement": style, "auto_cam": True, "provider": "Groq", "llm_key": "test-key",
        "model": "test", "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert rendered == [{"mode": "normal"}]
    assert plan_agent.call_args.kwargs.get("continuous_gameplay", False) is (style == "gaming")


def test_worker_uses_synchronized_game_events_and_keeps_fight(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 35.0)
    events_path = tmp_path / "events.json"
    desktop_app.lol_events.save_events(events_path, [
        {"id": 1, "time": 254.3, "type": "kill", "assists": 2},
        {"id": 2, "time": 259.4, "type": "kill", "assists": 1},
    ])
    prompts = []
    def select(prompt, **kwargs):
        prompts.append(prompt)
        return [{"clip_id": "clip_01", "start_time": 0, "end_time": 10, "viral_score": 8}]
    monkeypatch.setattr(pipeline, "run_agent_1", select)
    monkeypatch.setattr(pipeline, "ensure_minimum_clips", lambda clips, *args: clips)
    monkeypatch.setattr(pipeline, "run_agent_2", lambda *args, **kwargs: {
        "cuts_to_keep": [{"start": 2, "end": 3}], "crossfades": [{"at_cut": 0}]
    })
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {})
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.webm", None, {
        "mode": "gaming", "provider": "Groq", "llm_key": "test-key", "model": "test",
        "cam_w": 330, "cam_h": 280, "cam_x": 1320, "cam_y": 800,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
        "lol_events_path": str(events_path), "lol_video_start": 238, "lol_visual": False,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert "16.3s : kill, 2 assistance(s)" in prompts[0]
    event_render = next(args for args in rendered if args[1].get("protected_game_event"))
    assert event_render[1]["start_time"] == 0
    assert event_render[1]["end_time"] == pytest.approx(29.4)
    assert event_render[2]["cuts_to_keep"] == [{"start": 0.0, "end": pytest.approx(29.4)}]
    assert event_render[2]["crossfades"] == []


@pytest.mark.parametrize(("action", "start"), [(100, 40), (30, 0)])
def test_gaming_action_keeps_available_minute_in_render(tmp_path, monkeypatch, action, start):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 200.0)
    clip = {"clip_id": "clip_01", "start_time": action, "end_time": action + 10,
            "action_start_time": action, "viral_score": 8}
    agent_options = []
    def select(*args, **kwargs):
        agent_options.append(kwargs)
        return [clip]
    monkeypatch.setattr(pipeline, "run_agent_1", select)
    monkeypatch.setattr(pipeline, "ensure_minimum_clips", lambda clips, *args: clips)
    monkeypatch.setattr(pipeline, "run_agent_2", lambda *args, **kwargs: {
        "cuts_to_keep": [{"start": 10, "end": 11}], "crossfades": [{"at_cut": 0, "duration": 0.3}]
    })
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {})
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "mode": "gaming", "provider": "Groq", "llm_key": "test-key", "model": "test",
        "cam_w": 330, "cam_h": 280, "cam_x": 1320, "cam_y": 800,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert agent_options[0]["gaming_mode"] is True
    assert clip["start_time"] == start
    assert rendered[0][2]["cuts_to_keep"] == [{"start": 0.0, "end": action + 10 - start}]
    assert rendered[0][2]["crossfades"] == []


@pytest.mark.parametrize("action", [-1, 150, float("nan"), "invalide", True])
def test_gaming_action_rejects_invalid_timestamp(action):
    clip = {"start_time": 50, "end_time": 100, "action_start_time": action}
    with pytest.raises(ValueError, match="action gaming"):
        pipeline.preserve_gaming_action_context(clip, 120)


def test_gaming_action_limits_duration_and_keeps_context():
    clip = {"start_time": 10, "end_time": 500, "action_start_time": 300}
    pipeline.preserve_gaming_action_context(clip, 600)
    assert clip["start_time"] == 240
    assert clip["end_time"] == 420


def test_gaming_clip_without_action_is_limited_to_three_minutes():
    clip = {"start_time": 10, "end_time": 300}
    pipeline.preserve_gaming_action_context(clip, 600)
    assert clip["end_time"] == 190


def test_action_runs_merge_short_gaps_and_ignore_weak_noise():
    scores = [1.0] * 8 + [2.0] * 20 + [1.0] * 8 + [2.0] * 20 + [1.0] * 40 + [1.3] * 20
    assert pipeline.find_action_runs(scores, fps=4) == [(2.0, 14.0)]


def test_clip_is_extended_to_include_whole_fight():
    clip = {"start_time": 100.0, "end_time": 140.0}
    actions = pipeline.extend_clip_to_action(clip, [(90.0, 110.0), (130.0, 160.0), (170.0, 200.0)], 600)
    assert (clip["start_time"], clip["end_time"]) == (88.0, 161.5)
    assert actions == [(90.0, 110.0), (130.0, 160.0)]


def test_fight_extension_is_bounded():
    clip = {"start_time": 100.0, "end_time": 270.0}
    pipeline.extend_clip_to_action(clip, [(50.0, 120.0), (260.0, 400.0)], 600)
    assert (clip["start_time"], clip["end_time"]) == (100.0, 280.0)


def test_clip_bounds_do_not_cut_sentences():
    words = [{"start": 8.0, "end": 9.0}, {"start": 9.1, "end": 10.5},
             {"start": 29.0, "end": 30.0}, {"start": 30.1, "end": 31.5}]
    clip = {"start_time": 9.5, "end_time": 30.0}
    pipeline.snap_clip_to_speech(clip, words, 100)
    assert (clip["start_time"], clip["end_time"]) == pytest.approx((7.9, 31.8))


def test_overlapping_extended_clips_are_merged_or_trimmed():
    clips = [{"clip_id": "a", "start_time": 0, "end_time": 50, "viral_score": 6, "action_intervals": [[40, 50]]},
             {"clip_id": "b", "start_time": 45, "end_time": 90, "viral_score": 8, "action_intervals": [[45, 60]]},
             {"clip_id": "c", "start_time": 80, "end_time": 300, "viral_score": 9}]
    result = pipeline.resolve_clip_overlaps(clips)
    assert [(c["clip_id"], c["start_time"], c["end_time"]) for c in result] == [("b", 0, 90), ("c", 90, 300)]
    assert result[0]["action_intervals"] == [[40, 50], [45, 60]]


def test_jump_cuts_keep_silent_action():
    cuts = [{"start": 0.0, "end": 5.0}, {"start": 20.0, "end": 30.0}]
    assert pipeline.keep_action_in_cuts(cuts, [[103.0, 115.0]], 100.0, 30.0) == [
        {"start": 0.0, "end": 15.0}, {"start": 20.0, "end": 30.0}]


def test_gameplay_crop_defaults_to_full_frame_and_is_clamped():
    crop = desktop_app.Worker._gameplay_crop
    assert crop({}) == "iw:ih:0:0"
    assert crop({"game_custom": True, "game_w": 960, "game_h": 540, "game_x": 480, "game_y": 270}) == \
        "iw*0.50000:ih*0.50000:iw*0.25000:ih*0.25000"
    w, h, x, y = (eval(part.replace("iw*", "").replace("ih*", "")) for part in
                  crop({"game_custom": True, "game_w": 1920, "game_h": 1080, "game_x": 1900, "game_y": 1070}).split(":"))
    assert x + w <= 1.0001 and y + h <= 1.0001 and w > 0 and h > 0


def test_video_height_and_unreadable_files(tmp_path):
    ffmpeg = _ffmpeg_path()
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    assert pipeline.get_video_height(bad) == 1080
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    video = tmp_path / "v.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=5", "-t", "1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert pipeline.get_video_height(video) == 360


def test_game_zone_fields_follow_the_custom_checkbox(window):
    assert not window.game_custom.isChecked()
    assert all(not sb.isEnabled() for sb in window.game.values())
    window.game_custom.setChecked(True)
    assert all(sb.isEnabled() for sb in window.game.values())
    cam, game = window._preview_regions()
    assert game == (1920, 1080, 0, 0) and len(cam) == 4


def test_remaining_time_uses_clip_rendering_pace_and_ignores_review_pauses(window, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(desktop_app.time, "monotonic", lambda: clock[0])
    window._started_at = clock[0]
    window._update_progress(5)
    window._update_progress(40)
    window._update_elapsed()
    assert "estimation après le 1er clip" in window.time_label.text()
    clock[0] += 60                      # premier clip : 60 s de travail sur 4 clips
    window._pause_clock()
    clock[0] += 300                     # relecture du plan par l'utilisateur, non comptée
    window._resume_clock()
    window._update_progress(55)
    clock[0] += 30                      # 30 s déjà écoulées sur le clip suivant
    window._update_elapsed()
    text = window.time_label.text()
    assert "Durée écoulée : 01:30" in text
    assert "Temps restant estimé : 02:30" in text    # 3 clips × 60 s − 30 s
    window._update_progress(100)
    window._update_elapsed()
    assert "Finalisation" in window.time_label.text()


def test_progress_and_results_are_shown_in_the_window(window, tmp_path):
    window._update_progress(42)
    assert window.bar.value() == 42
    assert "42%" in window.progress_title.text()
    clip = tmp_path / "clip_01.mp4"
    window._add_result(str(clip))
    assert window.results.item(0).text() == "clip_01.mp4"
    assert window.results.item(0).data(256) == str(clip)
    assert not window.cancel_btn.isEnabled() and window.start_btn.isEnabled()


def test_retired_saved_model_falls_back_to_default(qt_app, monkeypatch):
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: {"provider": "OpenAI", "model": "gpt-4.1-nano"})
    win = desktop_app.MainWindow()
    assert win.model.currentText() == llm_providers.PROVIDERS["OpenAI"]["models"][0]
    assert "gpt-4.1-nano" not in llm_providers.PROVIDERS["OpenAI"]["models"]
    win.close()


@pytest.mark.parametrize("remember", [False, True])
def test_settings_migrate_old_key_and_respect_remember(qt_app, tmp_path, monkeypatch, remember):
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: {
        "openai_key": "old-key", "model": "gpt-4.1-mini", "remember": True,
    })
    saved = []
    monkeypatch.setattr(desktop_app, "save_settings", lambda data: saved.append(data))
    monkeypatch.setattr(desktop_app, "QThread", MagicMock())
    monkeypatch.setattr(desktop_app, "Worker", MagicMock())
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: MagicMock())
    win = desktop_app.MainWindow()
    assert win.llm_key.text() == "old-key"
    assert win.model.currentText() == "gpt-4.1-mini"
    win.provider.setCurrentText("DeepSeek")
    win.llm_key.setText("deepseek-key")
    win.remember.setChecked(remember)
    win.disable_memes.setChecked(True)
    video = tmp_path / "video.mp4"
    video.touch()
    win.video_edit.setText(str(video))
    win._start()
    assert saved[0]["provider"] == "DeepSeek"
    assert saved[0]["disable_memes"] is True
    assert desktop_app.Worker.call_args.args[2]["disable_memes"] is True
    assert "openai_key" not in saved[0] and "llm_key" not in saved[0]
    monkeypatch.setattr(desktop_app, "load_settings", lambda: saved[0])
    restored_options = desktop_app.MainWindow()
    assert restored_options.disable_memes.isChecked()
    restored_options.close()
    if remember:
        assert {n: desktop_app._unprotect(k) for n, k in saved[0]["llm_keys"].items()} == {
            "OpenAI": "old-key", "DeepSeek": "deepseek-key"}
        assert "old-key" not in str(saved[0]["llm_keys"]) or sys.platform != "win32"
        monkeypatch.setattr(desktop_app, "load_settings", lambda: saved[0])
        restored = desktop_app.MainWindow()
        assert restored.provider.currentText() == "DeepSeek"
        assert restored.llm_key.text() == "deepseek-key"
        restored.provider.setCurrentText("OpenAI")
        assert restored.llm_key.text() == "old-key"
        restored.close()
    else:
        assert "llm_keys" not in saved[0]
    win.thread = None
    win.worker = None
    win.close()


def test_rate_limit_is_reported_without_switching_providers(tmp_path, monkeypatch):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(429, json={"error": {"message": "no credits remaining", "type": "insufficient_quota"}})

    def client_factory(**kwargs):
        return OpenAI(**kwargs, max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handle)))

    monkeypatch.setattr(llm_providers, "OpenAI", client_factory)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "model": "test-model",
        "cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert len(requests) == 1
    assert requests[0].url.host == "api.groq.com"
    assert finished[0][0] is False and "no credits remaining" in finished[0][1]


def test_rejects_unknown_provider_and_empty_key():
    with pytest.raises(ValueError, match="inconnu"):
        llm_providers.create_client("unknown", "key")
    with pytest.raises(ValueError, match="clé API Groq"):
        llm_providers.create_client("Groq", "  ")


def test_ffmpeg_retries_with_installed_version_when_bundled_dll_is_missing(tmp_path, monkeypatch, capsys):
    bundled = tmp_path / "bin" / "ffmpeg.exe"
    installed = tmp_path / "installed" / "ffmpeg.exe"
    monkeypatch.setattr(pipeline, "_bundled_ffmpeg", bundled)
    monkeypatch.setattr(pipeline, "FFMPEG", str(bundled))
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: str(installed))
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd.copy())
        return subprocess.CompletedProcess(cmd, 0xC0000135 if len(calls) == 1 else 0, stderr=b"")

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    pipeline.run_ffmpeg(["ffmpeg", "-version"])
    pipeline.run_ffmpeg(["ffmpeg", "-version"])
    assert [call[0] for call in calls] == [str(bundled), str(installed), str(installed)]
    assert "DLL manquante" in capsys.readouterr().out


def test_ffmpeg_reports_missing_dll_without_an_alternative(tmp_path, monkeypatch):
    bundled = tmp_path / "bin" / "ffmpeg.exe"
    monkeypatch.setattr(pipeline, "_bundled_ffmpeg", bundled)
    monkeypatch.setattr(pipeline, "FFMPEG", str(bundled))
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: None)
    monkeypatch.setattr(pipeline.subprocess, "run", lambda cmd, **kwargs:
                        subprocess.CompletedProcess(cmd, 0xC0000135, stderr=b""))
    with pytest.raises(RuntimeError, match="bibliothèque système est manquante"):
        pipeline.run_ffmpeg(["ffmpeg", "-version"])


@pytest.mark.parametrize("clip", [
    {"start_time": 34.1, "end_time": 55},
    {"start_time": -1, "end_time": 10},
    {"start_time": 10, "end_time": 10},
    {"start_time": 0, "end_time": float("nan")},
    {"start_time": 0},
])
def test_rejects_clip_outside_source(clip):
    with pytest.raises(ValueError, match="clip.*durée"):
        pipeline.validate_clip_times(clip, 35)


@pytest.mark.parametrize("cuts", [
    [{"start": 0, "end": 11}],
    [{"start": -1, "end": 5}],
    [{"start": 5, "end": 5}],
    [{"start": 0, "end": float("inf")}],
    [],
])
def test_rejects_invalid_editing_cuts(cuts):
    with pytest.raises(ValueError, match="découpe"):
        pipeline.validate_cut_times(cuts, 10)


def test_worker_reports_ai_clip_outside_source_before_editing(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 35.0)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    requests = []

    def handle(request):
        requests.append(request)
        body = {"id": "test", "object": "chat.completion", "created": 0, "model": "test",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": json.dumps({"clips": [
                                 {"clip_id": "clip_01", "start_time": 34.1, "end_time": 55}
                             ]})}}]}
        return httpx.Response(200, json=body)

    monkeypatch.setattr(llm_providers, "OpenAI", lambda **kwargs: OpenAI(
        **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle))))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "model": "test-model",
        "cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert len(requests) == 1
    assert finished[0][0] is False and "durée" in finished[0][1]
    assert "35" in json.loads(requests[0].content)["messages"][1]["content"]


def test_render_rejects_truncated_video_without_overwriting_output(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "input.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=5",
        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    output = tmp_path / "output.mp4"
    output.write_bytes(b"existing output")
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    real_duration = pipeline.get_video_duration
    monkeypatch.setattr(pipeline, "get_video_duration",
                        lambda path: 35.0 if path == video else real_duration(path))
    monkeypatch.setattr(pipeline, "detect_facecam", lambda path: None)
    with pytest.raises(RuntimeError, match="durée"):
        pipeline.render_clip_with_ffmpeg(video, {"clip_id": "clip_01", "start_time": 1, "end_time": 9},
                                         {"cuts_to_keep": [{"start": 0, "end": 8}]}, [], output)
    assert output.read_bytes() == b"existing output"
    assert not list(tmp_path.glob("tmp*.mp4"))


@pytest.mark.parametrize("target", [None, "facecam", "gameplay"])
@pytest.mark.parametrize("size", ["320x240", "1280x720", "1920x1080"])
@pytest.mark.parametrize("overlay", [False, True])
def test_worker_renders_video_with_mocked_llm(tmp_path, monkeypatch, target, size, overlay):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "input.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=5",
        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "1",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    overlays = []
    if overlay:
        memes, sfx = tmp_path / "memes", tmp_path / "sfx"
        memes.mkdir()
        sfx.mkdir()
        subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=red:size=160x120:rate=5",
                        "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(memes / "m.mp4")],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "sine=frequency=880", "-t", "0.5",
                        str(sfx / "s.wav")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        monkeypatch.setattr(pipeline, "MEMES_DIR", memes)
        monkeypatch.setattr(pipeline, "SFX_DIR", sfx)
        overlays = [{"time": 0.2, "duration": 0.6, "position": "bottom_right",
                     "meme_file": "m.mp4", "sfx_file": "s.wav"}]
    replies = iter([
        {"clips": [{"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test"}]},
        {"cuts_to_keep": [{"start": 0, "end": 1}],
         "zoom_events": ([{"start": 0, "end": 0.5, "scale": 1.15, "target": target}] if target else []),
         "overlays": overlays},
    ])

    def handle(request):
        body = {"id": "test", "object": "chat.completion", "created": 0, "model": "test",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": json.dumps(next(replies))}}]}
        return httpx.Response(200, json=body)

    monkeypatch.setattr(llm_providers, "OpenAI", lambda **kwargs: OpenAI(
        **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle))))
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 0, "end": 0.5}
    ])
    worker = desktop_app.Worker(video, None, {
        "provider": "Groq", "llm_key": "test-key", 
        "model": llm_providers.PROVIDERS["Groq"]["models"][0], "cam_w": 360,
                "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished, clips = [], []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.clip_done.connect(clips.append)
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert len(clips) == 1 and os.path.getsize(clips[0]) > 0
    assert pipeline.get_video_duration(Path(clips[0])) == pytest.approx(1.0, abs=0.1)


@pytest.mark.parametrize("corner", ["bas-droite", "haut-gauche"])
def test_detect_facecam_finds_the_face_corner(tmp_path, monkeypatch, corner):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    x, y = (480, 250) if corner == "bas-droite" else (20, 10)
    video = tmp_path / "input.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        f"color=c=0x203040:s=640x360:r=5,drawbox=x={x}:y={y}:w=110:h=100:color=0xD2A58C:t=fill",
        "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "cv2", None)  # chemin de repli : couleur de peau
    cam = pipeline.detect_facecam(video, interval=1)
    assert cam is not None
    face_x, face_y = (x + 55) * 3, (y + 50) * 3
    assert cam["cam_x"] <= face_x <= cam["cam_x"] + cam["cam_w"]
    assert cam["cam_y"] <= face_y <= cam["cam_y"] + cam["cam_h"]


def test_stable_face_is_the_webcam_not_the_moving_game_faces():
    webcam = (575.0, 68.0, 23.0, 30.0, 0.9)
    detections = [[webcam, (100.0 + 40 * i, 150.0, 30.0, 30.0, 0.95)] for i in range(10)]
    assert pipeline.pick_stable_face(detections, 10, 640, 360) == (575.0, 68.0, 23.0, 30.0)
    moving_only = [[(30.0 * i, 20.0 * i, 30.0, 30.0, 0.9)] for i in range(10)]
    assert pipeline.pick_stable_face(moving_only, 10, 640, 360) is None
    assert pipeline.pick_stable_face([[webcam], [webcam]] + [[]] * 20, 22, 640, 360) is None


@pytest.mark.parametrize("face", [(575, 68, 23, 30), (0, 0, 40, 40), (600, 330, 40, 30), (200, 100, 400, 250)])
def test_camera_rect_stays_inside_the_frame_with_the_webcam_ratio(face):
    cam = pipeline._camera_rect_around_face(face, 640, 360)
    assert cam["cam_x"] >= 0 and cam["cam_y"] >= 0
    assert cam["cam_x"] + cam["cam_w"] <= 1920 and cam["cam_y"] + cam["cam_h"] <= 1080
    assert cam["cam_w"] / cam["cam_h"] == pytest.approx(1080 / 624, rel=0.03)


def test_detect_facecam_returns_none_without_a_face(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "input.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=0x203040:s=640x360:r=5", "-t", "6",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    assert pipeline.detect_facecam(video, interval=1) is None
