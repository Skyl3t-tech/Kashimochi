# Copyright (c) 2026 Skyl3t-tech. MIT License, see LICENSE.
"""App basics: the parts every Tobiume app needs (settings, backups, plain error messages, problem reports).

An app calls configure() once at start-up; nothing here names an app. See README.md."""
from dataclasses import dataclass, field
from pathlib import Path

VERSION = "0.2.0"


@dataclass
class App:
    name: str                      # how people read it, e.g. "Kashimochi"
    version: str                   # the app's own version
    data: Path                     # the app's data folder (settings.json, log.txt)
    word: str = ""                 # the name inside sentences (default: name), e.g. "かしもち"
    report_to: str = "hello@tobiume.app"
    log_name: str = "log.txt"
    secrets: tuple = ()            # settings keys never shown in a report (API keys…)
    report_settings: tuple = ()    # settings keys a report may show
    extra: dict = field(default_factory=dict)

    def __post_init__(self):
        self.data = Path(self.data)
        self.word = self.word or self.name


APP = None


def configure(**kw):
    """Once at start-up: App(name=, version=, data=, ...). -> the App."""
    global APP
    APP = App(**kw)
    from . import fs
    fs.init(APP.data)
    return APP


def app():
    if APP is None:
        raise RuntimeError("app_basics.configure() wasn't called")
    return APP
