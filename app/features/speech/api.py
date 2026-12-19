"""Spoken words (report C item 1): the window's API methods, mixed into server.Api. The voices are the platform's
(plat Speech: Windows OneCore/SAPI, macOS `say`; Android's TextToSpeech later). Nothing is downloaded or sent anywhere.

Written for 2.0 (report C item 1); no engine code.
"""
from infra.errors import UserError
from plat import P, NotAvailable


class SpeechApi:
    def speak(self, text, lang, rate=None):
        """Says text (a word or a lyric line, at most 500 characters) in lang. -> True. A missing voice is a UserError
        that says where to add one."""
        try:
            P.speech.speak(text, lang, rate or self.settings.get("speak_rate") or 1.0)
        except NotAvailable as e:
            raise UserError(str(e))
        except OSError:
            raise UserError("The computer's voices couldn't be started.")
        return True

    def speak_stop(self):
        P.speech.stop()
        return True

    def speech_voices(self):
        """-> [{"name", "lang"}]: the computer's own voices (an empty list where they can't be listed)."""
        return [{"name": v.get("name", ""), "lang": v.get("lang", "")} for v in P.speech.voices()]
