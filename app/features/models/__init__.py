"""Models and updates: the graphics card add-on, the voice and transcription models, lyrics fonts, yt-dlp, and updating the app."""
FEATURE = dict(
    name="models",
    routes=["gpu_status", "install_gpu", "vocals_status", "download_vocal_model", "model_status", "download_model",
            "check_update", "download_update", "install_update", "ytdlp_version", "font_ensure",
            "ytdlp_check", "update_ytdlp", "models_on_disk"],
    phone=["install_gpu", "vocals_status", "download_vocal_model", "model_status", "download_model", "check_update",
           "font_ensure", "ytdlp_check", "update_ytdlp"],
    data=["models/", "gpu/", "fonts/", "partial/"],
    emits=["gpu", "model", "upd", "vocals"],
    tier="core",
)
