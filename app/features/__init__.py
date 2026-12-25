"""KM's features (App Framework §3.1, phase C): one folder each, moved out of server.py one at a time.

Each has a manifest (__init__.py, FEATURE = dict(...): what it serves, emits and stores, and its tier) and api.py, a
class whose methods are mixed into server.Api. Only the methods a manifest lists are callable (/api/<method>), by
the callers it lists (infra/routes.py). They still share the Api's
state (store, settings, events) through self, until each gets a service of its own.
"""
from .anki.api import AnkiApi
from .backup.api import BackupApi
from .decks.api import DecksApi
from .dev.api import DevApi
from .dictionaries.api import DictionariesApi
from .files.api import FilesApi
from .karaoke.api import KaraokeApi
from .karaoke.ios import IosMediaApi
from .library.api import LibraryApi
from .lyrics.api import LyricsApi
from .models.api import ModelsApi
from .phone.api import PhoneApi
from .party.api import PartyApi
from .processing.align import AlignApi
from .processing.missed import MissedSingingApi
from .processing.api import ProcessingApi
from .review.api import ReviewApi
from .settings.api import SettingsApi
from .samesong.api import SameSongApi
from .songinfo.api import SongInfoApi
from .speech.api import SpeechApi
from .beats.api import BeatsApi
from .songmeta.api import SongMetaApi
from .sing.api import SingApi
from .storage.api import StorageApi
from .studio.api import StudioApi
from .study.api import StudyApi
from .support.api import SupportApi
from .translation.api import TranslationApi
from .transfer.api import TransferApi
from .transfer.pull import PullApi
from .video.api import VideoApi

MIXINS = (
    SettingsApi, LibraryApi, BackupApi, StorageApi, SupportApi, DecksApi, AnkiApi, ReviewApi, StudyApi, KaraokeApi,
    SingApi, StudioApi, LyricsApi, VideoApi, TranslationApi, ModelsApi, DictionariesApi, ProcessingApi, AlignApi, MissedSingingApi,
    DevApi, PhoneApi, IosMediaApi, PartyApi, FilesApi, SongInfoApi, SameSongApi, SpeechApi, SongMetaApi, BeatsApi,
    TransferApi, PullApi,
)

# the manifests, for the route table (infra/routes.py)
MANIFESTS = [__import__(f"features.{n}", fromlist=["FEATURE"]).FEATURE for n in (
    "anki", "backup", "beats", "decks", "dev", "dictionaries", "files", "karaoke", "library", "lyrics", "models", "party", "phone",
    "processing", "review", "samesong", "settings", "songinfo", "songmeta", "speech", "sing", "storage", "studio", "study", "support", "transfer", "translation", "video")]
