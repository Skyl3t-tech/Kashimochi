"""Hard on cards being learned: a session ends (V, 23 Dec: the remaining cards came back at each Hard, without end)."""
import json
import unittest

import kmtest

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4


class HardMovesOn(unittest.TestCase):
    def setUp(self):
        _, self.api, _ = kmtest.app()
        self.api.settings.update({"new_per_day": 20, "bury_siblings": False})

    def new_card(self):
        import srs
        return srs.new_card()[0]

    def answers(self, card, *ratings):
        import srs
        for r in ratings:
            card, _, state, _ = srs.review(card, r)
        return card, state

    def test_two_hards_end_the_learning(self):
        card, state = self.answers(self.new_card(), HARD)
        self.assertEqual((state, json.loads(card)["step"]), (1, 1))
        self.assertEqual(self.answers(card, HARD)[1], 2)

    def test_hard_ends_learning_again(self):
        card, _ = self.answers(self.new_card(), EASY)
        card, state = self.answers(card, AGAIN)
        self.assertEqual(state, 3)
        self.assertEqual(self.answers(card, HARD)[1], 2)

    def test_again_still_starts_over(self):
        card, _ = self.answers(self.new_card(), HARD, AGAIN)
        self.assertEqual(json.loads(card)["step"], 0)

    def test_hard_waits_no_longer_than_good(self):
        import srs
        for before in ((), (HARD,), (GOOD,), (AGAIN,)):
            card = self.new_card()
            for r in before:
                card, _, _, _ = srs.review(card, r)
            due = [srs._answered(srs.scheduler(), card, r, srs.now()).due for r in srs.Rating if r in (HARD, GOOD)]
            self.assertLessEqual((due[0] - due[1]).total_seconds(), 1, before)

    def test_the_session_ends_with_hard_only(self):
        import srs
        x = self.api.store.x
        x("DELETE FROM cards")
        x("DELETE FROM notes")
        for i, w in enumerate(("山", "川", "空"), 1):
            x("INSERT INTO notes(id, deck_id, lang, lemma, kind, created) VALUES(?, 1, 'ja', ?, 'word', ?)", (9000 + i, w, i))
            js, due, state = srs.new_card()
            x("INSERT INTO cards(id, note_id, kind, fsrs, due, state, reps) VALUES(?,?,?,?,?,?,0)", (9000 + i, 9000 + i, "recognition", js, due, state))
        shown = []
        while len(shown) < 20 and (r := self.api.review_next())["card"]:
            shown.append(r["card"]["id"])
            self.api.answer(r["card"]["id"], HARD)
        self.assertEqual(sorted(shown), sorted([9001, 9002, 9003] * 2))
        self.assertTrue(all(a != b for a, b in zip(shown, shown[1:])), shown)


if __name__ == "__main__":
    unittest.main()
