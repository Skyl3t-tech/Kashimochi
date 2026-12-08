"""KM's features (App Framework §3.1, phase C): one folder each, moved out of server.py one at a time.

Each has a manifest (__init__.py, FEATURE = dict(...): what it serves, emits and stores, and its tier) and api.py, a
class whose methods become the window's API (/api/<method>) by being mixed into server.Api. They still share the Api's
state (store, settings, events) through self, until each gets a service of its own.
"""
from .anki.api import AnkiApi
from .backup.api import BackupApi
from .decks.api import DecksApi
from .dev.api import DevApi
from .dev.hls import DevHlsApi
from .dictionaries.api import DictionariesApi
from .karaoke.api import KaraokeApi
from .karaoke.ios import IosMediaApi
from .library.api import LibraryApi
from .lyrics.api import LyricsApi
from .models.api import ModelsApi
from .phone.api import PhoneApi
from .processing.align import AlignApi
from .processing.missed import MissedSingingApi
from .processing.api import ProcessingApi
from .review.api import ReviewApi
from .settings.api import SettingsApi
from .sing.api import SingApi
from .storage.api import StorageApi
from .studio.api import StudioApi
from .study.api import StudyApi
from .support.api import SupportApi
from .translation.api import TranslationApi
from .video.api import VideoApi

MIXINS = (
    SettingsApi, LibraryApi, BackupApi, StorageApi, SupportApi, DecksApi, AnkiApi, ReviewApi, StudyApi, KaraokeApi,
    SingApi, StudioApi, LyricsApi, VideoApi, TranslationApi, ModelsApi, DictionariesApi, ProcessingApi, AlignApi, MissedSingingApi,
    DevApi, PhoneApi, IosMediaApi, DevHlsApi,
)
