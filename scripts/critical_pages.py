"""Pages for "Critical medicines in Finland": the match page, the methods page and one page for every code on the EU list.

The pages are plain HTML written at build time, so they work without scripts; `site/critical.js` adds the filter and the language-dependent attributes.
Every text is in English and Finnish (the Finnish is a draft), see scripts/critical_copy.py. Facts only: no advice, no score, no forecast.
"""
import re
from html import escape
from itertools import groupby

import critical_charts as charts
from critical import ORDER, STATUS_NAMES, TYPE_NAMES, TYPES, credit, load_routes
from critical_copy import STATUS_NAMES_FI, TYPE_NAMES_FI, Raw, bi, both, day, days, num, plain, swap, swap_attr, t
from gaps import MAX_GAP_DAYS
from pages import IMPACT_NAMES, document
from site_url import page_url

E = lambda value: escape(str(value if value is not None else ''), quote=True)
FIMEA_LICENCE = 'https://fimea.fi/en/about_us/open-data'
EU_TITLE = plain('title', 0)
EMA_NOTICE = 'https://www.ema.europa.eu/en/about-us/legal-notice'
EMA_LIST = 'https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/medicine-shortages-availability-issues/availability-medicines-during-crises/union-list-critical-medicines'
# The two site labels that the explanation names: the English ones come from pages.py, the Finnish ones are the impact chips of site/i18n.js (a test keeps them equal).
IMPACT = {'substitute': (IMPACT_NAMES['substitute'], plain('impact.substitute', 1)), 'no_alternative': (IMPACT_NAMES['no_alternative'], plain('impact.no_alternative', 1))}
# Fimea's route names in Finnish for the English route glosses of the routes table (the first entry of a gloss wins).
ROUTE_FI = {}
for _entry in load_routes()['routes'].values():
    ROUTE_FI.setdefault(_entry['en'], _entry['fi'][:1].lower() + _entry['fi'][1:])
ROUTE_FI.update({'route not relevant': 'antoreitti ei oleellinen', 'on the skin or a surface': 'iholle tai pinnalle'})
FILE = {'critical': 'critical.html', 'methods': 'critical-methods.html'}
TYPE_EXPLAINED = {k: f'type.{k}' for k in TYPES}


def code_file(atc):
    return f'critical-{atc}.html'


def meta_for(file, title, description, script='critical.js', nosnippet=False):
    """`nosnippet` marks the old-data warning and the source times of the page chrome, which the script fills with statuses and dates."""
    return {'file': file, 'nav': None, 'title': title, 'description': description, 'form_action': "'none'", 'script': script, 'nosnippet': nosnippet}


def titles(en, fi, desc_en, desc_fi):
    """The page title and description in both languages, for site/critical.js (the document title is not part of the page body)."""
    return f' data-title-en="{E(en)}" data-title-fi="{E(fi)}" data-desc-en="{E(desc_en)}" data-desc-fi="{E(desc_fi)}"'


def bday(value):
    en, fi = day(value)
    return bi(E(en), E(fi))


def chip(match_type):
    return f'<span class="eu-chip eu-{match_type}">{bi(E(TYPE_NAMES.get(match_type, "Flagged by Fimea only")), E(TYPE_NAMES_FI[match_type]))}</span>'


def explained():
    return t('explained', substitute=IMPACT['substitute'], no_alternative=IMPACT['no_alternative'])


def name_cell(r):
    name = ' '.join(x for x in (r.get('name'), r.get('strength')) if x) or f"VNR {r['vnr']}"
    sub = r.get('substances') or ''
    form_en, form_fi = r.get('form_en') or r.get('form') or '', r.get('form') or r.get('form_en') or ''
    detail = both(', '.join(x for x in (sub, form_en) if x), ', '.join(x for x in (sub, form_fi) if x))
    return f'<strong>{E(name)}</strong>' + (f'<span class="note">{detail}</span>' if detail else '')


def note_text(r, index):
    """The note of a row in one language (0 English, 1 Finnish); the same rules as `note_for` in scripts/critical.py (a test keeps the English text equal to it)."""
    match_type, flag = r['match_type'], r.get('fimea_flag')
    if match_type in ('unmatched', 'flag-only'):
        return plain('note.unmatched' if match_type == 'unmatched' else 'note.flag-only', index)
    if match_type == 'ingredient-mismatch':
        parts = [plain('note.ingredient-mismatch', index, list=r['list_description'].title(), have=', '.join(r['substance_list']) or plain('note.none_given', index))]
    elif match_type == 'exact':
        parts = [plain('note.exact', index)]
    elif r.get('route_status') == 'unclear':
        parts = [plain('note.unclear', index)]
    else:
        routes = [x if index == 0 else ROUTE_FI.get(x, x) for x in r['product_routes']]
        parts = [plain('note.route-mismatch', index, product=', '.join(routes), list=r['list_route'])]
    if flag == '0':
        parts.append(plain('note.flag0.exact' if match_type == 'exact' else 'note.flag0', index))
    elif flag == '1' and match_type != 'exact':
        parts.append(plain('note.flag1', index))
    return ' '.join(parts)


def row_note(r):
    """The note of a row in both languages; the English one is the note critical.py wrote."""
    return both(r['note'], note_text(r, 1))


def routes_text(r):
    en = list(r.get('product_routes') or [])
    return both(', '.join(en) or plain('row.not_given', 0), ', '.join(ROUTE_FI.get(x, x) for x in en) or plain('row.not_given', 1))


def downloads():
    return (f'<ul class="links"><li><a href="critical.csv">{t("download.csv")}</a></li><li><a href="critical.json">{t("download.json")}</a></li>'
            f'<li><a href="critical-feed.xml">{t("download.rss")}</a></li><li><a href="critical-feed.json">{t("download.feed")}</a></li></ul>')


def credit_text(meta, source_metadata):
    """The legal source credit that ships with the downloads; it stays in English (lang="en") in both views."""
    return Raw(f'<span lang="en">{E(credit(meta, source_metadata))}</span>')


def source_block(meta, snapshot_date, source_metadata):
    return (f'<p class="note">{t("source.short")}</p>'
            f'<details class="eu-fold"><summary>{t("source.full")}</summary><p class="note">{credit_text(meta, source_metadata)}</p>'
            f'<p class="note l-fi-only">{t("source.english")}</p>'
            f'<p class="note">{t("source.snapshot", date=day(snapshot_date))}</p></details>')


def tile(number, label, sub='', small=False):
    """A key number with its short label (a pair) on the page of one code. `sub` is a short line shown under it."""
    return (f'<li class="eu-tile"><span class="eu-num{" eu-num-date" if small else ""}">{number}</span><span class="eu-tile-label">{bi(E(label[0]), E(label[1]))}</span>'
            + (f'<span class="eu-tile-sub">{sub}</span>' if sub else '') + '</li>')


def tile_more(kind, ongoing, upcoming, checked):
    """The note behind the "i" of one match box."""
    text = t(TYPE_EXPLAINED[kind])
    if kind == 'exact':
        text += t('tile.exact', checked=(plain('n.ongoing' if checked == 1 else 'n.ongoing.many', 0, n=f'{checked:,}'), ''), n=num(checked), exact=num(ongoing['exact']))
        if upcoming['exact']:
            text += t('tile.later', n=num(upcoming['exact']))
    return text


def split_text(counts_by_type):
    return ('; '.join(f'{n:,} {TYPE_NAMES[k].lower()}' for k, n in counts_by_type.items() if n),
            '; '.join(f'{n:,} {TYPE_NAMES_FI[k].lower()}' for k, n in counts_by_type.items() if n))


# ---- The list page: one section for each match type, inside it the packages grouped by the substance of the EU list.
SECTION_TYPES = TYPES + ('flag-only',)
SECTION_NAMES = dict(TYPE_NAMES, **{'flag-only': 'Flagged by Fimea only'})
SECTION_WHY = {'exact': 'note.exact', 'route-mismatch': 'type.route-mismatch', 'ingredient-mismatch': 'type.ingredient-mismatch', 'unmatched': 'type.unmatched', 'flag-only': 'note.flag-only'}
UNIT_SPACE = re.compile(r'(\d) (?=(?:mg|ml|g|mikrog|microg|µg|mmol|IU|KY|U)\b)')


def whole(text):
    """Escaped text in which a hyphenated word does not break at its hyphen."""
    return re.sub(r'[^\s]*-[^\s]*', lambda m: f'<span class="el-nw">{m.group(0)}</span>' if len(m.group(0)) <= 26 else m.group(0), E(text))


def words(en, fi):
    return whole(en) if en == fi else bi(whole(en), whole(fi))


def status_sign(r):
    """Only a row that is not ongoing carries a status label."""
    return '' if r['status'] == 'ongoing' else f' <span class="st soon">{t("status.upcoming")}</span>'


def row_facts(r):
    atc = f'<a href="{code_file(r["atc"])}">{E(r["atc"])}</a>' if r.get('atc') and r['match_type'] != 'flag-only' else E(r.get('atc') or '—')
    route = (f'<div><dt>{t("row.route")}</dt><dd>{t("row.not_known")}</dd></div>' if r['match_type'] == 'unmatched'
             else f'<div><dt>{t("row.product_route")}</dt><dd>{routes_text(r)}</dd></div><div><dt>{t("row.list_route")}</dt><dd>{E(r.get("list_route") or "—")}</dd></div>')
    substance = f'<div><dt>{t("tile.substance")}</dt><dd>{E(r["substances"])}</dd></div>' if r.get('substances') else ''
    return (f'<p>{row_note(r)}</p><dl>{substance}<div><dt>{t("row.company")}</dt><dd>{E(r.get("company", ""))}</dd></div>'
            f'<div><dt>{t("th.atc")}</dt><dd>{atc}</dd></div><div><dt>{t("row.start")}</dt><dd>{bday(r["start"])}</dd></div>{route}'
            f'<div><dt>{t("row.vnr")}</dt><dd>{E(r["vnr"])}</dd></div></dl>')


def last_date(r, key):
    """(label, date) of the last date of a row: the date of leaving the market where the package does not stay until its estimated end, else that estimate under the label `key`."""
    gone = r.get('exit')
    return (t('row.left' if gone[1] else 'row.leaves'), bday(gone[0])) if gone else (t(key), bday(r.get('end')))


def list_row(r, number, packs, search_words=''):
    """The row of one package and the row of its details, which site/critical.js keeps closed until the button opens it."""
    name = ' '.join(x for x in (r.get('name'), r.get('strength')) if x) or f"VNR {r['vnr']}"
    shown = UNIT_SPACE.sub('\\1\u00a0', name)
    text = ' '.join(str(r.get(k, '')) for k in ('vnr', 'atc', 'name', 'substances', 'company', 'list_description')).casefold()
    label = packs.get(r['vnr']) or {}
    pack_en, pack_fi = label.get('en') or r.get('pack') or '', label.get('fi') or r.get('pack') or ''
    form_en, form_fi = r.get('form_en') or r.get('form') or '', r.get('form') or r.get('form_en') or ''
    routes = list(r.get('product_routes') or [])
    route_en, route_fi = ', '.join(routes), ', '.join(ROUTE_FI.get(x, x) for x in routes)
    meta = ' · '.join(x for x in (whole(r.get('company', '')), words(form_en, form_fi) if form_en or form_fi else '', words(route_en, route_fi) if routes else '') if x)
    pack = f' <span class="el-pack">{words(pack_en, pack_fi)}</span>' if pack_en or pack_fi else ''
    detail_id, (phone_label, last) = f'eu-d-{number}', last_date(r, 'phone.end')
    button = (f'<button type="button" class="el-open needs-js" aria-expanded="false" aria-controls="{detail_id}"'
              f'{swap_attr("aria-label", "row.open", medicine=name, company=r.get("company", ""))}></button>')
    return (f'<tr class="el-row" data-type="{E(r["match_type"])}" data-status="{r["status"]}" data-text="{E(text)}" data-fi="{E(search_words)}">'
            f'<td class="el-med"><p class="el-line"><span class="el-name">{whole(shown)}</span>{pack}{status_sign(r)}</p><p class="el-meta">{meta}</p>'
            f'<p class="el-dates"><span>{t("phone.start")} <b>{bday(r["start"])}</b></span> <span>{phone_label} <b>{last}</b></span></p></td>'
            f'<td class="el-date">{bday(r["start"])}</td><td class="el-date">{f"{phone_label} " if r.get("exit") else ""}{last}</td><td class="el-more">{button}</td></tr>'
            f'<tr class="el-detail" id="{detail_id}"><td colspan="4">{row_facts(r)}</td></tr>')


def substance_head(code, rows, eu_rows):
    """The heading of a group: the substance as the EU list names it, its ATC code, and the substance names of the products when they differ."""
    names = sorted({r.get('substances', '') for r in rows if r.get('substances')})
    if code in eu_rows:
        label = eu_rows[code]['description'].title()
        head = f'<span class="el-sub">{whole(label)}</span> <a class="el-code" href="{code_file(code)}">{E(code)}</a>'
        names = [x for x in names if x.casefold() != label.casefold()]
    elif code:
        head = f'<span class="el-sub">{whole(names[0] if names else code)}</span> <span class="el-code">{E(code)}</span>'
        names = names[1:]
    else:
        return f'<span class="el-sub">{t("group.unknown")}</span>'
    return head + (f' <span class="el-salt">{whole("; ".join(names))}</span>' if names else '')


def list_sections(rows, eu_rows, packs, search_words):
    ordered = sorted(rows, key=lambda r: (ORDER[r['match_type']], r.get('atc') or '', r.get('name') or '', r.get('strength') or '', r['vnr']))
    parts = {k: [r for r in ordered if r['match_type'] == k] for k in SECTION_TYPES}
    name = lambda k: bi(E(SECTION_NAMES[k]), E(TYPE_NAMES_FI[k]))
    out, number = [], 0
    for kind, part in parts.items():
        if not part:
            continue
        links = ''.join(f'<a class="el-jump needs-js" href="#s-{other}" data-type="{other}">{name(other)} (<span class="el-n">{len(rest):,}</span>)</a>'
                        for other, rest in parts.items() if other != kind and rest)
        bodies = ''
        for code, group in groupby(part, key=lambda r: r.get('atc') or ''):
            group, items = list(group), ''
            for r in group:
                number += 1
                items += list_row(r, number, packs, search_words.get(r['vnr']) or '')
            bodies += f'<tbody><tr class="el-group"><th colspan="4" scope="colgroup">{substance_head(code, group, eu_rows)}</th></tr>{items}</tbody>'
        key = 'n.packages' if len(part) == 1 else 'n.packages.many'
        out.append(f'<section class="el-section" id="s-{kind}" data-type="{kind}" aria-labelledby="h-{kind}">'
                   f'<div class="el-section-head"><h3 id="h-{kind}">{name(kind)} <span class="el-total">{t(key, n=num(len(part)))}</span></h3>{links}'
                   f'<p>{t(SECTION_WHY[kind])} {t("section.unless")}</p></div>'
                   f'<table class="el-table"><colgroup><col><col class="el-w-date"><col class="el-w-date"><col class="el-w-more"></colgroup><thead><tr><th scope="col">{t("th.medicine")} <span class="el-range" aria-hidden="true"></span></th>'
                   f'<th scope="col">{t("row.start")}</th><th scope="col">{t("th.end")}</th><th scope="col"><span class="sr-only">{t("row.details")}</span></th></tr></thead>{bodies}</table></section>')
    return ''.join(out)


def summary_sentence(ongoing, upcoming):
    """The counts of the packages on the list today, in one sentence; each number leads to its explanation."""
    total, later = sum(ongoing[k] for k in TYPES), sum(upcoming[k] for k in TYPES)
    kinds = ', '.join(f'<a class="el-num" href="#m-{k}"><b>{ongoing[k]:,}</b> {bi(E(TYPE_NAMES[k].lower()), E(TYPE_NAMES_FI[k].lower()))}</a>' for k in TYPES)
    more = f' {t("summary.later", n=num(later))}' if later else ''
    return f'<p>{t("summary.one" if total == 1 else "summary.many", n=num(total))} {kinds}.{more}</p>'


def critical_page(data):
    meta, rows, counts = data['eu']['meta'], data['rows'], data['counts']
    ongoing, upcoming = counts['ongoing'], counts['upcoming']
    checked_ongoing, checked_upcoming = sum(ongoing[k] for k in TYPES), sum(upcoming[k] for k in TYPES)
    flag = counts['disagree']
    flag_only = ongoing['flag-only'] + upcoming['flag-only']
    flag_pkg = (plain('n.ongoing.gen' if flag == 1 else 'n.ongoing.gen.many', 0, n=f'{flag:,}'), plain('n.ongoing.gen', 1, n=num(flag)[1]))
    more = (plain('flag.more', 0, n=f'{flag_only:,}'), plain('flag.more', 1, n=num(flag_only)[1])) if flag_only else ''
    flag_line = '<p>' + t('flag', pkg=flag_pkg, more=more) + '</p>'
    if checked_upcoming:
        pkg = (plain('n.checked' if checked_upcoming == 1 else 'n.checked.many', 0, n=f'{checked_upcoming:,}'), plain('n.checked', 1, n=num(checked_upcoming)[1]))
        later_line = '<p>' + t('later.some', pkg=pkg, has=('has' if checked_upcoming == 1 else 'have', ''), split=split_text(upcoming)) + '</p>'
    else:
        later_line = '<p>' + t('later.none') + '</p>'
    explain = ''.join(f'<div id="m-{k}" tabindex="-1"><dt>{bi(E(TYPE_NAMES[k]), E(TYPE_NAMES_FI[k]))}: <span class="el-box">{ongoing[k]:,}</span></dt>'
                      f'<dd>{tile_more(k, ongoing, upcoming, checked_ongoing)}</dd></div>' for k in TYPES)
    notes = (f'<details class="el-info" id="eu-info"><summary><span class="el-wide">{t("info.long")}</span><span class="el-narrow">{t("info.short")}</span></summary><div class="el-info-body">'
             f'<h2>{t("counts.title")}</h2><dl class="el-explain">{explain}</dl>'
             f'<p>{explained()}</p><p class="note">{t("list.version", version=meta["version"])}</p>'
             f'<p>{t("notes.advice")}</p>'
             f'{later_line}{flag_line}'
             f'<p>{t("notes.end")}</p>'
             f'<p>{t("notes.data", iso=data["snapshot_date"], date=day(data["snapshot_date"]))}</p>'
             f'{source_block(meta, data["snapshot_date"], data["source_metadata"])}'
             f'<p class="note">{t("notes.links", methods=FILE["methods"])}</p></div></details>')
    sections = list_sections(rows, data['eu']['rows'], data.get('packs') or {}, data.get('substance_fi') or {}) or f'<p class="el-empty">{t("empty.list")}</p>'
    codes = ''.join(
        f'<li><a href="{code_file(a)}"><span class="eu-code">{E(a)}</span> {E(row["description"].title())}</a>'
        + (f' <span class="note" data-nosnippet>{t("codes.archive", n=num(data["history"][a]["count"]))}</span>' if a in data['history'] else '') + '</li>'
        for a, row in sorted(data['eu']['rows'].items()))
    radio = lambda group, value, label: f'<label><input type="radio" name="{group}" value="{value}"{" checked" if not value else ""}><span>{label}</span></label>'
    match_radios = radio('eu-type', '', t('filter.all')) + ''.join(radio('eu-type', k, bi(E(TYPE_NAMES[k]), E(TYPE_NAMES_FI[k]))) for k in TYPES)
    status_radios = radio('eu-status', '', t('filter.status.all')) + radio('eu-status', 'ongoing', t('status.ongoing')) + radio('eu-status', 'upcoming', t('status.upcoming'))
    chart = charts.group_bars(rows)
    chart_fold = f'<div data-nosnippet><details class="el-chart" id="eu-charts-fold" open><summary><h2>{t("charts.fold")}</h2></summary>{chart}{charts.route_line(rows)}</details></div>' if chart else ''
    body = f"""<div class="el wrap"{titles(f'{EU_TITLE} | {plain("site", 0)}', f'{plain("title", 1)} | {plain("site", 1)}', plain('meta.list', 0), plain('meta.list', 1))}>
<div class="el-head"><div><h1>{t('page.name')}</h1>
<p class="el-lead">{t('lead.list')}</p>
<p class="el-safety">{t('safety.head')}</p></div>
<div class="el-summary" data-nosnippet>{summary_sentence(ongoing, upcoming)}{notes}</div></div>
<div class="el-cols">
<form class="el-filter needs-js" id="eu-filter" autocomplete="off" role="search" novalidate>
<label class="el-label" for="eu-q">{t('filter.search')}</label>
<div class="el-search"><input id="eu-q" type="search" autocomplete="off" maxlength="100" aria-describedby="eu-hint"{swap_attr('placeholder', 'filter.placeholder.short')}><button type="button" class="btn-quiet" id="eu-more-filters" aria-expanded="false" aria-controls="eu-choices">{t('filter.button')}</button></div>
<p class="el-hint" id="eu-hint">{t('filter.placeholder')}</p>
<div class="el-choices" id="eu-choices" data-nosnippet><fieldset id="eu-type"><legend>{t('filter.match')}</legend>{match_radios}</fieldset>
<fieldset id="eu-status"><legend>{t('filter.status')}</legend>{status_radios}</fieldset></div>
</form>
<section class="el-list" data-nosnippet aria-labelledby="eu-table-title"><h2 id="eu-table-title" class="sr-only" tabindex="-1">{t('table.title')}</h2>
<p class="el-shown needs-js" id="eu-shown" role="status" aria-live="polite"></p>
<div id="eu-results">{sections}</div>
<nav class="eu-pager el-pager needs-js" id="eu-pager"{swap_attr('aria-label', 'pager.label')} hidden></nav></section></div>
{chart_fold}
<section class="el-download" aria-labelledby="eu-dl-title"><h2 id="eu-dl-title">{t('download.title')}</h2>{downloads()}
<details class="el-codes"><summary>{t('codes.fold', n=len(data['eu']['rows']))}</summary><ul class="eu-codes">{codes}</ul></details></section></div>"""
    return document('critical', body, meta=meta_for(FILE['critical'], f'{EU_TITLE} | {plain("site", 0)}', plain('meta.list', 0), nosnippet=True))


def timeline_item(n):
    seen = t('step.still') if n['removed_on'] is None else t('step.last', date=day(n['last_seen']))
    if n['listed_at_first_capture']:
        first = t('step.first.capture', date=day(n['first_seen']))
    elif n['start_unknown']:
        first = t('step.first.gap', date=day(n['first_seen']), n=n['start_gap_days'])
    else:
        first = t('step.first', date=day(n['first_seen']))
    notes = []
    if n['edits']:
        notes.append(t('step.edited', n=n['edits'], word=(plain('step.time' if n['edits'] == 1 else 'step.times', 0), plain('step.time' if n['edits'] == 1 else 'step.times', 1))))
    unobserved = ''.join(f'<p class="note">{t("step.unobserved", a=day(g["from"]), b=day(g["to"]))}</p>' for g in n['gaps'])
    key = {'off_by_end': 'step.vs.off_by_end', 'on_end': 'step.vs.on_end', 'unknown': 'step.vs.unknown'}.get(n.get('removed_vs_end'))
    ended = f'<p class="note">{t(key)}</p>' if key else ''
    between = t('unknown') if n['gaps'] else str(n['days_between_captures'])
    name = " ".join(x for x in (n["name"], n["strength"]) if x)
    return (f'<li class="eu-step"><div class="eu-step-head"><strong>{E(name)}</strong> {chip(n["match_type"])}</div>'
            f'<p class="eu-step-line">{first} · {seen}</p>{ended}{unobserved}'
            f'<details class="eu-fold"><summary>{t("row.details")}</summary><dl class="eu-facts"><dt>{t("dl.package")}</dt><dd>{t("step.package", vnr=n["NordicArticleNumber"], company=n["Company"])}</dd>'
            f'<dt>{t("row.start")}</dt><dd>{bday(n["UnavailableFrom"])}</dd><dt>{t("dl.between")}</dt><dd>{between}</dd></dl>'
            + ''.join(f'<p class="note">{x}</p>' for x in notes) + '</details></li>')


def history_block(code, h, archive_start, snapshot_date):
    if not h:
        return f'<p>{t("hist.none")}</p>'
    key = 'hist.shortage' if h['count'] == 1 else 'hist.shortages'
    lines = [f'<p>{t("hist.count", n=num(h["count"]), word=(plain(key, 0), plain(key, 1)), since=day(archive_start), now=num(h["listed_now"]), gone=num(h["gone"]))}</p>']
    if h['measured']:
        measured = '<p>' + t('hist.measured', m=num(h['measured']), min=days(h['days_min']), med=days(round(h['days_median'])), max=days(h['days_max'])) + '</p>'
    else:
        measured = f'<p>{t("hist.nomeasure")}</p>'
    lines.append(charts.timeline_strip(h['notices'], archive_start, snapshot_date))
    items = [timeline_item(n) for n in h['notices']]
    shown, rest = items[:8], items[8:]
    timeline = f'<ol class="eu-timeline">{"".join(shown)}</ol>'
    if rest:
        word = 'hist.earlier.one' if len(rest) == 1 else 'hist.earlier.many'
        timeline += f'<details class="eu-fold"><summary>{t("hist.earlier", n=num(len(rest)), word=(plain(word, 0), plain(word, 1)))}</summary><ol class="eu-timeline" start="{len(shown) + 1}">{"".join(rest)}</ol></details>'
    lines.append(f'<p class="note">{t("hist.newest")}</p>')
    lines.append(timeline)
    lines.append(f'<details class="eu-fold"><summary>{t("hist.how")}</summary>{measured}<p class="note">{t("hist.how1", max=MAX_GAP_DAYS)}</p><p class="note">{t("hist.how2")}</p></details>')
    return ''.join(lines)


def summary_tiles(code, row, notices, h, snapshot_date):
    ongoing = sum(1 for r in notices if r['status'] == 'ongoing')
    later = len(notices) - ongoing
    pair = lambda key: (plain(key, 0), plain(key, 1))
    if notices:
        status = t('tile.ongoing', n=num(ongoing)) if ongoing else t('tile.noneongoing')
        sub = t('tile.startlater', n=num(later)) if later else ''
        dates = [r['notified'] for r in notices if r.get('notified')]
        last_date, last_sub = (max(dates) if dates else None), t('tile.last.sub')
    else:
        status, sub = t('tile.nomatch'), t('tile.nomatch.sub', date=day(snapshot_date))
        last_date, last_sub = max((n['last_seen'] for n in (h or {}).get('notices', []) if n.get('last_seen')), default=None), t('tile.last.seen')
    return ''.join((tile(E(row['description'].title()), pair('tile.substance'), t('tile.atcsub', code=code), True),
                    tile(status, pair('tile.status'), sub, small=not notices),
                    tile(bday(last_date) if last_date else t('tile.none'), pair('tile.last'), last_sub if last_date else t('tile.none.sub'))))


def code_page(code, row, data):
    meta = data['eu']['meta']
    notices = [r for r in data['rows'] if r.get('atc') == code]
    h = data['history'].get(code)
    current = ''.join(
        f'<li class="eu-card"><div class="eu-card-head"><div>{name_cell(r)}</div>{chip(r["match_type"])}</div><p class="eu-step-line">{bi(E(STATUS_NAMES[r["status"]]), E(STATUS_NAMES_FI[r["status"]]))} · {E(r["company"])} · {charts.route_tag(r["product_routes"], routes_text(r))}</p>'
        f'<details class="eu-fold"><summary>{t("row.details")}</summary><p class="note">{row_note(r)}</p>'
        f'<dl class="eu-facts"><dt>{t("row.start")}</dt><dd>{bday(r["start"])}</dd><dt>{last_date(r, "dl.end")[0]}</dt><dd>{last_date(r, "dl.end")[1]}</dd>'
        f'<dt>{t("dl.notified")}</dt><dd>{bday(r["notified"])}</dd><dt>{t("row.vnr")}</dt><dd>{E(r["vnr"])}</dd><dt>{t("row.product_route")}</dt><dd>{routes_text(r)}</dd></dl></details></li>'
        for r in notices)
    current = f'<ul class="eu-cards">{current}</ul>' if current else f'<p>{t("nonotice", date=day(data["snapshot_date"]))}</p>'
    title = f'{row["description"].title()} ({code})'
    title_en = f'{title} | {plain("code.titlesuffix", 0)} | {plain("site", 0)}'
    head = titles(title_en, f'{title} | {plain("code.titlesuffix", 1)} | {plain("site", 1)}', plain('meta.code', 0, code=code), plain('meta.code', 1, code=code))
    body = f"""<div class="wrap page-head"{head}><p class="note"><a href="{FILE['critical']}">{t('page.name')}</a></p><h1>{E(title)}</h1>
<p class="lead">{t('lead.code', code=code, version=meta['version'])}</p>
<p class="note eu-advice-short">{t('advice.short')}</p></div>
<div class="wrap eu-code-page">
<div data-nosnippet><ul class="eu-tiles">{summary_tiles(code, row, notices, h, data['snapshot_date'])}</ul></div>
<section data-nosnippet aria-labelledby="h-now"><h2 id="h-now">{t('h.now')}</h2>{current}</section>
<section data-nosnippet aria-labelledby="h-history"><h2 id="h-history">{t('h.history')}</h2>{history_block(code, h, data['archive_start'], data['snapshot_date'])}</section>
<section aria-labelledby="h-list"><h2 id="h-list" class="sr-only">{t('h.list')}</h2><details class="eu-fold"><summary>{t('h.list')}</summary>
<dl class="eu-facts"><dt>{t('list.atc')}</dt><dd>{E(code)}</dd><dt>{t('list.substance')}</dt><dd>{E(row['description'])}</dd><dt>{t('list.routes')}</dt><dd>{E(row['route'])}</dd>
<dt>{t('list.included')}</dt><dd>{bday(row['included'])}</dd><dt>{t('list.version.label')}</dt><dd>{E(meta['version'])} ({E(meta['reference'])}, {bday(meta['published'])})</dd><dt>{t('list.row')}</dt><dd>{row['row']}</dd></dl></details></section>
<section><details class="eu-fold eu-notes"><summary>{t('details.code')}</summary>
<p>{explained()}</p>
<p>{t('notes.advice.code', methods=FILE['methods'])}</p>
<p class="note">{t('source.short')}</p>
<details class="eu-fold"><summary>{t('source.full')}</summary><div data-nosnippet><p class="note">{credit_text(meta, data['source_metadata'])}</p></div><p class="note l-fi-only">{t('source.english')}</p></details></details>{downloads()}</section></div>"""
    return document('critical', body, meta=meta_for(code_file(code), title_en, plain('meta.code', 0, code=code), nosnippet=True))


def methods_page(data):
    meta = data['eu']['meta']
    checks = [('Desmopressin Sandoz', '416337', 'route-mismatch', 1), ('Desmopressin STADA', '448525', 'route-mismatch', 2), ('Desmopressin ratiopharm', '485073', 'route-mismatch', 3),
              ('Minirin', '022246', 'route-mismatch', 4), ('Minirin', '022288', 'route-mismatch', 5), ('Miochol-E', '019235', 'exact', 6)]
    type_name = lambda k: bi(E(TYPE_NAMES[k]), E(TYPE_NAMES_FI[k]))
    type_items = ''.join(f'<li><strong>{type_name(k)}.</strong> {t(TYPE_EXPLAINED[k])}</li>' for k in TYPES)
    check_rows = ''.join(f'<tr><td data-label="Package">{E(n)}</td><td data-label="VNR">{v}</td><td data-label="Result">{type_name(k)}</td><td data-label="Why">{t(f"m.check.{i}")}</td></tr>' for n, v, k, i in checks)
    register = (data['source_metadata'] or {}).get('register_file') or 'Perusrekisteri'
    li = lambda *keys, **f: ''.join(f'<li>{t(k, **f)}</li>' for k in keys)
    head = titles(f'{plain("methods.title", 0)} | {plain("site", 0)}', f'{plain("methods.title", 1)} | {plain("site", 1)}', plain('meta.methods', 0), plain('meta.methods', 1))
    body = f"""<div class="wrap page-head"{head}><p class="note"><a href="{FILE['critical']}">{t('page.name')}</a></p><h1>{t('methods.title')}</h1>
<p class="lead">{t('lead.methods')}</p>
<p class="note eu-advice-short">{t('advice.short')}</p></div>
<div class="wrap about-layout"><div class="prose">
<section id="critical"><h2>{t('m.critical.h')}</h2><p>{explained()}</p></section>
<section id="sources"><h2>{t('m.sources.h')}</h2><ul class="steps">
{li('m.src.eu', ema_list=Raw(EMA_LIST), version=meta['version'], reference=meta['reference'], published=day(meta['published']), rows=len(data['eu']['rows']))}
{li('m.src.shortage', licence=Raw(FIMEA_LICENCE))}
{li('m.src.register', register=register)}
{li('m.src.forms', 'm.src.archive')}</ul></section>
<section id="licences"><h2>{t('m.licences.h')}</h2>
<p>{t('m.lic.fimea')}</p>
<p>{t('m.lic.ema', notice=Raw(EMA_NOTICE))}</p>
<p>{t('m.lic.credit', credit=credit_text(meta, data['source_metadata']))}</p>
<p>{t('m.lic.code')}</p></section>
<section id="types"><h2>{t('m.types.h')}</h2><ul class="steps">{type_items}</ul></section>
<section id="rule"><h2>{t('m.rule.h')}</h2><ol class="steps">
{li('m.rule.atc', 'm.rule.ingredient', 'm.rule.route', 'm.rule.result', 'm.rule.ongoing', 'm.rule.unclear', 'm.rule.cross')}</ol></section>
<section id="checked"><h2>{t('m.checked.h')}</h2>
<div class="eu-scroll"><table class="eu-table"><thead><tr><th scope="col">{t('m.checked.th.package')}</th><th scope="col">{t('row.vnr')}</th><th scope="col">{t('m.checked.th.result')}</th><th scope="col">{t('m.checked.th.why')}</th></tr></thead><tbody>{check_rows}</tbody></table></div>
<p class="note">{t('m.checked.note')}</p></section>
<section id="limits"><h2>{t('m.limits.h')}</h2><ul class="steps">
{li('m.lim.1', 'm.lim.2')}{li('m.lim.3', 'm.lim.4', max=MAX_GAP_DAYS)}{li('m.lim.5', 'm.lim.6', 'm.lim.7', 'm.lim.8')}{li('m.lim.9', version=meta['version'])}{li('m.lim.10')}</ul></section>
<section id="alerts"><h2>{t('m.alerts.h')}</h2><p>{t('m.alerts', max=MAX_GAP_DAYS)}</p>{downloads()}</section>
</div></div>"""
    return document('critical', body, meta=meta_for(FILE['methods'], f'{plain("methods.title", 0)} | {plain("site", 0)}', plain('meta.methods', 0)))


def render_critical(data):
    """{file: html} for the critical medicines page, the methods page and one page for each code on the EU list."""
    out = {FILE['critical']: critical_page(data), FILE['methods']: methods_page(data)}
    for code, row in data['eu']['rows'].items():
        out[code_file(code)] = code_page(code, row, data)
    return out


def sitemap_urls():
    return [page_url(FILE['critical']), page_url(FILE['methods'])]
