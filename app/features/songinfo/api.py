"""Editing a song (B5): the song's sections found from its lyrics (F14), its details sheet (F21), its lyrics one line a
row (F19) and its furigana (F20). The window's API methods (/api/<name>), mixed into server.Api."""

from infra import log


class SongInfoApi:
    @staticmethod
    def _sections_auto(s, lines):
        """The song's sections found from its timed lyrics (F14, sections.py): the suggestion shown where no sections
        were marked by hand in the Studio. -> [{"t", "end", "kind", "n"}]"""
        import sections
        try:
            return [{"t": x["start"], "end": x["end"], "kind": x["kind"], "n": x["n"]}
                    for x in sections.find([{**l, "idx": i} for i, l in enumerate(lines)], s.get("duration"))]
        except Exception:
            log.error("library", "sections")
            return []

