"""Editorial carousel design with bundled fonts, responsive typography and no cards."""
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
import re

W, H = 1080, 1350
M = 77
CW = W - 2*M
FONT_DIR = Path(__file__).resolve().parent / "assets/fonts"
PAPER = "#F5EFE3"
INK = "#282B25"
MUTED = "#5D6257"
RUST = "#9B422F"
LINE = "#C7B9A2"
SAND = "#E8DECD"
GREEN = "#283C35"
CREAM = "#FFF6E5"
PALE = "#E7C3A4"
SECTIONS = [
    ("questions", "Research questions"),
    ("methods", "Methods"),
    ("results", "Results"),
    ("conclusions", "Conclusions"),
    ("limitations", "Limitations"),
]
MODES = {
    "full_text": "Open-access paper",
    "partial_full_text": "Partial open-access paper",
    "abstract_only": "Abstract only",
    "publisher_article": "Publisher article (sample)",
    "manual_full_text": "Full text (provided manually)",
    "manual_partial_text": "Partial full text (manually reviewed)",
}


@lru_cache(maxsize=256)
def font(size, style="regular"):
    paths = {"regular": "IBMPlexSans_400Regular.ttf",
             "bold": "IBMPlexSans_700Bold.ttf",
             "serif": "Lora_700Bold.ttf",
             "serif_regular": "Lora_400Regular.ttf"}
    return ImageFont.truetype(str(FONT_DIR / paths[style]), size)


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def lines_for(draw, text, f, width):
    lines, line = [], ""
    for word in norm(text).split(" "):
        if not word:
            continue
        if draw.textlength(word, font=f) > width:
            if line:
                lines.append(line); line = ""
            part = ""
            for char in word:
                if part and draw.textlength(part + char, font=f) > width:
                    lines.append(part); part = char
                else:
                    part += char
            line = part
            continue
        new_line = (line + " " + word).strip()
        if line and draw.textlength(new_line, font=f) > width:
            lines.append(line); line = word
        else:
            line = new_line
    if line:
        lines.append(line)
    return lines or [""]


def measure(draw, text, size, width, style="regular", spacing=1.23):
    f = font(size, style)
    rows = lines_for(draw, text, f, width)
    step = round(size * spacing)
    height = (len(rows) - 1)*step + max(
        (draw.textbbox((0, 0), row, font=f, anchor="lt")[3] for row in rows),
        default=0) + 4
    return rows, f, step, height


def paint(draw, layout, x, y, fill=INK, width=CW, align="left"):
    rows, f, step, height = layout
    for i, row in enumerate(rows):
        px = x if align == "left" else x + (width - draw.textlength(row, font=f))/2
        draw.text((px, y+i*step), row, font=f, fill=fill, anchor="lt")
    return height


def fit_block(draw, text, rect, max_size, min_size=27, style="regular", spacing=1.23, fill=INK, align="left"):
    x,y,w,h = rect
    for size in range(max_size, min_size-1, -1):
        layout = measure(draw,text,size,w,style,spacing)
        if layout[3] <= h:
            return paint(draw,layout,x,y,fill,w,align)
    raise ValueError(f"Text exceeds carousel layout at {min_size}px: {norm(text)[:70]}")


def label(draw, text, x, y, color=MUTED, size=23):
    draw.text((x,y), text.upper(), font=font(size,"bold"), fill=color, anchor="lt")


def rule(draw,y,color=LINE):
    draw.line((M,y,W-M,y),fill=color,width=2)


def base(manifest,index,theme="paper"):
    bg,fg,muted,accent,rule_color = {
        "paper": (PAPER,INK,MUTED,RUST,LINE),
        "green": (GREEN,CREAM,"#D3DBCB",PALE,"#778B79"),
        "sand": (SAND,INK,MUTED,RUST,"#B9A78D"),
    }[theme]
    im=Image.new("RGB",(W,H),bg)
    d=ImageDraw.Draw(im)
    d.text((M,55),"mostcited",font=font(33,"serif"),fill=fg,anchor="lt")
    logo_w=d.textlength("mostcited",font=font(33,"serif"))
    d.text((M+logo_w+3,55),"1000",font=font(33,"serif"),fill=accent,anchor="lt")
    right = "DESIGN PREVIEW" if manifest.get("sample") else manifest["paper"]["selected_date"]
    d.text((W-M,65),right,font=font(22,"bold"),fill=muted,anchor="rt")
    rule(d,111,rule_color)
    rule(d,1238,rule_color)
    d.text((M,1270),"@mostcited1000",font=font(22,"regular"),fill=muted,anchor="lt")
    d.text((W-M,1268),f"{index} / 7",font=font(23,"bold"),fill=accent,anchor="rt")
    return im,d,fg,muted,accent,rule_color


def bounded_list(values, char_limit, count_limit=30, truncated=False):
    values = [norm(v) for v in values if norm(v)]
    chosen = []
    for value in values[:count_limit]:
        if len("; ".join(chosen + [value])) > char_limit:
            break
        chosen.append(value)
    if not chosen:
        return "Not indexed" if not values else "See original paper for complete list."
    remaining = len(values) - len(chosen)
    suffix = f"; +{remaining} indexed" if remaining else ""
    if remaining or truncated:
        suffix += "; full list in original paper."
    return "; ".join(chosen) + suffix


def mode_label(manifest):
    return MODES.get(manifest["evidence_mode"], "Source text")


def cover(manifest):
    p=manifest["paper"]
    im,d,fg,muted,accent,rule_color=base(manifest,1)
    label(d,"A highly cited paper" if manifest.get("sample") else "Paper of the day",M,149,accent,24)
    title_height=fit_block(d,p["title"],(M,199,CW,415),72,29,"serif",1.18,fg)
    journal_y=max(199+title_height+25,520)
    journal_h=fit_block(d,p.get("journal") or "Journal not indexed",
        (M,journal_y,CW,685-journal_y),33,22,"bold",1.14,fg)
    citation_y=journal_y+journal_h+15
    # The citation count stays modest; neither a headline nor a quality score.
    info=f"Published {p['publication_date']}  ·  {p['citations']:,} citations (OpenAlex)"
    info_h=fit_block(d,info,(M,citation_y,CW,49),27,20,"regular",1.15,muted)
    rank=p.get("overall_order")
    detail=f"Window rank #{rank:,}" if rank else f"As of {p['selected_date']} · Sample; window rank not verified"
    if p.get("field_rank") is not None:
        detail+=f"  ·  Field rank #{p['field_rank']:,}"
    fit_block(d,detail,(M,citation_y+info_h+10,CW,min(55,800-(citation_y+info_h+10))),24,19,"regular",1.1,muted)
    rule(d,810,rule_color)
    label(d,"Research classification",M,836,accent,23)
    # Four tiers can each wrap independently, with room for long topic names.
    for i,level in enumerate(("domain","field","subfield","topic")):
        y=882+i*81
        label(d,level,M,y+6,muted,24)
        fit_block(d,p["taxonomy"].get(level,"Not indexed"),(M+190,y,CW-190,75),
                  39,22,"bold" if level=="topic" else "regular",1.13,fg)
    return im


def content_slide(manifest,index,section,heading):
    theme="green" if section=="results" else "paper"
    im,d,fg,muted,accent,rule_color=base(manifest,index,theme)
    h=fit_block(d,heading,(M,169,CW,194),82,56,"serif",1.12,fg)
    rule(d,169+h+31,accent)
    items=manifest["summary"].get(section,[])
    if not items:
        missing=("No explicit limitations were identified in the available source text."
                 if section=="limitations" else "This section could not be established from the available source text.")
        items=[{"text":missing}]
    top=169+h+82
    bottom=1156
    count=len(items)
    width=CW-52
    # Use one comfortable text size per slide; choose it against the total
    # space rather than squeezing each paragraph into equal little boxes.
    for size in range(59 if count<=2 else 54,30,-1):
        layouts=[measure(d,item["text"],size,width,"regular",1.25) for item in items]
        total=sum(l[3] for l in layouts)
        if total+72*(count-1)<=bottom-top:
            break
    else:
        raise ValueError("Section text exceeds carousel layout.")
    spare=bottom-top-total
    gap=0 if count==1 else min(118,spare//(count-1))
    y=top+min(35,max(0,(spare-gap*(count-1))//3))
    for i,layout in enumerate(layouts):
        # Short editorial dash: no decorative boxes or badges.
        d.line((M,y+round(size*.36),M+25,y+round(size*.36)),fill=accent,width=5)
        paint(d,layout,M+52,y,fg,width)
        y+=layout[3]+gap
    d.text((M,1187),f"Source: {mode_label(manifest)}",font=font(23,"regular"),fill=muted,anchor="lt")
    return im


def metadata(manifest):
    p=manifest["paper"]
    im,d,fg,muted,accent,rule_color=base(manifest,7,"sand")
    fit_block(d,"Authors & affiliations",(M,166,CW,125),69,49,"serif",1.1,fg)
    rule(d,301,accent)
    label(d,"Authors",M,331,accent,24)
    authors=bounded_list(p.get("authors",[]),420,truncated=p.get("authors_truncated",False))
    author_h=fit_block(d,authors,(M,380,CW,290),48,25,"regular",1.25,fg)
    inst_y=max(380+author_h+42,640)
    rule(d,inst_y-17,rule_color)
    label(d,"Institutions",M,inst_y+12,accent,24)
    inst=bounded_list(p.get("institutions",[]),260,count_limit=8)
    fit_block(d,inst,(M,inst_y+60,CW,1005-(inst_y+60)),46,23,"regular",1.25,fg)
    rule(d,1023,rule_color)
    label(d,"Original paper",M,1055,accent,23)
    doi=p.get("doi")
    fit_block(d,f"DOI: {doi}" if doi else f"OpenAlex: {p['openalex_id']}",
             (M,1101,CW,83),31,19,"regular",1.13,fg)
    d.text((M,1191),"AI-assisted summary · See original for full details",font=font(22,"regular"),fill=muted,anchor="lt")
    return im


def render_carousel(manifest,out):
    out=Path(out)
    slides=[cover(manifest)]
    for index,(section,heading) in enumerate(SECTIONS,2):
        slides.append(content_slide(manifest,index,section,heading))
    slides.append(metadata(manifest))
    for i,im in enumerate(slides,1):
        im.save(out/f"slide_{i:02}.jpg",quality=95,optimize=True,subsampling=0)


def caption_hashtags(paper):
    """Four consistent hashtags and one topic-specific hashtag when available."""
    fixed = ["#research", "#academia", "#phd", "#science"]
    taxonomy = paper.get("taxonomy") or {}
    for level in ("topic", "subfield", "field", "domain"):
        label = norm(taxonomy.get(level))
        if not label or label.casefold() in {"not indexed", "unknown", "not available", "n/a"}:
            continue
        # Keep letters and numbers, remove hashtag-breaking spaces and punctuation.
        words = re.findall(r"[^\W_]+", label.replace("&", " and "), flags=re.UNICODE)
        tag = "".join(word[0].upper() + word[1:] for word in words)
        if tag and not tag.isdecimal() and len(tag) <= 80 and ("#" + tag).casefold() not in fixed:
            return " ".join(fixed + ["#" + tag])
    return " ".join(fixed)


def make_caption(manifest):
    p = manifest["paper"]
    sample = manifest.get("sample")
    header = "MOSTCITED1000 — DESIGN PREVIEW" if sample else "MOSTCITED1000 — DAILY RESEARCH"
    from mostcited import window
    from datetime import date
    start, end = window(date.fromisoformat(p["selected_date"]))
    rank_text = f" | Overall list position #{p['overall_order']:,}" if p.get("overall_order") else ""
    authors = bounded_list(p.get("authors", []), 380, truncated=p.get("authors_truncated",False))
    institutions = bounded_list(p.get("institutions", []), 260, count_limit=8)
    doi = p.get("doi")
    source = f"https://doi.org/{doi}" if doi else f"https://openalex.org/works/{p['openalex_id']}"
    taxonomy = " / ".join(p["taxonomy"].get(k,"Not indexed") for k in ("domain","field","subfield","topic"))
    hashtags = caption_hashtags(p)
    interval = f"Eligible publication dates: {start} through {end} (inclusive)."
    text = f"""{header}

{p["title"]}
{p.get("journal", "")} | Published {p["publication_date"]}

{p["citations"]:,} OpenAlex citations as of {p["selected_date"]}{rank_text}.
{interval}
{"Sample only; rolling-window rank not verified." if sample else "Selected as the highest-cited previously unfeatured eligible article/review."}

Authors: {authors}
Institutions: {institutions}

Classification: {taxonomy}

Swipe for the study's questions, methods, findings, conclusions and limitations.

Evidence: {mode_label(manifest)}. AI-assisted summary; consult the original research for details. Citation counts measure influence, not scientific quality.

Original paper: {source}
OpenAlex: https://openalex.org/works/{p['openalex_id']}
Edition {p["selected_date"]} | {p["openalex_id"]}

{hashtags}"""
    if len(text) > 2200:
        text = f"""{header}

{p['title']}
{p['citations']:,} OpenAlex citations as of {p['selected_date']}{rank_text}.
{interval}
Evidence: {mode_label(manifest)}. AI-assisted summary; consult the original paper for full authors, affiliations and context.
Citation counts indicate influence, not scientific quality.

{source}
OpenAlex: https://openalex.org/works/{p['openalex_id']}
Edition {p['selected_date']} | {p['openalex_id']}

{hashtags}"""
    return text
