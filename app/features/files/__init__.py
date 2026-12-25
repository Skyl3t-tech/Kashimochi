"""Songs from your own files (F01–F04): add files or a folder, Stop an import, watched folders, dropped files."""
FEATURE = dict(
    name="files",
    routes=["add_files", "add_folder", "folder_info", "imports", "stop_import", "pick_songs", "drop_add",
            "watch_folders", "watch_add", "watch_remove", "handoff_files"],
    phone=["imports", "stop_import", "watch_folders"],  # the others take the computer's files and folders
    data=["library.db: songs (source_path, file_copy, batch...)", "audio/", "videos/", "covers/",
          "settings.json: file_copy, watch_folders"],
    emits=["songs", "song", "import", "files"],
    tier="core",
)
