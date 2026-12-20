"""The save cards on the Edit step (and the other .saves lists) line up at every width: a grid of equal columns that
wraps, instead of a row of cards each as wide as its own text with an empty space on the right. Static checks on
ui/styles.css."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')


def rule(selector):
    """The declarations of the first rule whose selector is exactly this one."""
    m = re.search(r'(?m)^' + re.escape(selector) + r' \{([^}]*)\}', CSS)
    return m.group(1) if m else ''


class SaveCards(unittest.TestCase):
    def test_the_list_is_a_grid_of_equal_columns(self):
        saves = rule('.saves')
        self.assertIn('display: grid', saves)
        self.assertIn('repeat(auto-fit, minmax(min(100%, var(--save-min)), 1fr))', saves)
        self.assertNotIn('overflow-x', saves)                  # no sideways scrolling to find a save

    def test_cards_take_their_column(self):
        card = rule('.save')
        self.assertNotIn('flex: none', card)
        self.assertNotIn('max-width', card)
        self.assertIn('min-width: 0', card)

    def test_two_columns_on_a_phone_and_one_save_stays_card_sized(self):
        self.assertIn('@media (max-width: 30rem) { .saves { --save-min: 9.5rem; } }', CSS)
        self.assertIn('.saves:has(> .save:only-child) { grid-template-columns: minmax(0, 20rem); }', CSS)

    def test_long_text_stays_inside_the_card(self):
        self.assertIn('white-space: normal', rule('.save .slot-tag'))     # the Autosave's long badge
        self.assertIn('white-space: normal', rule('.save .saved time'))   # the date on a narrow card
        self.assertIn('display: grid', rule('.save .saved .sv'))          # "Saved" and the date on two lines


if __name__ == '__main__':
    unittest.main()
