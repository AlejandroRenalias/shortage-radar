"""The pilot pages through the whole build (scripts/build.py) on a small register: identity rules and the failure of the build."""
import csv
import re
import sys
from html import unescape
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build
import pilot_pages
from pilot_list import PILOT, path

DAY = '2026-12-03'
RYBELSUS = '383205'
# 40 other listed packages, so that one unmatched notice stays inside the 95 % the build asks for.
OTHERS = [f'{900000 + i}' for i in range(40)]


def product(ref, name, atc, strength):
    return (f'<Laakevalmiste id="{ref}"><Kauppanimi>{name}</Kauppanimi><Vahvuus>{strength}</Vahvuus><Laakemuoto value="tabletti"/>'
            f'<ATC-koodi id="{atc}" value="x"/><Myyntilupa><Haltija>Haltija</Haltija></Myyntilupa></Laakevalmiste>')


def package(vnr, ref, old='', pack='30'):
    return (f'<Pakkaus Laakevalmiste-ref="{ref}"><VNR-numero>{vnr}</VNR-numero>' + (f'<VanhaVNR>{old}</VanhaVNR>' if old else '')
            + f'<Pakkaus_Laakeaine Laakeaine-ref="s"/><Pakkauskokoteksti>{pack}</Pakkauskokoteksti><Pakkauskokoyksikko value="kpl"/><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo></Pakkaus>')


def register_xml(extra=(), drop=()):
    products = [product('other', 'Muu', 'N02BE01', '500 mg'), product('ryb3', 'Rybelsus', 'A10BJ06', '3 mg')]
    packs = [package(v, 'other') for v in OTHERS]
    for m in PILOT:
        products.append(product(m['slug'], m['name'], m['atc'], '14 mg'))
        packs += [package(v, m['slug']) for v in m['vnrs'] if v not in drop]
    return f'<?xml version="1.0" encoding="UTF-8"?><Perusrekisteri><Ajopvm>{DAY}</Ajopvm><Laakeaine id="s"><VaikuttavaAine><Aine value="Substance"/></VaikuttavaAine></Laakeaine>{"".join(products + packs + list(extra))}</Perusrekisteri>'


def run(tmp_path, monkeypatch, vnrs=None, extra=(), drop=()):
    """The full build for a capture that lists `vnrs` (default: every pilot package and the others). Returns {slug: page html}."""
    (tmp_path / 'data/source').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'site').mkdir(exist_ok=True)
    (tmp_path / 'data/source/register.xml').write_text(register_xml(extra, drop), encoding='utf-8')
    vnrs = vnrs or [v for m in PILOT for v in m['vnrs']]
    rows = [{'NordicArticleNumber': v, 'Valid': 'K', 'UnavailableFrom': '2026-11-02', 'EndingDate': '2027-01-20', 'DateOfTheNotification': '2026-11-01',
             'Updated': '2026-11-01', 'Company': 'Firma Oy'} for v in vnrs + OTHERS]
    (tmp_path / 'data/snapshots').mkdir(exist_ok=True)
    with (tmp_path / f'data/snapshots/{DAY}.txt').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, build.HEADER, delimiter=';')
        writer.writeheader(), writer.writerows(rows)
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    build.build()
    return {m['slug']: (tmp_path / 'site' / path(m)).read_text(encoding='utf-8') for m in PILOT if (tmp_path / 'site' / path(m)).is_file()}


def text(html):
    return unescape(re.sub(r'<[^>]+>', ' ', html.split('<main', 1)[1].split('</main>')[0]))


def neutral(html):
    seen = text(html)
    return 'ei voi nyt näyttää' in seen and 'ei ole ilmoitusta' not in seen and 'on ilmoitus' not in seen and ' mg' not in seen


def all_pilot_vnrs(replace=None, by=None):
    return [by if v == replace else v for m in PILOT for v in m['vnrs']]


def test_the_full_build_lists_every_entry(tmp_path, monkeypatch):
    pages = run(tmp_path, monkeypatch)
    assert len(pages) == len(PILOT)
    for html in pages.values():
        assert 'on ilmoitus' in text(html) and 'ei voitu tunnistaa' not in text(html)


def test_a_medicine_with_no_notice_is_absent_when_every_notice_is_identified(tmp_path, monkeypatch):
    pages = run(tmp_path, monkeypatch, vnrs=[v for v in all_pilot_vnrs() if v != RYBELSUS])
    assert 'ei ole ilmoitusta lääkkeestä Rybelsus' in text(pages['rybelsus'])


@pytest.mark.parametrize('new_vnr,extra', [
    ('888887', [package('888887', 'no-such-product')]),   # a new record whose product is not resolved
    ('888887', []),                                       # a changed VNR that the register does not have
])
@pytest.mark.parametrize('old_record_stays', [True, False])
def test_a_new_or_changed_vnr_never_makes_a_false_absence(tmp_path, monkeypatch, new_vnr, extra, old_record_stays):
    pages = run(tmp_path, monkeypatch, vnrs=all_pilot_vnrs(RYBELSUS, new_vnr), extra=extra, drop=() if old_record_stays else (RYBELSUS,))
    assert neutral(pages['rybelsus'])
    for slug, html in pages.items():
        assert 'ei ole ilmoitusta' not in text(html), slug
        if slug != 'rybelsus':  # still listed, but with no count: the unidentified package could be one of theirs
            assert 'ei voitu tunnistaa' in text(html) and not re.search(r'\d+ pakkaus', text(html)) and 'vain ne pakkaukset' not in text(html)


@pytest.mark.parametrize('extra', [
    [package(RYBELSUS, 'ryb3')],                  # the duplicate 383205 of the review: a second record, another strength
    [package('777777', 'ryb3', old=RYBELSUS)],    # the same through an old VNR
    [package(RYBELSUS, 'rybelsus', pack='90')],   # another pack
    [package(RYBELSUS, 'other')],                 # another product, last in the file, so the join takes its name
    [package(RYBELSUS, 'no-such-product')],
])
def test_conflicting_records_of_one_vnr_give_the_neutral_page(tmp_path, monkeypatch, extra):
    pages = run(tmp_path, monkeypatch, extra=extra)
    assert neutral(pages['rybelsus']), text(pages['rybelsus'])


def test_two_equal_records_are_not_a_conflict(tmp_path, monkeypatch):
    assert 'on ilmoitus' in text(run(tmp_path, monkeypatch, extra=[package(RYBELSUS, 'rybelsus')])['rybelsus'])


def test_a_page_folder_that_cannot_be_written_fails_the_build(tmp_path, monkeypatch):
    (tmp_path / 'site').mkdir()
    (tmp_path / 'site/laake').write_text('a file where the folder goes', encoding='utf-8')
    with pytest.raises(OSError):
        run(tmp_path, monkeypatch)


def test_one_page_that_cannot_be_written_fails_the_build(tmp_path, monkeypatch):
    (tmp_path / 'site' / path(PILOT[-1])).mkdir(parents=True)
    with pytest.raises(OSError):
        run(tmp_path, monkeypatch)


def test_the_build_fails_at_its_end_when_a_page_is_missing(tmp_path, monkeypatch):
    real = pilot_pages.publish_pilot

    def lose_one(site, *args):
        states = real(site, *args)
        (site / path(PILOT[2])).unlink()
        return states

    monkeypatch.setattr(pilot_pages, 'publish_pilot', lose_one)
    with pytest.raises(RuntimeError, match='laake/elvanse.html'):
        run(tmp_path, monkeypatch)
    assert (tmp_path / 'site/index.html').is_file()  # it is the last step: everything else was written


def test_the_archive_job_does_not_run_the_site_build():
    workflow = (ROOT / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    archive_job = workflow.split('\n  archive:\n', 1)[1].split('\n  deploy:\n', 1)[0]
    assert 'scripts/build.py' not in archive_job and 'pages.yml' not in archive_job
    # Its scripts import build.py as a module; none of them calls build() or the pilot.
    for name in re.findall(r'python scripts/(\w+)\.py', archive_job):
        source = (ROOT / f'scripts/{name}.py').read_text(encoding='utf-8')
        assert not re.search(r'\bbuild\.build\(|^\s*build\(\)|from build import[^\n]*\bbuild\b|pilot_pages', source, re.M), name
