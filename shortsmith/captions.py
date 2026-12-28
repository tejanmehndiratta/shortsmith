"""Build ASS subtitle files: animated captions, the hook title and the call to action."""
from . import config

# Colours are RRGGBB. "active" is the colour of the word being spoken.
TEMPLATES = {
    "pop": dict(label="Pop", font="Anton", size=132, color="FFFFFF", active="FFD60A", upper=True, words=3,
                outline=7, shadow=3, scale=112),
    "karaoke": dict(label="Karaoke", font="Poppins", size=100, color="FFFFFF", active="3DDC97", upper=False, words=5,
                    outline=6, shadow=2, fill=True),
    "single": dict(label="One word", font="Anton", size=176, color="FFFFFF", active="FFFFFF", upper=True, words=1,
                   outline=9, shadow=4, scale=108),
    "boxed": dict(label="Boxed", font="Poppins", size=88, color="FFFFFF", active="FF8A5B", upper=False, words=5,
                  outline=18, shadow=0, box="15171C"),
    "clean": dict(label="Clean", font="Poppins", size=84, color="FFFFFF", active="FFFFFF", upper=False, words=6,
                  outline=3, shadow=1),
    "neon": dict(label="Neon", font="Poppins", size=100, color="F4F1FF", active="7CF9FF", upper=True, words=3,
                 outline=5, shadow=0, edge="5B2BE0", blur=3),
}
POSITIONS = {"top": 420, "middle": 960, "bottom": 1470}


def _c(rgb, alpha="00"):
    return f"&H{alpha}{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}"


def _t(sec):
    cs = max(0, round(sec * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def esc(text):
    """Stop caption text from being read as ASS override codes."""
    return text.replace("\\", "⧵").replace("{", "(").replace("}", ")").replace("\n", " ").replace("\r", " ")


def groups(words, per_group, max_chars=20, gap=0.6):
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= per_group or w["s"] - cur[-1]["e"] > gap or cur[-1]["w"][-1:] in ".!?"
                    or sum(len(x["w"]) + 1 for x in cur) + len(w["w"]) > max_chars):
            out.append(cur)
            cur = []
        cur.append(w)
    return out + ([cur] if cur else [])


def wrap(text, width):
    lines, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + ([cur] if cur else [])


def build(words, total, template="pop", y=1470, captions=True, hook="", cta="", hook_y=250, hook_seconds=5.0):
    """`words` use output-timeline seconds; `total` is the clip length."""
    s = TEMPLATES[template]
    box = s.get("box")
    edge = _c(box, "20") if box else _c(s.get("edge", "000000"))
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,"
            "Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,"
            "MarginV,Encoding\n").format(w=config.OUT_W, h=config.OUT_H)
    bold = -1 if s["font"] == "Poppins" else 0
    head += (f"Style: Cap,{s['font']},{s['size']},{_c(s['color'])},{_c(s['color'])},{edge},{_c('000000', '60')},{bold},0,0,0,"
             f"100,100,0,0,{3 if box else 1},{s['outline']},{s['shadow']},5,70,70,0,1\n"
             f"Style: Hook,Poppins,84,{_c('111318')},{_c('111318')},{_c('FFFFFF')},{_c('FFFFFF')},-1,0,0,0,"
             "100,100,0,0,3,20,0,5,70,70,0,1\n"
             f"Style: Cta,Poppins,80,{_c('FFFFFF')},{_c('FFFFFF')},{_c('E5484D')},{_c('E5484D')},-1,0,0,0,"
             "100,100,0,0,3,20,0,5,70,70,0,1\n\n"
             "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    ev = []

    def line(layer, a, b, style, text):
        if b - a > 0.01:
            ev.append(f"Dialogue: {layer},{_t(a)},{_t(b)},{style},,0,0,0,,{text}")

    if captions:
        gs = groups(words, s["words"])
        for gi, g in enumerate(gs):
            limit = gs[gi + 1][0]["s"] if gi + 1 < len(gs) else total
            for i, w in enumerate(g):
                a = w["s"]
                b = g[i + 1]["s"] if i + 1 < len(g) else min(limit, w["e"] + 0.35)
                parts = []
                for j, x in enumerate(g):
                    text = esc(x["w"].upper() if s["upper"] else x["w"])
                    lit = j == i or (s.get("fill") and j < i)
                    if lit and s["active"] != s["color"] or (j == i and s.get("scale")):
                        pre = f"\\c{_c(s['active'])}&"
                        if j == i and s.get("scale"):
                            pre += f"\\fscx{s['scale']}\\fscy{s['scale']}\\t(0,110,\\fscx100\\fscy100)"
                        text = f"{{{pre}}}{text}{{\\r}}" + (f"{{\\blur{s['blur']}}}" if s.get("blur") else "")
                    parts.append(text)
                blur = f"\\blur{s['blur']}" if s.get("blur") else ""
                line(1, a, min(b, total), "Cap", f"{{\\pos({config.OUT_W // 2},{int(y)}){blur}}}" + " ".join(parts))
    # Each title line is its own box, so boxes never overlap each other's text.
    for style, text, a, b, top in (("Hook", hook, 0, min(hook_seconds, total), hook_y),
                                   ("Cta", cta, max(0, total - 3), total, hook_y)):
        if style == "Cta" and hook:
            a = max(a, min(hook_seconds, total))
        for n, row in enumerate(wrap(esc(text or ""), 22)[:3]):
            line(2, a, b, style, f"{{\\pos({config.OUT_W // 2},{int(top) + n * 122})\\fad(120,120)}}{row}")
    return head + "\n".join(ev) + "\n"
