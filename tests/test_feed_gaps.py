"""The Atom feeds do not date a change across a gap between captures as a change in the last 14 days (full-site review, blocker 8)."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import HEADER, events
from changes import feeds

ATOM = '{http://www.w3.org/2005/Atom}'


def row(vnr):
    return dict(zip(HEADER, [vnr, 'K', '2026-09-01', '2026-12-01', '2026-09-01', '2026-09-01', 'Company']))


def feed(snapshots, name='feed.xml'):
    es, history = events(snapshots)
    return ET.fromstring(feeds(es, snapshots, history)[name].encode('utf-8'))


def titles(snapshots):
    return [e.findtext(ATOM + 'title') for e in feed(snapshots).findall(ATOM + 'entry')]


def test_a_change_across_a_gap_longer_than_the_limit_has_no_dated_entry():
    before, after = [row('111111'), row('222222')], [row('111111'), row('333333')]
    both = ['New on the list: VNR 333333', 'Left the list: VNR 222222']
    # 15 days between the captures: neither the arrival nor the removal can be dated.
    assert titles([('2026-11-01', before), ('2026-11-16', after)]) == []
    # Exactly 14 days is still joined.
    assert titles([('2026-11-02', before), ('2026-11-16', after)]) == both
    # A change between two close captures after a gap is still reported.
    assert titles([('2026-10-01', before), ('2026-11-15', before), ('2026-11-16', after)]) == both


def test_the_subtitle_says_observed_changes_and_names_no_limit():
    snapshots = [('2026-11-15', [row('111111')]), ('2026-11-16', [row('111111')])]
    for name, start in (('feed.xml', 'Observed changes: medicine shortages'), ('feed-fi.xml', 'Havaitut muutokset: Fimean listalle')):
        subtitle = feed(snapshots, name).findtext(ATOM + 'subtitle')
        # The only number is the 14 days, of the window and of a gap.
        assert subtitle.startswith(start) and set(re.findall(r'\d+', subtitle)) == {'14'}, name
