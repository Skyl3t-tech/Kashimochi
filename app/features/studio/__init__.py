"""Studio: takes as layers over the music, projects, mixing and exporting, and the melody."""
FEATURE = dict(
    name="studio",
    routes=["studio", "import_take", "studio_projects", "studio_delete", "studio_save", "studio_layer", "studio_export", "studio_midi", "studio_tune",
            "studio_versions", "studio_version_new", "studio_version_open", "studio_version_rename", "studio_version_delete",
            "redetect_melody"],
    phone=["studio_projects", "studio_delete"],
    data=["takes/ (*.studio.json projects)"],
    emits=[],
    tier="core",
)
