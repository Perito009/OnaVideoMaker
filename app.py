import json
import os
from pathlib import Path
import streamlit as st
from faster_whisper import WhisperModel

import main as pipeline
from llm_providers import PROVIDERS, create_client

# ==========================================
# CONFIGURATION DE LA PAGE
# ==========================================
st.set_page_config(
    page_title="OnaVideoMaker — Studio IA Twitch",
    page_icon="🎬",
    layout="wide",
)

st.title("🎬 OnaVideoMaker — Studio de Clipping Multi-Agents")
st.caption("Analyse VOD & Chat Twitch • Détection virale • Montage 9:16 avec zooms, mèmes locaux/web & sous-titres")

# ==========================================
# BARRE LATÉRALE : CONFIGURATION & ASSETS
# ==========================================
with st.sidebar:
    st.header("⚙️ Configuration")

    provider = st.selectbox("Fournisseur LLM", options=list(PROVIDERS), key="llm_provider")
    llm_keys = st.session_state.setdefault("llm_keys", {})
    api_key_input = st.text_input(
        f"Clé API {provider} (Obligatoire)",
        value=llm_keys.get(provider, os.getenv(PROVIDERS[provider]["env_key"], "")),
        type="password",
        key=f"llm_key_{provider}",
        help="Saisie masquée. Jamais enregistrée dans le code source.",
    )
    llm_keys[provider] = api_key_input

    giphy_key_input = st.text_input(
        "Clé API Giphy (Optionnel — Mèmes Web)",
        value=os.getenv("GIPHY_API_KEY", ""),
        type="password",
        help="Permet à l'Agent 2 de télécharger automatiquement un mème sur Internet s'il manque en local.",
    )

    model_choice = st.selectbox(
        "Modèle LLM (Agents 1 & 2)",
        options=[*PROVIDERS[provider]["models"], "Autre..."],
        index=0,
        key=f"llm_model_{provider}",
    )
    if model_choice == "Autre...":
        model_choice = st.text_input("Identifiant du modèle", key=f"llm_custom_model_{provider}")

    whisper_device = st.selectbox(
        "Matériel Transcription (Whisper)",
        options=["cuda (GPU NVIDIA)", "cpu (Processeur)"],
        index=0,
    )

    whisper_size = st.selectbox(
        "Précision Whisper",
        options=["small", "medium", "large-v3"],
        index=1,
    )

    st.divider()
    st.subheader("📐 Cadrage Webcam (Source 1080p)")
    col_w, col_h = st.columns(2)
    cam_w = col_w.number_input("Largeur (W)", min_value=100, max_value=1920, value=360, step=10)
    cam_h = col_h.number_input("Hauteur (H)", min_value=100, max_value=1080, value=270, step=10)
    col_x, col_y = st.columns(2)
    cam_x = col_x.number_input("Position X", min_value=0, max_value=1920, value=1540, step=10)
    cam_y = col_y.number_input("Position Y", min_value=0, max_value=1080, value=20, step=10)

    st.divider()
    st.subheader("🎭 Bibliothèque Assets")
    assets = pipeline.get_available_assets()
    st.write(f"**Mèmes locaux :** {len(assets['available_memes'])}")
    if assets["available_memes"]:
        st.caption(", ".join(assets["available_memes"][:12]))
    st.write(f"**Bruitages (SFX) :** {len(assets['available_sfx'])}")
    if assets["available_sfx"]:
        st.caption(", ".join(assets["available_sfx"][:12]))

# ==========================================
# ZONE PRINCIPALE : IMPORT & EXÉCUTION
# ==========================================
tab_run, tab_gallery = st.tabs(["🚀 Nouveau Traitement", "🎞️ Clips Générés (Output)"])

with tab_run:
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("1. Vidéo VOD (.mp4)")
        uploaded_video = st.file_uploader("Importer une VOD", type=["mp4", "mkv", "mov"])
        existing_videos = sorted(pipeline.INPUT_DIR.glob("*.mp4"))
        selected_existing = st.selectbox(
            "Ou choisir un fichier déjà dans input/",
            options=["Aucun"] + [v.name for v in existing_videos],
        )

    with col2:
        st.subheader("2. Chat Twitch (.json — optionnel)")
        uploaded_chat = st.file_uploader("Importer le JSON du chat", type=["json"])

    st.divider()
    launch_btn = st.button("✨ Lancer les Agents IA & Monter les Clips", type="primary", use_container_width=True)

    if launch_btn:
        if not api_key_input.strip():
            st.error(f"Renseigne ta clé API {provider} dans la barre latérale à gauche avant de lancer.")
            st.stop()
        if not model_choice.strip():
            st.error("Renseigne un modèle LLM avant de lancer.")
            st.stop()

        video_path: Path | None = None
        if uploaded_video is not None:
            video_path = pipeline.INPUT_DIR / uploaded_video.name
            with open(video_path, "wb") as f:
                f.write(uploaded_video.getbuffer())
        elif selected_existing != "Aucun":
            video_path = pipeline.INPUT_DIR / selected_existing

        if video_path is None or not video_path.exists():
            st.error("Importe une vidéo .mp4 ou sélectionne un fichier dans input/.")
            st.stop()

        chat_path: Path | None = None
        if uploaded_chat is not None:
            chat_path = pipeline.INPUT_DIR / f"{video_path.stem}.json"
            with open(chat_path, "wb") as f:
                f.write(uploaded_chat.getbuffer())
        else:
            candidate_chat = pipeline.INPUT_DIR / f"{video_path.stem}.json"
            if candidate_chat.exists():
                chat_path = candidate_chat

        # Injecter la configuration dynamique dans le module pipeline
        llm_client = create_client(provider, api_key_input)
        pipeline.GIPHY_API_KEY = giphy_key_input.strip()
        pipeline.FACECAM_CROP = f"{int(cam_w)}:{int(cam_h)}:{int(cam_x)}:{int(cam_y)}"

        with st.status("Exécution du pipeline multi-agents en cours...", expanded=True) as status:
            st.write("📊 **Étape 1/4 :** Analyse des pics d'activité du chat...")
            chat_peaks = pipeline.detect_chat_peaks(chat_path)
            st.write(f"→ {len(chat_peaks)} pic(s) de chat repéré(s).")

            st.write("🎙️ **Étape 2/4 :** Transcription mot à mot avec Whisper...")
            if "cpu" in whisper_device:
                cache_file = pipeline.WORK_DIR / f"{video_path.stem}_words.json"
                if cache_file.exists():
                    words_data = json.loads(cache_file.read_text(encoding="utf-8"))
                else:
                    model = WhisperModel(whisper_size, device="cpu", compute_type="int8")
                    segments, _ = model.transcribe(str(video_path), language="fr", word_timestamps=True)
                    words_data = [
                        {"word": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2)}
                        for seg in segments if seg.words for w in seg.words
                    ]
                    cache_file.write_text(json.dumps(words_data, ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                words_data = pipeline.transcribe_video(video_path, model_size=whisper_size)
            st.write(f"→ {len(words_data)} mots horodatés extraits.")

            st.write("🕵️ **Étape 3/4 :** Agent 1 (Détective) — Sélection des meilleurs moments...")
            agent1_input = pipeline.format_transcript_for_agent1(words_data, chat_peaks)
            clips = pipeline.run_agent_1(agent1_input, llm_client=llm_client, model_name=model_choice.strip())
            st.write(f"→ {len(clips)} clip(s) sélectionné(s).")

            if not clips:
                status.update(label="Aucun clip viral détecté sur cet extrait.", state="complete")
                st.warning("L'Agent 1 n'a trouvé aucun extrait répondant aux critères.")
                st.stop()

            st.write("🎬 **Étape 4/4 :** Agent 2 (Monteur) & Rendu vidéo FFmpeg...")
            progress_bar = st.progress(0)
            for i, clip in enumerate(clips):
                clip_id = clip.get("clip_id", f"clip_{i+1:02d}")
                title = clip.get("hook_title", clip_id)
                st.write(f"• Montage de **{clip_id}** : *{title}* (score {clip.get('viral_score', '-')}/10)")

                current_assets = pipeline.get_available_assets()
                plan = pipeline.run_agent_2(
                    clip, words_data, current_assets, llm_client=llm_client, model_name=model_choice.strip()
                )
                (pipeline.WORK_DIR / f"{clip_id}_plan.json").write_text(
                    json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
                )

                safe_title = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in title)
                out_file = pipeline.OUTPUT_DIR / f"{clip_id}_{safe_title[:40]}.mp4"
                pipeline.render_clip_with_ffmpeg(video_path, clip, plan, words_data, out_file)
                progress_bar.progress((i + 1) / len(clips))

            status.update(label="Tous les clips ont été générés avec succès !", state="complete")

        st.success("Traitement terminé ! Va dans l'onglet **🎞️ Clips Générés (Output)** pour les visionner et les télécharger.")

with tab_gallery:
    st.subheader("Clips prêts à publier")
    if st.button("🔄 Rafraîchir la liste"):
        st.rerun()

    output_videos = sorted(pipeline.OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not output_videos:
        st.info("Aucun clip généré pour l'instant dans le dossier output/.")
    else:
        cols = st.columns(3)
        for idx, vid in enumerate(output_videos):
            with cols[idx % 3]:
                st.markdown(f"**{vid.name}**")
                st.video(str(vid))
                with open(vid, "rb") as f:
                    st.download_button(
                        label="⬇️ Télécharger",
                        data=f,
                        file_name=vid.name,
                        mime="video/mp4",
                        key=f"dl_{vid.name}",
                    )