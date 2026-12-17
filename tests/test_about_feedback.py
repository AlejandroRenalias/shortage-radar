import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import critical
from critical_pages import render_critical
from pages import render_pages

ROOT = Path(__file__).resolve().parents[1]
LINK = 'href="about.html#feedback" data-i18n="footerFeedback">About and feedback</a>'
ISSUE = 'https://github.com/AlejandroRenalias/shortage-radar/issues/new?template=data-problem.yml'


def critical_pages():
    data = {'eu': critical.load_eu_list(), 'rows': [], 'counts': critical.counts([]), 'history': {}, 'archive_start': '2026-09-15', 'snapshot_date': '2026-11-23', 'source_metadata': {}}
    return render_critical(data)


def test_the_footer_links_to_about_and_feedback_on_every_page_type():
    out = render_pages(749)
    out.update(critical_pages())
    assert {'index.html', 'shortages.html', 'medicine.html', 'medicines.html', 'trends.html', 'about.html', '404.html', 'critical.html', 'critical-methods.html'} <= set(out)
    for name, html in out.items():
        footer = html[html.index('<footer'):html.index('</footer>')]
        # The 404 page is served from any depth, so its links start at the site root.
        link = LINK.replace('href="about.html', 'href="/about.html') if name == '404.html' else LINK
        assert footer.count(link) == 1, name


def test_the_about_page_has_the_short_text_in_both_languages_and_the_feedback_link():
    about = render_pages(749)['about.html']
    assert about.index('id="about-site"') < about.index('id="what-to-do"') and about.count('<details class="fold">') == 2
    # The limits are read without opening anything.
    assert '<h3 data-i18n="aboutLimTitle">Limits</h3>' in about
    assert f'href="{ISSUE}"' in about and 'id="feedback"' in about and 'mailto:' not in about
    js = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    keys = set(re.findall(r'data-i18n="((?:about(?:Short|Purpose|Indep|Not|Src|Shows|Lim)|feedback|footerFeedback)\w*)"', about + render_pages(749)['professionals.html']))
    assert len(keys) >= 33
    for key in keys:
        assert len(re.findall(rf'^    {key}: ', js, re.M)) == 2, key   # once in English and once in Finnish


def test_the_issue_template_asks_for_page_link_problem_and_source_and_no_email():
    text = (ROOT / '.github/ISSUE_TEMPLATE/data-problem.yml').read_text(encoding='utf-8')
    for label in ('Page link', 'What is wrong', 'Source'):
        assert f'label: {label}\n' in text
    assert '@' not in text and 'mailto' not in text
    assert not (ROOT / '.github/ISSUE_TEMPLATE/error-report.yml').exists()


def test_the_about_text_makes_the_three_statements_and_no_stock_or_safety_claim():
    js = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    lines = [l for l in js.splitlines() if re.match(r'    (aboutShortTitle|aboutPurpose|aboutIndep|aboutNot\d|aboutNotTitle|aboutSrc\w*|aboutShows\w*|aboutLim\d|aboutLimTitle|feedback\w*):', l)]
    assert len(lines) == 2 * 33
    for line in lines:
        assert not re.search(r'\b(safe|safely|suitable|in stock)\b|turvallinen|sopiva', line, re.I), line
    assert 'unavailable everywhere' in js and 'not necessarily available' in js and 'not medical advice' in js


def test_the_footer_and_about_text_wrap_long_links_and_do_not_scroll_sideways():
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    assert '.foot a,.foot p{overflow-wrap:anywhere}' in css and '.about-layout .prose{overflow-wrap:anywhere}' in css


def test_both_feedback_anchors_exist_and_the_linked_template_file_exists():
    about = render_pages(749)['about.html']
    assert 'id="feedback"' in about and 'id="report"' in about   # #report is the old anchor
    template = re.search(r'issues/new\?template=([\w.-]+)', about).group(1)
    assert (ROOT / '.github/ISSUE_TEMPLATE' / template).is_file() and template == 'data-problem.yml'


def test_about_states_the_alternative_rule_and_the_ema_reuse_notice():
    about = render_pages(749)['about.html']
    js = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    for text in ('does not flag as short', 'not in the current shortage file', 'Shortage Radar matches Fimea package notices to entries on the EMA Union list'):
        assert text in js and text in about
    assert 'https://www.ema.europa.eu/en/about-us/about-website/legal-notice' in about and 'href="critical-methods.html"' in about
    assert 'ei ole saatavuushäiriötä' in js and 'ei ole nykyisessä saatavuushäiriötiedostossa' in js
    assert 'Which shortages are on the EU list' not in js and 'saatavuushäiriöt ovat EU:n' not in js


def about_strings(key):
    """The English and the Finnish text of one key."""
    js = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    en, fi = re.findall(rf'^    {key}: "(.*)",\r?$', js, re.M)
    return en, fi


def test_the_privacy_text_names_both_hosts_in_both_languages():
    about = render_pages(749)['about.html']
    en, fi = about_strings('privacyText')
    assert en in about
    assert 'shortage-radar.pages.dev, is hosted on Cloudflare Pages, and a copy is on GitHub Pages' in en
    assert 'shortage-radar.pages.dev toimii Cloudflare Pages -palvelussa' in fi and 'kopio GitHub Pages -palvelussa' in fi
    assert 'It is hosted on GitHub Pages' not in about + en and 'Sivusto on GitHub Pages' not in fi


def test_the_privacy_text_claims_only_what_the_site_code_does_and_names_the_failure_reports():
    # The Cloudflare address sends NEL and Report-To headers, so a browser can report failed requests to Cloudflare.
    about = render_pages(749)['about.html']
    en, fi = about_strings('privacyText')
    assert en in about
    assert en.startswith('The site code adds no tracking, analytics, ads or cookies. ')
    assert fi.startswith('Sivuston oma koodi ei lisää seurantaa, analytiikkaa, mainoksia tai evästeitä. ')
    assert 'On the main address, your browser may send Cloudflare technical reports about failed requests. ' in en
    assert 'Kun käytät pääosoitetta, selaimesi voi lähettää Cloudflarelle teknisiä raportteja epäonnistuneista verkkopyynnöistä. ' in fi
    for blanket in ('This site has no tracking', 'no other service'):
        assert blanket not in en + about, blanket
    for blanket in ('Sivustolla ei ole seurantaa', 'muihin palveluihin'):
        assert blanket not in fi, blanket


def test_the_privacy_text_says_that_cloudflare_counts_visits_on_the_main_address():
    # Cloudflare Pages adds the Web Analytics beacon (static.cloudflareinsights.com) to the main address; the repository has no such script.
    # What the counter does and does not use follows developers.cloudflare.com/web-analytics/ (About; Core Web Vitals, Information collected).
    about = render_pages(749)['about.html']
    en, fi = about_strings('privacyText')
    assert en in about
    assert 'On the main address, Cloudflare also adds a visit counter, Cloudflare Web Analytics. It counts visits, for example the pages viewed. ' in en
    assert 'Cloudflare states that it uses no cookies or other browser storage to count visits and collects no personal data of visitors. ' in en
    assert 'The copy on GitHub Pages has no such counter. ' in en
    assert 'Pääosoitteella Cloudflare lisää sivuille myös kävijälaskurin, Cloudflare Web Analyticsin. Se laskee käyntejä, esimerkiksi katsottuja sivuja. ' in fi
    assert 'Cloudflare ilmoittaa, ettei se käytä evästeitä eikä muuta selaimen tallennustilaa käyntien laskemiseen eikä kerää kävijöiden henkilötietoja. ' in fi
    assert 'GitHub Pagesin kopiossa ei ole tällaista laskuria. ' in fi


def test_no_source_file_loads_an_analytics_script_so_the_text_names_only_the_cloudflare_counter():
    # The counter comes from Cloudflare Pages, so the repository does not contain its script. If a file starts to load one, the privacy text must say it.
    for name, html in render_pages(749).items():
        assert 'cloudflareinsights' not in html, name
    for path in sorted((ROOT / 'site').glob('*.js')):
        assert 'cloudflareinsights' not in path.read_text(encoding='utf-8'), path.name


def test_the_limits_section_states_the_three_limits_in_both_languages():
    about = render_pages(749)['about.html']
    section = about[about.index('<section id="limits"'):about.index('<section id="downloads"')]
    assert '<details' not in section   # shown without a click
    expected = {
        'limitsUnlisted': (('do not have to be reported', 'parallel-distributed and veterinary', 'without a VNR number is not on the list'),
                           ('ei tarvitse ilmoittaa', 'Rinnakkaisjaeltujen', 'eläinlääkkeiden', 'ei ole VNR-numeroa, ei näy listalla')),
        'limitsSuspected': (('A suspected shortage, one that no company has reported, can be missing from this data', 'uncertain availability', 'not in the open data', 'this site does not have it'),
                            ('Epäilty saatavuushäiriö, josta mikään yritys ei ole ilmoittanut, voi puuttua', 'epävarma saatavuus', 'ei ole avoimessa datassa', 'ei ole tällä sivustolla')),
        'limitsEndDate': (('Fimea removes a notice', 'automatically after the estimated end date', 'does not prove that supply is back'),
                          ('Fimea poistaa ilmoituksen', 'automaattisesti arvioidun päättymispäivän jälkeen', 'ei todista, että saatavuus on palautunut')),
    }
    for key, phrases in expected.items():
        texts = about_strings(key)
        assert f'<li data-i18n="{key}">{texts[0]}</li>' in section, key
        for text, wanted in zip(texts, phrases):
            for phrase in wanted:
                assert phrase in text, (key, phrase)
    # The paragraph below the list is the same in the page and in the English copy, and does not repeat the third item.
    paragraph = about_strings('aboutLimits')[0]
    assert f'data-i18n="aboutLimits">{paragraph}</p>' in section and 'leaves the list is not proof' not in paragraph
