import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import assets
import check_design
from pages import PAGES, footer, header, render_pages
from pilot_list import PILOT
from site_url import SITE_URL, page_url
from sitemap import sitemap_urls

ROOT = Path(__file__).resolve().parents[1]
PAGE_FILES = ['index.html', 'professionals.html', 'shortages.html', 'medicine.html', 'group.html', 'my.html', 'research.html', 'map.html', 'stress.html', 'briefing.html', 'medicines.html', 'trends.html', 'about.html']


def between(html, start, end):
    return html[html.index(start):html.index(end) + len(end)]


def test_every_page_is_built_with_the_same_header_and_footer():
    out = render_pages(749)
    assert sorted(out) == sorted(PAGE_FILES + ['404.html'])
    headers = {between(out[f], '<header', '</header>') for f in PAGE_FILES}
    footers = {between(out[f], '<footer', '</footer>') for f in PAGE_FILES}
    # The header differs only in which link is the current page.
    normal = {re.sub(r' aria-current="page"|<i class="nav-mark" aria-hidden="true"></i>', '', h) for h in headers}
    assert len(normal) == 1 and len(footers) == 1
    for f in PAGE_FILES:
        assert between(out[f], '<header', '</header>') == header(re.search(r'data-page="(\w+)"', out[f]).group(1), '').split('\n')[0]
        assert out[f].count('<footer') == 1 and out[f].count('data-lang-btn="fi"') == 1


def test_only_the_home_page_carries_the_google_site_verification_tags():
    tags = ['<meta name="google-site-verification" content="MgQu9w7egRcHPyDhEF2rZNLWJVI2sbkA2FBC5zLyvxg" />',
            '<meta name="google-site-verification" content="IlrZQvLeyxCcQi5ZSzzbfhizEsUNCefxq_XV_9GK9bk" />']
    out = render_pages(749)
    head = between(out['index.html'], '<head>', '</head>')
    for tag in tags:
        assert head.count(tag) == 1
    for f in out:
        if f != 'index.html':
            assert 'google-site-verification' not in out[f], f


def test_navigation_marks_the_current_page_and_lists_five_pages():
    out = render_pages(749)
    for key, meta in PAGES.items():
        if meta.get('own'):
            continue
        nav = between(out[meta['file']], '<nav class="nav"', '</nav>')
        assert nav.count('<a ') == 5
        current = re.findall(r'<a href="([^"]+)" aria-current="page"', nav)
        assert current == ([meta['file']] if meta['nav'] else [])
    assert 'href="about.html#what-to-do"' in out['professionals.html']


def test_each_page_has_one_h1_a_skip_link_main_and_its_own_canonical_and_csp():
    out = render_pages(749)
    for f in PAGE_FILES:
        html = out[f]
        # The medicine page draws its h1 (the package name) when the data is loaded.
        assert html.count('<h1') == (0 if f in ('medicine.html', 'group.html', 'medicines.html') else 1), f
        assert 'class="skip-link" href="#main"' in html and '<main id="main"' in html
        assert 'name="referrer" content="no-referrer"' in html
        assert "default-src 'self'" in html and 'script-src \'self\'' in html and '<script>' not in html
        if f not in ('medicine.html', 'group.html', 'medicines.html'):  # noindex: tests/test_search_visibility.py
            expected = page_url(f)
            assert f'<link rel="canonical" href="{expected}">' in html
            assert f'property="og:url" content="{expected}"' in html
        assert 'og:image:width" content="1200"' in html
    # Only the pages with a search form that sends the visitor elsewhere may submit forms.
    assert "form-action 'self'" in out['professionals.html'] and "form-action 'self'" in out['medicine.html'] and "form-action 'self'" in out['medicines.html']
    assert "form-action 'none'" in out['shortages.html'] and "form-action 'none'" in out['about.html']


def test_home_headline_carries_the_count_and_search_goes_to_the_list():
    html = render_pages(749)['professionals.html']
    assert 'Fimea’s list: 749 packages with a reported shortage now.' in html
    assert 'data-count="749"' in html
    assert 'action="shortages.html" method="get"' in html and 'name="q"' in html
    assert 'Fimea’s list: 1 package with a reported shortage now.' in render_pages(1)['professionals.html']
    # Packages expected within two weeks are named apart from the ones short now.
    html = render_pages(714, soon=43)['professionals.html']
    assert '>Fimea’s list: 714 packages with a reported shortage now, 43 more expected to start within 2 weeks.</h1>' in html and 'data-soon="43"' in html
    assert html.index('id="hero-label"') < html.index('id="hero-answer"')
    assert 'Our reading of Fimea’s register, not a stock check.' in html


def test_home_top_keeps_headline_strip_search_and_one_closed_dropdown_for_the_rest():
    html = render_pages(714, {'substitute': 539, 'no_alternative': 61, 'nogroup': 117, 'vet': 39}, None, 42)['professionals.html']
    top = html[:html.index('id="triage"')]
    # One dropdown at the top, closed, with the explanations of the numbers; the safety sentences stand in front of it.
    assert top.count('<details') == 1 and '<details class="pro-notes home-notes">' in top
    box = top[top.index('<details'):top.index('</details>')]
    assert 'data-i18n="homeNotes">How to read these numbers</summary>' in box
    assert 'including any that start after 2 weeks' in box
    for caveat in ('for 539, the check found another package', 'Substitution groups are for human medicines.', '“On the market” is not a pharmacy stock check.', 'href="about.html#impact"'):
        assert caveat in box, caveat
    outside = top.replace(box, '')
    for shown in ('Our reading of Fimea’s register, not a stock check.', 'A listing does not tell you whether a medicine is available at your pharmacy.', 'Search by medicine, active substance, ATC, company or VNR.'):
        assert shown in outside and shown not in box, shown
    assert 'id="hero-answer"' not in outside
    assert html.count('home-notes') == 1  # the old notes box under the triage list is merged in
    # Date line is one paragraph with the file date and the check date.
    assert outside.count('id="hero-fresh"') == 1 and '<span id="hero-file"></span><span id="hero-checked"></span>' in outside


def test_404_page_uses_absolute_paths():
    html = render_pages(749)['404.html']
    assert re.search(r'href="/assets/style\.[0-9a-f]{10}\.css"', html) and re.search(r'src="/assets/lib\.[0-9a-f]{10}\.js"', html)
    assert 'href="/shortages.html"' in html
    assert 'rel="canonical"' not in html


def test_sitemap_lists_the_indexable_pages():
    root = ET.parse(ROOT / 'site/sitemap.xml').getroot()
    urls = [e.text for e in root.iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
    assert urls == sitemap_urls(PILOT)  # the committed file is the generated one for a build with no withheld page (tests/test_medicine_list.py)
    assert urls[:8] == [SITE_URL + n for n in ('', 'shortages', 'trends', 'critical', 'critical-methods', 'professionals', 'data', 'about')]


def test_every_script_and_style_a_page_loads_exists():
    out = render_pages(749)
    for f in PAGE_FILES:
        for ref in re.findall(r'(?:src|href)="([^"/:#?]+\.(?:js|css|woff2|svg|png))"', out[f]):
            assert (ROOT / 'site' / ref).exists(), (f, ref)
        # Scripts, style sheets and fonts are addressed in assets/, which the build writes (assets.py).
        for ref in re.findall(r'(?:src|href)="(assets/[^"]+)"', out[f]):
            assert ref in {assets.address(name) for name in assets.sources()}, (f, ref)


def test_without_scripts_dead_controls_are_hidden_and_the_data_files_are_linked():
    out = render_pages(749)
    for f in ['shortages.html', 'medicine.html', 'medicines.html', 'trends.html']:
        html = out[f]
        assert 'needs-js' in html
        noscript = between(html, '<noscript>', '</noscript>')
        assert 'shortages.csv' in noscript and 'data.json' in noscript and 'fimea.fi' in noscript
    assert 'class="wrap finder needs-js"' in out['shortages.html'] and 'class="wrap results needs-js"' in out['shortages.html']
    assert 'class="wrap needs-js" id="medicine"' in out['medicine.html'] and 'class="wrap needs-js" id="medicines"' in out['medicines.html']
    assert 'class="lang needs-js"' in out['professionals.html']
    # The home search is a plain form, so it still works without scripts.
    assert 'action="shortages.html" method="get"' in out['professionals.html'] and 'class="bigsearch pro-search"' in out['professionals.html']
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    assert 'html:not(.js) .needs-js{display:none}' in css and '[hidden]{display:none!important}' in css


def test_pros_page_lists_the_forms_after_its_numbers_and_about_leads_with_the_answer():
    out = render_pages(749)
    home = out['professionals.html']
    # The search, the numbers, the newest packages and the week come first; the forms follow (the wide layout puts them at the side).
    assert home.index('id="q"') < home.index('id="strip"') < home.index('id="triage"') < home.index('id="newest"') < home.index('id="facts"') < home.index('id="shelf"')
    about = out['about.html']
    assert about.index('data-i18n="aboutIntro"') < about.index('class="toc"') < about.index('id="what-to-do"')
    assert 'id="what-is"' not in about and about.count('<li><a href="#') == 11
    assert about.index('id="substitution"') < about.index('id="impact"') < about.index('id="how"')


def test_pages_load_only_small_data_files():
    root = ROOT / 'site'
    for name in ['home.js', 'trends.js', 'about.js']:
        text = (root / name).read_text(encoding='utf-8')
        assert 'data.json' not in text and 'current.json' not in text, name
    assert 'data.json' not in (root / 'medicine.js').read_text(encoding='utf-8')
    assert "p/${vnr.slice(-2)}.json" in (root / 'medicine.js').read_text(encoding='utf-8')


def test_every_face_of_the_site_font_family_declares_the_same_weight_range():
    """Faces of one family with different font-weight ranges are not combined by unicode-range:
    the browser picks one of them for a weight, and every character it does not cover falls back to Arial.
    The digits face once had 100 900 against the letters' 200 800, and all letters rendered in Arial."""
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    html = render_pages(749)['professionals.html']
    for family in ('Figtree', 'Literata'):
        faces = re.findall(r"@font-face\{font-family:'" + family + r"';([^}]*)\}", css)
        assert len(faces) == 2, family
        assert {re.search(r'font-weight:([\d ]+);', f).group(1) for f in faces} == {'400 700'}
        assert all('font-display:swap' in f for f in faces)
        # Latin and latin-ext, so that every Finnish and Nordic letter has a face.
        ranges = [re.search(r'unicode-range:([^;}]+)', f).group(1) for f in faces]
        assert 'U+0000-00FF' in ranges[0] and 'U+0100-02BA' in ranges[1]
        assert (ROOT / f'site/fonts/OFL-{family}.txt').is_file()
    # Self-hosted only. The published style sheet names each font by the hash of its content, and the preload names the same file.
    addresses = re.findall(r"url\('([^']+)'\)", css)
    assert len(addresses) == 4
    assert all((ROOT / 'site' / re.fullmatch(r'(fonts/[\w-]+\.woff2)', a)[1]).is_file() for a in addresses)
    published = re.findall(r"url\('([^']+)'\)", assets.content('style.css').decode('utf-8'))
    assert published == [assets.hashed_name(a) for a in addresses]
    for address in (a for a in addresses if '-latin.woff2' in a):
        assert f'<link rel="preload" href="{assets.address(address)}" as="font" type="font/woff2" crossorigin>' in html
    assert 'fonts.googleapis' not in html + css and 'fonts.gstatic' not in html + css


def test_tab_bar_markup_has_five_solid_icon_tabs_and_one_current_page():
    out = render_pages(749)
    nav = between(out['shortages.html'], '<nav class="nav"', '</nav>')
    tabs = re.findall(r'<a href="([^"]+)"( aria-current="page")?>(?:<i class="nav-mark" aria-hidden="true"></i>)?(<svg.*?</svg>)<span data-i18n="(\w+)">([^<]+)</span></a>', nav)
    assert [t[0] for t in tabs] == ['index.html', 'shortages.html', 'trends.html', 'critical.html', 'about.html']
    assert [t[3] for t in tabs] == ['navHome', 'navShortages', 'navTrends', 'navEuList', 'navAbout']
    assert tabs[3][4] == 'EU critical medicines'
    assert '<a href="critical.html" data-i18n="navEuList">EU critical medicines</a>' in out['shortages.html']
    assert [t[1] for t in tabs] == ['', ' aria-current="page"', '', '', '']
    for _, _, svg, _, _ in tabs:
        assert 'class="uicon ic-b"' in svg and 'aria-hidden="true"' in svg and 'focusable="false"' in svg
    assert 'aria-label="Main menu"' in nav


def test_home_eu_link_keeps_its_description_in_both_languages():
    home = render_pages(749)['index.html']
    link = home.split('<a class="pt-go" href="critical.html">', 1)[1].split('</a>', 1)[0]
    assert '<strong data-i18n="navEuList">EU critical medicines</strong>' in link
    assert '<span data-i18n="ptGoEuText">Medicines the EU lists as critical, and which of them are on Fimea’s list.</span>' in link
    js = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    assert 'ptGoEuText: "EU:n kriittisiksi luokittelemat lääkkeet ja ne niistä, jotka ovat Fimean listalla."' in js


def test_finnish_shortages_tab_can_wrap_at_a_soft_hyphen():
    i18n = (ROOT / 'site' / 'i18n.js').read_text(encoding='utf-8')
    assert 'navShortages: "Saatavuus' + chr(92) + 'u00adhäiriöt"' in i18n
    assert i18n.count('navShortages:') == 2


def test_tab_bar_blends_in_clears_content_and_respects_motion_and_safe_area():
    css = (ROOT / 'site' / 'style.css').read_text(encoding='utf-8')
    nav = re.search(r'\n\.nav\{([^}]*)\}', css).group(1)
    assert 'position:fixed' in nav and 'left:0;right:0;bottom:0' in nav
    # The bar blends in: the same surface and rule as the header.
    header = re.search(r'\n\.site-header\{([^}]*)\}', css).group(1)
    assert 'background:var(--paper)' in nav and 'background:var(--paper)' in header and 'border-top:1px solid var(--line)' in nav
    assert 'env(safe-area-inset-bottom)' in nav
    assert 'box-shadow' not in nav and 'border-radius' not in nav and 'var(--ink)' not in nav
    assert re.search(r'--nav-h:68px', css) and re.search(r'body\{[^}]*padding-bottom:calc\(var\(--nav-h\) \+ env\(safe-area-inset-bottom\)\)', css)
    assert re.search(r'\.nav a\{[^}]*min-height:var\(--nav-h\)', css)
    assert re.search(r'\.nav a\[aria-current="page"\]\{[^}]*color:var\(--green-ink\);font-weight:700', css)
    assert '.nav a:focus-visible{' in css
    assert re.search(r'@media \(min-width:720px\)\{\s*:root\{--nav-h:0px\}\s*body\{padding-bottom:0\}', css)
    assert re.search(r'prefers-reduced-motion:reduce\)\{\*,\*::before,\*::after\{animation:none!important', css)


def test_home_is_the_patient_page_and_the_old_home_is_the_professional_page():
    out = render_pages(749, {'substitute': 5, 'no_alternative': 1, 'nogroup': 1, 'vet': 1}, None, 3, '2026-11-24')
    home, pros = out['index.html'], out['professionals.html']
    assert 'data-page="index"' in home and 'src="assets/patient.' in home and 'data-page="professionals"' in pros and 'src="assets/home.' in pros
    # First screen: the question, the search and the hint, then a status line, the week facts and three shortcuts, then the one closed dropdown; no strip, triage or charts.
    main = home[home.index('<main'):home.index('</main>')]
    assert main.index('data-i18n="ptQuestion"') < main.index('role="search"') < main.index('data-i18n="ptHint"') < main.index('<details')
    assert main.count('<details') == 1 and '<details class="eu-fold eu-notes pt-info">' in main and '<details open' not in main
    for gone in ('class="strip"', 'id="triage"', 'id="hero-line"', 'id="facts"', 'id="shelf"'):
        assert gone not in main
    assert main.index('id="pt-results"') < main.index('id="pt-extra"') < main.index('<details')
    assert main.count('class="pt-go"') == 4 and all(f'href="{h}"' in main for h in ('shortages.html', 'critical.html', 'trends.html', 'my.html'))
    assert 'eu-hero-art' not in main[:main.index('<details')]
    # The dropdown links to the professional page and the About page; the footer links to the professional page on every page.
    box = main[main.index('<details'):]
    assert 'href="professionals.html"' in box and 'href="about.html"' in box and 'data-i18n="ptInfoStock"' in box
    for html in out.values():
        assert 'href="professionals.html" data-i18n="footerPros"' in html or 'href="/professionals.html" data-i18n="footerPros"' in html
    # The tab bar is unchanged: five tabs, no sixth, and the professional page is not one of them.
    for html in (home, pros):
        assert len(re.findall(r'<a href="[^"]+">?', between(html, '<nav class="nav"', '</nav>'))) == 5
        assert 'professionals.html' not in between(html, '<nav class="nav"', '</nav>')
    assert 'aria-current="page"' in between(home, '<nav class="nav"', '</nav>') and 'aria-current' not in between(pros, '<nav class="nav"', '</nav>')
    # The old home keeps its numbers.
    assert 'id="hero-line"' in pros and 'class="strip"' in pros and 'id="triage"' in pros


def test_patient_search_works_without_scripts_by_going_to_the_list():
    html = render_pages(749)['index.html']
    assert 'action="shortages.html" method="get"' in html and 'name="q"' in html


def test_tab_mark_is_one_element_in_the_current_tab_only():
    out = render_pages(749)
    for key, meta in PAGES.items():
        if meta.get('own') or not meta['nav']:
            continue
        nav = between(out[meta['file']], '<nav class="nav"', '</nav>')
        assert nav.count('class="nav-mark"') == 1
        assert re.search(r'aria-current="page"><i class="nav-mark" aria-hidden="true"></i><svg', nav)

def test_tab_mark_fades_in_by_css_only_below_720px_and_never_takes_pointer_input():
    css = (ROOT / 'site' / 'style.css').read_text(encoding='utf-8')
    block = re.search(r'@media \(max-width:719px\) and \(prefers-reduced-motion:no-preference\)\{(.*?)\n\}', css, re.S).group(1)
    # Entrance is inside the no-preference media query, so reduced motion gets none.
    assert '.nav a[aria-current="page"] .nav-mark{animation:tab-mark .2s ease-out both}' in block
    assert re.search(r'@keyframes tab-mark\{from\{opacity:0;transform:scale\(\.6\)\}to\{opacity:1;transform:none\}\}', css)
    assert css.count('tab-mark') == 2 and 'animation:tab-mark' not in css.replace(block, '')
    assert re.search(r'\.nav-mark\{pointer-events:none;', css)
    # The entrance waits while the page is hidden for i18n, and plays once the class is removed; without JavaScript the class never exists.
    assert 'html.i18n-pending .nav a[aria-current="page"] .nav-mark{animation:none}' in block
    assert block.index('animation:tab-mark') < block.index('html.i18n-pending')
    assert 'html.i18n-pending body{' in css
    assert re.search(r'@media \(min-width:720px\)\{[^@]*\.nav-mark\{display:none\}', css, re.S)


def test_no_page_script_or_stored_state_for_the_tab_mark():
    css = (ROOT / 'site' / 'style.css').read_text(encoding='utf-8')
    assert 'view-transition' not in css and '--sr-steps' not in css and 'sr-slide' not in css
    assert not (ROOT / 'site' / 'tabbar.js').exists()
    out = render_pages(749)
    for meta in PAGES.values():
        if meta['file'] not in out:
            continue
        assert 'tabbar.js' not in out[meta['file']] and 'referrerpolicy' not in out[meta['file']]


NEW_KEYS = ['ptStatusLabel', 'ptGoShortagesText', 'ptGoEuText', 'ptGoTrendsText', 'ptGoMy', 'ptGoMyText']
BANNED = ['available', 'availability', 'in stock', 'out of stock', 'supply', 'supplied', 'shortage-free', 'safe', 'substitute']


def new_strings():
    i18n = (ROOT / 'site' / 'i18n.js').read_text(encoding='utf-8')
    en_part, fi_part = i18n.split('\n  fi: {', 1)
    out = {'en': [], 'fi': []}
    for lang, part in (('en', en_part), ('fi', fi_part)):
        for key in NEW_KEYS:
            m = re.search(rf'^    {key}: "([^"]+)",$', part, re.M)
            assert m, (lang, key)
            out[lang].append(m.group(1))
    return out


def banned_words_in(text):
    """The banned words that appear in `text` as whole words, in any case."""
    return [word for word in BANNED if re.search(rf'\b{re.escape(word)}\b', text, re.I)]


def test_new_home_strings_have_no_banned_words_in_english_or_finnish():
    strings = new_strings()
    html = render_pages(749)['index.html']
    extra = html[html.index('id="pt-extra"'):html.index('<details')]
    en_template = re.findall(r'data-i18n="(?:ptStatusLabel|ptGo\w+)">([^<]+)<', extra)
    assert len(en_template) == 6 and en_template == strings['en']
    for text in strings['en'] + en_template:
        assert banned_words_in(text) == [], (banned_words_in(text), text)
    # The Finnish draft text must not promise stock or pharmacy supply either.
    for text in strings['fi']:
        for word in ('saatavilla', 'varastossa', 'turvallinen', 'korvaava', 'apteekissa'):
            assert word not in text.lower(), (word, text)
    assert all(strings['fi'])


def test_the_banned_word_guard_fails_on_a_sentence_with_available():
    assert banned_words_in('The medicine is available at your pharmacy.') == ['available']
    assert banned_words_in('Medicines that are not in stock.') == ['in stock']
    assert banned_words_in('Fimea lists this package with its dates.') == []


def test_static_home_carries_no_status_count_and_no_digits_in_the_card():
    html = render_pages(736, None, None, 36, '2026-11-30')['index.html']
    assert '<p class="pt-count" id="pt-count"></p>' in html
    extra = html[html.index('id="pt-extra"'):html.index('<details')]
    assert 'reported shortage now' not in html and 'expected to start' not in html and 'data-count' not in extra
    # The card and the shortcuts have no digits in their text, so no build number can appear before JavaScript fills the card.
    assert re.search(r'\d', re.sub(r'<[^>]+>', '', extra)) is None
    # The card starts hidden, so no empty box shows while the data loads, without JavaScript, or when summary.json fails.
    assert '<section class="pt-status" id="pt-status" aria-labelledby="pt-status-title" hidden>' in extra and 'noscript' not in extra


def test_home_extras_are_not_hidden_on_phones_and_a_search_is_the_only_thing_that_hides_them():
    css = (ROOT / 'site' / 'style.css').read_text(encoding='utf-8')
    # Only a search hides the status card and the shortcuts (.pt-searching); no media query may hide them at any width.
    assert css.count('.pt-searching .pt-extra{display:none}') == 1
    rest = css.replace('.pt-searching .pt-extra{display:none}', '')
    assert re.findall(r'\.pt-extra\{display:none\}|\.pt-paths\{display:none\}', rest) == []


def test_phone_home_puts_the_extras_right_under_the_search_with_no_spacer():
    css = (ROOT / 'site' / 'style.css').read_text(encoding='utf-8')
    # No min-height on the first block, so no empty area sits between the search and the status text.
    first = re.findall(r'\.pt-first\{[^}]*\}', css)
    assert first and all('min-height' not in rule for rule in first)
    # No width hides a part of the home page: only the hidden attribute and a search do.
    hidden = [sel.strip() for sel in re.findall(r'([^{}\n]*\.pt[^{}\n]*)\{display:none\}', css)]
    assert all(sel.endswith('[hidden]') or sel in ('.pt-searching .pt-extra', '.pt-results:empty', '.pt-fresh span:empty') for sel in hidden), hidden


def test_home_has_no_decoration_and_a_labelled_search_field():
    html = render_pages(749)['index.html']
    main = html[html.index('<main'):html.index('</main>')]
    # No picture, icon, gradient art or visually hidden field label (docs/DESIGN.md).
    assert '<svg' not in main and 'pt-art' not in main
    assert '<label for="q" data-i18n="ptLabel">Medicine name</label>' in main


def test_home_styles_break_no_design_rule():
    css = (ROOT / 'site' / 'style.css').read_text(encoding='utf-8')
    found = [(line, selector, rule) for line, selector, rule, _ in check_design.violations(css) if '.pt' in selector or 'data-page="index"' in selector]
    assert found == []
    # The older shared styles that the home page uses are taken back on the page.
    # .pt-dates is also used by the static laake/ pages: their rules stay, and the home page's own rules are scoped under .pt.
    assert '.pt-dates{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--s3);align-items:start;padding:var(--s2) 0}' in css
    assert '.pt .pt-dates{gap:var(--s4);padding:0}' in css
    for selector in ('.pt .state{', '.pt .pt-info{', '.pt-search .searchrow input{', 'html[data-page="index"] .stale,html[data-page="index"] .noscript{background:var(--surface)'):
        assert selector in css, selector



def test_layouts_keep_labels_on_one_line_and_leave_no_empty_panel():
    css = (ROOT / 'site' / 'style.css').read_text(encoding='utf-8')
    # The shortage list is a table only where the label and the longest word fit their columns.
    assert '@media (min-width:1200px){' in css and '@media (max-width:1199px){' in css
    assert '[data-page="medicine"] .alt-state .st.short{white-space:nowrap}' in css
    # The upcoming label ends in a date and is a full sentence: it must be able to wrap, or the table leaves its panel at 1100 px.
    assert not re.search(r'\.alt-state \.st(\.soon)?\{white-space:nowrap', css)
    # A long name in the earliest-starts table wraps instead of widening a 320 px page.
    assert '.tr-table a{overflow-wrap:break-word}' in css and '.tr-table td{overflow-wrap:anywhere}' in css
    # A phone search hides the count of critical packages, and the panel with it when nothing else is in it.
    assert 'html[data-searching][data-page="shortages"] .list-panel:not(:has(>:not([hidden],.crit-callout))){display:none}' in css
    # The list page has one side margin, not one on each nested column.
    assert 'html[data-page="shortages"] .list-layout>.wrap{width:auto;margin-inline:0}' in css
