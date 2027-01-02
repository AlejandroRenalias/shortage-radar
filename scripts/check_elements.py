"""No button, menu link, form field or warning may disappear from a page without saying so (scripts/check_pages.py runs this in a browser).

The pages of a pull request are compared with the pages of its base branch, page by page, in each language, in a phone and a desktop
window. Something that the base shows and the pull request does not is a failure, unless design-checks/removed-allowed.json names it.
Only an entry that the base branch does not have counts, so an entry cannot hide a later removal.

A button, menu link or field must still be there as the same kind with the same text. A warning must still be on the page as text that can
be read (folds are opened first), as often as before, whatever its element or class is now: text that is transparent, cut away or parked
outside the window does not count. Numbers are compared as "#", so a date or a count that differs is not a removal.
"""
import re
from collections import Counter
from fnmatch import fnmatchcase

from check_layout import SEEN

# The safety and data-age notes of the site, by their key in site/i18n.js. The text of each is a warning wherever a page shows it, whatever
# element holds it. Notes that the page scripts make from numbers and dates, and the notes of the EU and Finnish pages, are found by
# NOTICES and SAFETY_WORDS. Add the key of a new safety note here. A note that is a function of its numbers (rsEArchive) has no text of its own
# to look for, so it is found by its element instead: the research notes (.rs-warn) are in NOTICES.
SAFETY_KEYS = (
    # About the data: the three things, the limits, what to do, how the data is made, the labels
    'aboutIntro', 'aboutNot1', 'aboutNot2', 'aboutNot3', 'aboutLim1', 'aboutLim2', 'aboutLim3', 'aboutLim4', 'aboutLim5', 'aboutIndep', 'aboutShows2',
    'aboutSrcChanged', 'aboutSrcTimes', 'aboutSrcArchive', 'doIntro', 'doCheck', 'doAsk', 'doSubst', 'doDoctor', 'doUrgent', 'aboutGroup', 'aboutSource',
    'aboutRecord', 'howUpdate', 'limitsUnlisted', 'limitsSuspected', 'limitsEndDate', 'aboutLimits', 'aboutAdvice', 'noticeTitle', 'impactAbout',
    'aboutImpact_substitute', 'aboutImpact_critical', 'aboutImpact_nogroup', 'aboutImpact_vet', 'impactCaveat1', 'impactCaveatRule', 'impactCaveat2',
    'impactCaveat3', 'impactCaveat4', 'privacyText', 'feedbackPublic', 'listNoteSizes', 'sizeFilterNote',
    # Footer, freshness and sources
    'footerTag', 'footerTransform', 'footerNote', 'footerEma', 'stale', 'staleBuild', 'sourceDown', 'mixedBuild', 'historyError',
    # Home, list, professionals, trends, research
    'ptInfoStock', 'ptInfoSource', 'ptNotListed', 'ptNotOnMarket', 'ptLeftAsk', 'ptNotListedNote', 'ptOldStrengthNote', 'ptAnimalNote', 'ptNotFound', 'ptNotFoundNote', 'ptNotFoundNext', 'ptUnchecked', 'ptNamesLimited', 'ptBoxesDown', 'pastError', 'bfPartDown', 'ptWordNote', 'ptWordMissing', 'bellyPain', 'urgentCall', 'urgentLimit', 'urgentName', 'urgentPain', 'urgentBreath', 'urgentBreathNote', 'urgentPoison', 'urgentPoisonElse', 'urgentPoisonFree', 'urgentPoisonNote', 'urgentCrisis', 'urgentCrisisDanger', 'urgentCrisisTalk', 'urgentCrisisOpen', 'urgentCrisisMore', 'urgentCrisisUrl', 'urgentCrisisAsk', 'urgentAllergy', 'urgentAllergyPen', 'urgentAllergyNote', 'urgentTia', 'urgentBattery', 'urgentSepsis', 'urgentSepsisCall', 'urgentSugar', 'urgentSugarGlucagon', 'urgentSugarAwake',
    'ptShortageNext', 'ptVnrNext', 'bxSaved', 'bxCannot', 'myEmptyIntro', 'pastNote', 'empty', 'emptyFilteredSearch', 'noNameNote', 'heroReading', 'heroSub', 'stripSubNote', 'triageVetNote', 'triageHint',
    'triageNote_substitute', 'triageNote_no_alternative', 'triageNote_nogroup', 'listIntro', 'listNote', 'startPassed', 'startPassedShort',
    'factNewNote', 'factLeftNote', 'fallNote', 'longestNote', 'byGroupNote', 'newCritIntro', 'citeIntro', 'aboutCite', 'rsLead', 'rsStock',
    'rsBNotProof', 'rsCShort', 'rsDShort', 'rsDApprox', 'rsUnavailable', 'mmSafety', 'mmUnavailable', 'mmNotSame',
    'sxSafety', 'sxUnavailable', 'sxNotTreatment', 'sxMakerNote', 'sxWho', 'sxProof', 'sxLimits',
    'bfSafety', 'bfUnavailable', 'bfLostNote', 'bfHowDays', 'bfHowMoved', 'bfHowLost', 'bfHowMonth', 'bfHowLeaving', 'bfLeavingNote',
    'sbNote', 'sbNotSame', 'split_0', 'split_2', 'split_3', 'split_4', 'splitSource', 'splitWhole', 'splitCrush', 'splitAsk', 'sbEndsText', 'sbEndedText', 'sbEndsAsk', 'sbEndedAsk', 'sbNf', 'sbUnavailable',
    # Medicine, group and history pages, My medicines
    'medUnknown', 'tlNoEnd', 'tlEarlierNote', 'whatText', 'whatTextRest', 'whatTextVet', 'whatUrgent', 'noStock',
    'estCanChange', 'estToday', 'estAfterExit', 'endNote', 'estSame', 'othNone', 'altPrices', 'altNoReport', 'sizeSameNote', 'sizeOtherNote', 'sizeOtherAsk', 'altSumNone', 'altSumNogroup', 'altSumNoRegister', 'altNote',
    'linkStockNote', 'linkInfoNote', 'impactText_substitute', 'impactText_no_alternative', 'impactText_nogroup', 'impactText_unknown', 'impactText_vet',
    'histLeftNote', 'histFirstArchive', 'histFirstSeries', 'histTimesNote', 'histUnknown', 'mdReading', 'mdPackagesNote', 'mdLeftNote', 'grpStock',
    'grpWithheld', 'followNote', 'calNote', 'calPrivacy', 'calMissing', 'pharmNotShown', 'myChNote', 'myStorage',
)
# Words that make a sentence a safety or data statement, so it is kept whatever its class is.
SAFETY_WORDS = (r'no reported|not a stock|not medical|pharmac|doctor|veterinar|does not (show|mean|confirm|tell)|not necessarily|out of date|'
                r'ei ilmoitettu|apteek|lääkär|farmaseut|varasto|ei tarkoita|ei kerro|vanhentu|\\bstock\\b|not proof|ei todista')
NOTICES = ('.note, .hint, .state, .stale, .list-note p, .source-note, .stock-note, .path-note, .alt-note, .follow-note, .pt-note, .top-note, '
           '.pro-safety, .el-safety, .el-hint, .fact-note, .eu-advice-short, .crit-callout, .crit-intro, .pt-once, .pharm-note, '
           '.md-shared, .md-ours, .md-notice-source, .hist-n, .pt-fresh, .hero-fresh, .data-date, .foot-times, .st, .late, .ab-three li, '
           '.eu-notes p, .el-info-body p, .eu-tile, #limits li, #limits p, .grp-stock, .grp-summary, .rs-warn, [role=alert], [role=note], [role=status]')

COLLECT = '''([notices, words, keys, skip]) => {
''' + SEEN + r'''
const safety = new RegExp(words, 'i');
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
// Taking up space at this width. For form fields, which a style may draw without showing the input itself.
const shown = e => { for (let p = e; p && p.nodeType === 1; p = p.parentElement) { const s = getComputedStyle(p); if (s.display === 'none' || s.visibility === 'hidden') return false; } return true; };
// Left out of the comparison, without any change to the page: what lies inside the `skip` selector.
const skipped = e => !!skip && !!e.closest(skip);
const textOf = e => {
  let out = '';
  const walker = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) { const node = walker.currentNode; if (!node.parentElement.closest('script, style, noscript') && !skipped(node.parentElement) && (!node.textContent.trim() ? shown(node.parentElement) : readable(node))) out += node.textContent; }
  return clean(out);
};
// A button or link that can be seen: its own box is not cut away or transparent.
const visible = e => shown(e) && !!seenPart(boxOf(e).getBoundingClientRect(), boxOf(e), false);
const items = [], menu = [];
for (const e of document.body.querySelectorAll('button, input:not([type=hidden]), select, textarea, summary, [role=button], a.btn')) {
  const field = ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.tagName);
  if (skipped(e) || (field ? !shown(e) : !visible(e))) continue;
  const label = e.getAttribute('aria-label') || (field ? [...(e.labels || [])].map(textOf).join(' ') || e.getAttribute('placeholder') || e.name || e.id : textOf(e));
  // The button of a research question is its question's: it is compared by the question it opens, not with the buttons that have its text.
  if (!field && e.matches('.rs-q')) menu.push([clean(label), e.getAttribute('data-q') || '']);
  else items.push([field ? 'field' : 'button', clean(label) + (['radio', 'checkbox'].includes(e.type) ? ` [${e.value}]` : '')]);
}
for (const a of document.body.querySelectorAll('header a[href], nav a[href], footer a[href]'))
  if (!skipped(a) && visible(a)) items.push(['menu link', clean(a.getAttribute('aria-label') || textOf(a))]);
const raw = [...document.querySelectorAll('noscript')].map(e => clean(e.textContent.replace(/<[^>]*>/g, ' ')));
const page = textOf(document.body) + ' ' + raw.join(' ');
const noticed = new Set(document.body.querySelectorAll(notices));
for (const e of document.body.querySelectorAll('p, li, dd, dt, small, strong, h2, h3'))
  if (safety.test(e.textContent) && !e.querySelector('p, li, div, ul, ol, table, section')) noticed.add(e);
const warnings = new Set([...noticed].map(textOf));
const texts = typeof copy === 'object' ? copy[document.documentElement.lang] || {} : {};
for (const key of keys) if (typeof texts[key] === 'string' && page.includes(clean(texts[key]))) warnings.add(clean(texts[key]));
for (const text of [...warnings, ...raw]) if (text) items.push(['warning', text]);
return {items, text: page, menu};
}'''


def arguments(skip=''):
    """What COLLECT is called with; `skip` is a selector of what the comparison leaves out (the page itself is not changed)."""
    return [NOTICES, SAFETY_WORDS, list(SAFETY_KEYS), skip]


def normal(text):
    return re.sub(r'\d+', '#', ' '.join(text.split()))


def missing(base, head):
    """[(kind, text, count missing)] of what `base` has and `head` lacks. Each is what the page collector returned: items and page text.

    A button, menu link or field is counted by its items; a warning by how often its words are on the page."""
    count = lambda items: Counter((kind, normal(text)) for kind, text in items)
    wanted, have = count(base['items']), count(head['items'])
    base_text, head_text = normal(base['text']), normal(head['text'])
    example = {}
    for kind, text in base['items']:
        example.setdefault((kind, normal(text)), ' '.join(text.split()))
    out = []
    for (kind, key), number in sorted(wanted.items()):
        there = have[(kind, key)]
        if kind == 'warning':
            number, there = max(base_text.count(key), 1), head_text.count(key)
        if there < number:
            out.append((kind, example[(kind, key)], number - there))
    return out


def missing_menu(base, head):
    """[(text, question id, count missing)] of the menu buttons of research questions that `base` has and `head` lacks. A button is
    identified by the question it opens, never by its label (the page check reads that the label can be read)."""
    count = lambda menu: Counter(question for _, question in menu)
    have = count(head.get('menu', []))
    example = {}
    for label, question in base.get('menu', []):
        example.setdefault(question, ' '.join(label.split()))
    return [(example[question], question, number - have[question]) for question, number in sorted(count(base.get('menu', [])).items()) if have[question] < number]


def new_entries(head, base):
    """The entries of the allow-list that this change adds."""
    return [entry for entry in head if entry not in base]


def allowed(lost, entry):
    return entry['kind'] == lost['kind'] and fnmatchcase(lost['address'], entry['page']) and fnmatchcase(normal(lost['text']), normal(entry['text']))


def judge(losses, entries):
    """(losses that no entry names, entries that name no loss). A loss is {address, lang, width, kind, text}, and may carry `with`: the loss
    that it is a part of."""
    for entry in entries:
        if not (entry.get('reason') or '').strip():
            raise ValueError(f'an allow-list entry needs a reason: {entry}')
    # A loss that `with` another loss (the menu button of a removed question goes with the removed question) is allowed when that one is.
    named = lambda lost: any(allowed(lost, entry) for entry in entries) or ('with' in lost and named(lost['with']))
    bad = [lost for lost in losses if not named(lost)]
    return bad, [entry for entry in entries if not any(allowed(lost, entry) for lost in losses)]


def report(losses, limit=60):
    """The difference: page, element, text."""
    groups = {}
    for lost in losses:
        groups.setdefault((lost['kind'], lost['text']), []).append(lost)
    lines = []
    for (kind, text), found in sorted(groups.items()):
        pages = sorted({f['address'] for f in found})
        shown = ', '.join(pages[:3]) + (f' and {len(pages) - 3} more' if len(pages) > 3 else '')
        lines.append(f'missing {kind}: {text!r}\n    page: {shown} ({", ".join(sorted({f["lang"] for f in found}))}; window {", ".join(map(str, sorted({f["width"] for f in found})))} px)')
    return lines[:limit] + ([f'... and {len(lines) - limit} more'] if len(lines) > limit else [])
