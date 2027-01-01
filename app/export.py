"""Экспорт результатов поиска: CSV, Excel (XLSX) и HTML-отчёт."""

from __future__ import annotations

import csv
import html as _html
import re
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape as _xml_escape, quoteattr as _xml_attr

from . import __version__
from .risks import (
    SEVERITY_ICONS,
    RiskAssessment,
    assess_listing_risk,
    build_risk_context,
)

_ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _fmt_price(value) -> str:
    try:
        return f"{int(value):,}".replace(",", " ")
    except (TypeError, ValueError):
        return str(value or "—")


def _safe_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return ""


def _assess_all(listings, context=None):
    """Вернуть {id(listing): RiskAssessment} и контекст."""
    ctx = context or build_risk_context(listings)
    return {id(l): assess_listing_risk(l, ctx) for l in listings}, ctx


# ---------------------------------------------------------------- CSV

CSV_HEADERS = [
    "Выгода %", "Цена", "Старая цена", "Модель", "Название", "Ссылка",
    "Диагональ", "RAM", "SSD", "Процессор", "Видеокарта",
    "Разрешение", "Продавец", "Компания", "Рейтинг", "Отзывы",
    "Город", "Адрес", "Дата", "Описание",
    "Риск", "Балл риска", "Признаки риска", "Фото",
]


def export_csv(path: str, listings, context=None) -> int:
    risks, _ctx = _assess_all(listings, context)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(CSV_HEADERS)
        for l in listings:
            s = getattr(l, "specs", None) or {}
            risk = risks[id(l)]
            w.writerow([
                f"{l.deviation:+.1f}" if l.market_price else "",
                l.price, l.old_price or "", l.model_name or "", l.title,
                l.url,
                s.get("diagonal", ""), s.get("ram", ""),
                s.get("storage", ""), s.get("cpu", ""), s.get("gpu", ""),
                s.get("resolution", ""),
                l.seller_name, "да" if l.is_company else "нет",
                l.seller_rating or "", l.seller_reviews or "",
                l.location, l.address, l.date_text, l.description,
                risk.label, risk.score, " | ".join(risk.reasons),
                len(l.images or []),
            ])
    return len(listings)


# ---------------------------------------------------------------- HTML

_HTML_CSS = """
:root { --accent:#f7920f; --bg:#f5f6f8; --card:#fff; --text:#1b1d22;
        --muted:#606775; --border:#e2e5ea; }
* { box-sizing: border-box; }
body { margin:0; padding:24px; background:var(--bg); color:var(--text);
       font: 14px/1.45 -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }
h1 { margin:0 0 4px; font-size:24px; }
.sub { color:var(--muted); margin-bottom:18px; }
.summary { display:flex; flex-wrap:wrap; gap:10px; margin-bottom:18px; }
.stat { background:var(--card); border:1px solid var(--border);
        border-radius:12px; padding:10px 14px; min-width:130px; }
.stat b { display:block; font-size:18px; }
.stat span { color:var(--muted); font-size:12px; }
.table-wrap { background:var(--card); border:1px solid var(--border);
              border-radius:14px; overflow:auto; }
table { border-collapse:collapse; width:100%; min-width:1200px; }
th, td { padding:10px 10px; border-bottom:1px solid var(--border);
         vertical-align:top; text-align:left; }
th { position:sticky; top:0; background:#202025; color:#fff; z-index:2;
     font-size:12px; text-transform:uppercase; letter-spacing:.03em; }
tr:hover td { background:#fcfaf6; }
.photo { width:110px; height:82px; object-fit:cover; border-radius:8px;
         background:#eee; display:block; }
.no-photo { width:110px; height:82px; border-radius:8px; background:#f1f2f4;
            color:var(--muted); display:flex; align-items:center;
            justify-content:center; font-size:12px; }
.title a { color:#0b5cad; font-weight:600; text-decoration:none; }
.title a:hover { text-decoration:underline; }
.price { font-weight:700; white-space:nowrap; }
.old { color:var(--muted); text-decoration:line-through; font-size:12px; }
.benefit { font-weight:700; color:#168756; white-space:nowrap; }
.benefit.neg { color:#b23a3e; }
.muted { color:var(--muted); }
.specs { font-size:12px; color:#3c4454; max-width:260px; }
.chip { display:inline-block; padding:3px 8px; border-radius:999px;
        font-size:12px; font-weight:700; white-space:nowrap; }
.chip.high { background:#fde2e4; color:#9d242c; }
.chip.medium { background:#fff4ce; color:#7a5a00; }
.chip.low { background:#e3f0ff; color:#175a94; }
.chip.clean { background:#e4f6ea; color:#176b3a; }
.reasons { margin:6px 0 0; padding-left:16px; font-size:12px;
           max-width:380px; }
.reasons li.high { color:#9d242c; font-weight:600; }
.reasons li.medium { color:#7a5a00; }
.reasons li.low { color:#3b5670; }
details { margin-top:5px; }
summary { cursor:pointer; color:#0b5cad; font-size:12px; }
.desc { white-space:pre-wrap; margin-top:4px; color:#4a5160;
        font-size:12px; max-width:420px; }
.footer { margin-top:16px; color:var(--muted); font-size:12px; }
@media print { body { background:#fff; padding:0; } th { position:static; }
  .table-wrap { border:none; } }
"""


def _esc(value) -> str:
    return _html.escape(str(value if value is not None else ""))


def export_html(path: str, listings, context=None, meta: dict | None = None
                ) -> int:
    risks, _ctx = _assess_all(listings, context)
    meta = meta or {}
    stats = meta.get("stats") or {}
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    counts = {"high": 0, "medium": 0, "low": 0, "clean": 0}
    for l in listings:
        counts[risks[id(l)].level] = counts.get(risks[id(l)].level, 0) + 1

    parts: list[str] = []
    parts.append("<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'>")
    parts.append("<meta name='viewport' content='width=device-width, "
                 "initial-scale=1'>")
    parts.append(f"<title>Avito Hunter — отчёт от {_esc(now)}</title>")
    parts.append(f"<style>{_HTML_CSS}</style></head><body>")
    parts.append(f"<h1>💻 Avito Hunter — отчёт</h1>")
    sub = [f"Сформирован {now}"]
    if meta.get("query"):
        sub.append(f"запрос: «{_esc(meta['query'])}»")
    if meta.get("city"):
        sub.append(f"города: {_esc(meta['city'])}")
    parts.append(f"<div class='sub'>{' · '.join(sub)}</div>")

    total = len(listings)
    prices = [l.price for l in listings if getattr(l, "price", 0)]
    median = stats.get("global_median") or (
        sorted(prices)[len(prices) // 2] if prices else 0)
    parts.append("<div class='summary'>")
    parts.append(f"<div class='stat'><b>{total}</b><span>объявлений</span></div>")
    if median:
        parts.append("<div class='stat'><b>"
                     f"{_esc(_fmt_price(median))} ₽</b>"
                     "<span>медианная цена</span></div>")
    if prices:
        parts.append("<div class='stat'><b>"
                     f"{_esc(_fmt_price(min(prices)))} ₽</b>"
                     "<span>минимальная цена</span></div>")
    parts.append(f"<div class='stat'><b>{counts['high']}</b>"
                 "<span>🔴 высокий риск</span></div>")
    parts.append(f"<div class='stat'><b>{counts['medium']}</b>"
                 "<span>🟡 средний риск</span></div>")
    parts.append(f"<div class='stat'><b>{counts['low']}</b>"
                 "<span>🔵 низкий риск</span></div>")
    parts.append(f"<div class='stat'><b>{counts['clean']}</b>"
                 "<span>✅ без явных рисков</span></div>")
    parts.append("</div>")

    parts.append("<div class='table-wrap'><table><thead><tr>")
    for h in ("Фото", "Объявление", "Цена", "Выгода", "Характеристики",
              "Город", "Продавец", "Проверка на риски"):
        parts.append(f"<th>{h}</th>")
    parts.append("</tr></thead><tbody>")

    for l in listings:
        s = getattr(l, "specs", None) or {}
        risk = risks[id(l)]
        images = getattr(l, "images", None) or []
        if images and str(images[0]).startswith(("http://", "https://")):
            photo = (f"<img class='photo' src='{_esc(images[0])}' "
                     "loading='lazy' referrerpolicy='no-referrer' "
                     "onerror=\"this.style.display='none'\">")
        else:
            photo = "<div class='no-photo'>нет фото</div>"
        old = ""
        if getattr(l, "old_price", None) and l.old_price > l.price:
            old = (f"<div class='old'>{_esc(_fmt_price(l.old_price))} ₽</div>")
        benefit = "—"
        ben_cls = "benefit"
        if l.market_price:
            benefit = f"{l.deviation:+.1f}%"
            if l.deviation < 0:
                ben_cls += " neg"
        specs = []
        if s.get("diagonal"):
            specs.append(f"{s['diagonal']}\"")
        if s.get("ram"):
            specs.append(f"{s['ram']} ГБ RAM")
        if s.get("storage"):
            specs.append(f"{s['storage']} ГБ SSD")
        if s.get("cpu"):
            specs.append(str(s["cpu"]))
        if s.get("gpu"):
            specs.append(str(s["gpu"]))
        if s.get("year"):
            specs.append(f"{s['year']} г.")
        if s.get("resolution"):
            specs.append(str(s["resolution"]))
        if s.get("matrix"):
            specs.append(str(s["matrix"]).upper())
        desc = str(getattr(l, "description", "") or "")
        desc_html = ""
        if desc:
            desc_html = ("<details><summary>Описание</summary>"
                         f"<div class='desc'>{_esc(desc)}</div></details>")
        seller = _esc(l.seller_name or "не указан")
        seller += " (компания)" if getattr(l, "is_company", False) \
            else " (частное лицо)"
        if getattr(l, "seller_rating", None) is not None:
            seller += (f", рейтинг {l.seller_rating}"
                       + (f", отзывов {l.seller_reviews}"
                          if l.seller_reviews is not None else ""))
        if risk.flags:
            reasons = "".join(
                f"<li class='{f.severity}'>{SEVERITY_ICONS.get(f.severity, '•')} "
                f"{_esc(f.text)}</li>" for f in risk.flags)
            risk_html = (f"<span class='chip {risk.level}'>"
                         f"{_esc(risk.short_label)}</span>"
                         f"<ul class='reasons'>{reasons}</ul>")
        else:
            risk_html = (f"<span class='chip clean'>"
                         f"{_esc(risk.short_label)}</span>")
        location = _esc(l.location or "—")
        if getattr(l, "address", ""):
            location += f"<div class='muted'>{_esc(l.address)}</div>"
        parts.append("<tr>")
        parts.append(f"<td>{photo}</td>")
        parts.append(
            f"<td class='title'><a href='{_esc(l.url)}' target='_blank' "
            f"rel='noopener noreferrer'>{_esc(l.title)}</a>"
            f"<div class='muted'>{_esc(l.model_name or '')}"
            f"{' · ' + _esc(l.date_text) if l.date_text else ''}</div>"
            f"{desc_html}</td>")
        parts.append(f"<td><div class='price'>{_esc(_fmt_price(l.price))} ₽"
                     f"</div>{old}</td>")
        parts.append(f"<td><span class='{ben_cls}'>{benefit}</span>"
                     + (f"<div class='muted'>рынок "
                        f"{_esc(_fmt_price(l.market_price))} ₽</div>"
                        if l.market_price else "") + "</td>")
        parts.append(f"<td class='specs'>{_esc(', '.join(specs) or '—')}</td>")
        parts.append(f"<td>{location}</td>")
        parts.append(f"<td>{seller}</td>")
        parts.append(f"<td>{risk_html}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table></div>")
    parts.append(f"<div class='footer'>Avito Hunter {_esc(__version__)} · "
                 "отчёт сформирован локально</div>")
    parts.append("</body></html>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return total


# ---------------------------------------------------------------- XLSX

_XLSX_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="2">
<numFmt numFmtId="164" formatCode="#,##0"/>
<numFmt numFmtId="165" formatCode="+0.0;-0.0;0.0"/>
</numFmts>
<fonts count="4">
<font><sz val="11"/><name val="Calibri"/><family val="2"/></font>
<font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/><family val="2"/></font>
<font><u/><color rgb="FF1F5FAD"/><sz val="11"/><name val="Calibri"/><family val="2"/></font>
<font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font>
</fonts>
<fills count="7">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF202025"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFDE2E4"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFF4CE"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE3F0FF"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE4F6EA"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="11">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="right" vertical="top"/></xf>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="right" vertical="top"/></xf>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="3" fillId="3" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="3" fillId="4" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="5" borderId="0" xfId="0" applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="6" borderId="0" xfId="0" applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="top"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""

_XLSX_COLUMNS = [
    ("Выгода %", 10),
    ("Цена, ₽", 12),
    ("Старая цена, ₽", 13),
    ("Модель", 18),
    ("Название", 42),
    ("Ссылка", 18),
    ("Риск", 18),
    ("Балл риска", 10),
    ("Признаки риска", 60),
    ("Фото", 8),
    ("Город", 16),
    ("Диагональ", 10),
    ("RAM, ГБ", 8),
    ("SSD, ГБ", 8),
    ("Процессор", 26),
    ("Видеокарта", 18),
    ("Разрешение", 12),
    ("Матрица", 9),
    ("Яркость", 8),
    ("Год", 7),
    ("Продавец", 22),
    ("Компания", 9),
    ("Рейтинг", 8),
    ("Отзывы", 8),
    ("Адрес", 22),
    ("Дата", 14),
    ("Описание", 60),
]


def _col_letter(idx: int) -> str:
    out = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        out = chr(65 + rem) + out
    return out


def _cell_text(value) -> str:
    text = _ILLEGAL_XML_RE.sub("", str(value if value is not None else ""))
    return text[:32700]


def _xml_text(value) -> str:
    return _xml_escape(_cell_text(value))


def _cell(ref: str, value, style: int = 0, numeric: bool = False) -> str:
    if numeric:
        if value is None or value == "":
            return f'<c r="{ref}" s="{style}"/>'
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    text = _cell_text(value)
    return (f'<c r="{ref}" s="{style}" t="inlineStr"><is>'
            f'<t xml:space="preserve">{_xml_escape(text)}</t></is></c>')


def export_xlsx(path: str, listings, context=None) -> int:
    risks, _ctx = _assess_all(listings, context)
    rows_xml: list[str] = []
    hyperlinks: list[tuple[str, str]] = []
    risk_styles = {"high": 5, "medium": 6, "low": 7, "clean": 8}

    # строка заголовков
    head_cells = []
    for i, (title, _w) in enumerate(_XLSX_COLUMNS, start=1):
        head_cells.append(_cell(f"{_col_letter(i)}1", title, style=1))
    rows_xml.append('<row r="1" ht="26" customHeight="1">'
                    + "".join(head_cells) + "</row>")

    for r_idx, l in enumerate(listings, start=2):
        s = getattr(l, "specs", None) or {}
        risk = risks[id(l)]
        cells: list[str] = []

        benefit = (round(float(l.deviation), 1)
                   if getattr(l, "market_price", None) else None)
        cells.append(_cell(f"A{r_idx}", benefit, style=3, numeric=True))
        cells.append(_cell(f"B{r_idx}", _safe_int(l.price), style=2,
                           numeric=True))
        cells.append(_cell(f"C{r_idx}", _safe_int(l.old_price), style=2,
                           numeric=True))
        cells.append(_cell(f"D{r_idx}", l.model_name or ""))
        cells.append(_cell(f"E{r_idx}", l.title, style=9))
        cells.append(_cell(f"F{r_idx}", "Открыть на Авито", style=4))
        hyperlinks.append((f"F{r_idx}", str(l.url or "")))
        cells.append(_cell(f"G{r_idx}", risk.label,
                           style=risk_styles.get(risk.level, 9)))
        cells.append(_cell(f"H{r_idx}", risk.score, style=10, numeric=True))
        cells.append(_cell(f"I{r_idx}", " | ".join(risk.reasons), style=9))
        cells.append(_cell(f"J{r_idx}", len(l.images or []), style=10,
                           numeric=True))
        cells.append(_cell(f"K{r_idx}", l.location or ""))
        cells.append(_cell(f"L{r_idx}", s.get("diagonal", "")))
        cells.append(_cell(f"M{r_idx}", _safe_int(s.get("ram")),
                           style=10, numeric=True))
        cells.append(_cell(f"N{r_idx}", _safe_int(s.get("storage")),
                           style=10, numeric=True))
        cells.append(_cell(f"O{r_idx}", s.get("cpu", ""), style=9))
        cells.append(_cell(f"P{r_idx}", s.get("gpu", ""), style=9))
        cells.append(_cell(f"Q{r_idx}", s.get("resolution", "")))
        cells.append(_cell(f"R{r_idx}", s.get("matrix", "")))
        cells.append(_cell(f"S{r_idx}", _safe_int(s.get("brightness")),
                           style=10, numeric=True))
        cells.append(_cell(f"T{r_idx}", _safe_int(s.get("year")),
                           style=10, numeric=True))
        cells.append(_cell(f"U{r_idx}", l.seller_name or "", style=9))
        cells.append(_cell(f"V{r_idx}", "да" if l.is_company else "нет"))
        cells.append(_cell(f"W{r_idx}", l.seller_rating or ""))
        cells.append(_cell(f"X{r_idx}", _safe_int(l.seller_reviews),
                           style=10, numeric=True))
        cells.append(_cell(f"Y{r_idx}", l.address or ""))
        cells.append(_cell(f"Z{r_idx}", l.date_text or ""))
        cells.append(_cell(f"AA{r_idx}", l.description or "", style=9))
        rows_xml.append(f'<row r="{r_idx}" ht="42" customHeight="1">'
                        + "".join(cells) + "</row>")

    n_rows = max(1, len(listings) + 1)
    last_col = _col_letter(len(_XLSX_COLUMNS))
    cols_xml = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, (_t, w) in enumerate(_XLSX_COLUMNS, start=1))
    hyperlinks_xml = ""
    sheet_rels = ""
    if hyperlinks:
        rels = []
        links = []
        for idx, (ref, url) in enumerate(hyperlinks, start=1):
            if not url:
                continue
            rid = f"rId{idx}"
            rels.append(
                '<Relationship Id="' + rid + '" '
                'Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/hyperlink" '
                f'Target={_xml_attr(url)} TargetMode="External"/>')
            links.append(f'<hyperlink ref="{ref}" r:id="{rid}"/>')
        if links:
            hyperlinks_xml = "<hyperlinks>" + "".join(links) + "</hyperlinks>"
            sheet_rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/'
                'package/2006/relationships">' + "".join(rels)
                + "</Relationships>")

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
        '2006/main" xmlns:r="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships">'
        f'<dimension ref="A1:{last_col}{n_rows}"/>'
        '<sheetViews><sheetView tabSelected="1" workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
        'state="frozen"/>'
        '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
        '</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="15"/>'
        f'<cols>{cols_xml}</cols>'
        '<sheetData>' + "".join(rows_xml) + '</sheetData>'
        f'<autoFilter ref="A1:{last_col}{n_rows}"/>'
        f'{hyperlinks_xml}</worksheet>')

    now_iso = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types">'
        '<Default Extension="rels" ContentType="application/vnd.'
        'openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType='
        '"application/vnd.openxmlformats-officedocument.spreadsheetml.'
        'worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/'
        'vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        '</Types>')
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
        'package/2006/relationships/metadata/core-properties" '
        'Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/extended-properties" '
        'Target="docProps/app.xml"/>'
        '</Relationships>')
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
        '2006/main" xmlns:r="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships">'
        '<sheets><sheet name="Объявления" sheetId="1" r:id="rId1"/>'
        '</sheets></workbook>')
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>')
    core = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/'
        'package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        '<dc:creator>Avito Hunter</dc:creator>'
        '<cp:lastModifiedBy>Avito Hunter</cp:lastModifiedBy>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now_iso}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now_iso}'
        '</dcterms:modified></cp:coreProperties>')
    app_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/'
        'officeDocument/2006/extended-properties">'
        f'<Application>Avito Hunter {_xml_escape(__version__)}</Application>'
        '</Properties>')

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("docProps/app.xml", app_xml)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        z.writestr("xl/styles.xml", _XLSX_STYLES)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        if sheet_rels:
            z.writestr("xl/worksheets/_rels/sheet1.xml.rels", sheet_rels)
    return len(listings)
