"""The language someone learns from: the one meanings, translations and cards are written in. It's the app's
language unless set apart in Settings (base_lang), so a Japanese speaker can learn Korean in Japanese while the
app itself stays in English, for example."""

BASES = {"en": "English", "fr": "French", "es": "Spanish", "ja": "Japanese", "ko": "Korean",
         "zh-Hans": "Chinese (Simplified)", "zh-Hant": "Chinese (Traditional)"}
NATIVE = {"en": "English", "fr": "Français", "es": "Español", "ja": "日本語", "ko": "한국어", "zh-Hans": "简体中文",
          "zh-Hant": "繁體中文"}
DEEPL = {"en": "EN-US", "fr": "FR", "es": "ES", "ja": "JA", "ko": "KO", "zh-Hans": "ZH-HANS", "zh-Hant": "ZH-HANT"}
FROM_DEEPL = {v: k for k, v in DEEPL.items()} | {"EN-GB": "en"}
# the song language that is the same language (no translation needed)
SAME = {"en": "en", "ja": "ja", "ko": "ko", "zh-Hans": "zh", "zh-Hant": "zh"}


def base_of(settings):
    b = settings.get("base_lang") or settings.get("ui_lang") or settings.get("ui_lang_auto") or "en"  # (F32: "" follows the computer)
    return b if b in BASES else "en"


def target_code(choice):
    """The base language a translation choice ("deepl:FR", "ms:ja", "llm:zh-Hans") translates into, or ""."""
    p, _, t = (choice or "").partition(":")
    if p == "deepl":
        return FROM_DEEPL.get(t, "")
    return t if t in BASES else ""
