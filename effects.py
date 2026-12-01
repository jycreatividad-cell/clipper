"""
Efectos "pro" del clip:
  - subtítulos animados palabra por palabra (la palabra que se dice brinca y cambia de color,
    palabras clave siempre en color y emoji automático en las palabras fuertes)
  - quitar silencios (pausas largas) antes de renderizar
  - picos fuertes del audio para zoom automático y stickers
"""

import re
import subprocess
from pathlib import Path

# ---------------------------------------------------------------- emoji y palabras clave
# (expresión, emoji) — se busca en la palabra en minúsculas y sin acentos raros
EMOJI_RULES = [
    (r"^ja(ja)+|^je(je)+|^jaj|risa|^r[ií]e", "😂"),
    (r"^grit|^loc[oa]s?$|^dios$|^wow|^diache|^co[ñn]o$", "😱"),
    (r"^amor|^beso|^novi[oa]|^quiero$|^enamor|^coraz", "💘"),
    (r"^nomina|^elimina|^expuls|^votaci|^voto", "🚨"),
    (r"^pele|^pleit|^c[aá]llate|^respet|^problema|^l[ií]o$", "😤"),
    (r"^mentir|^mentira|^falso|^hip[oó]crit|^fals[oa]$", "🤥"),
    (r"^llor|^triste|^dolor|^extra[ñn]", "😢"),
    (r"^fuego|^duro$|^brutal|^tremend|^durísim", "🔥"),
    (r"^dinero|^cuarto|^pesos|^millon|^pagar", "💸"),
    (r"^alofoke", "🎙️"),
    (r"^serpient|^culebr|^traici|^traidor", "🐍"),
    (r"^verdad$|^secreto|^chisme", "👀"),
]
KEYWORDS = re.compile(r"^(nomina\w*|elimina\w*|pelea\w*|beso\w*|mentira\w*|traici\w*|verdad|secreto\w*|"
                      r"amor|alofoke|casa|dinero|ganar|perder|fuera|gan[oó]|nunca|jam[aá]s)$")


def _clean(word):
    return re.sub(r"[^\wáéíóúñü]", "", word.lower())


def emoji_for(word):
    w = _clean(word)
    if len(w) < 2:
        return None
    for rx, em in EMOJI_RULES:
        if re.search(rx, w):
            return em
    return None


def is_keyword(word, names=()):
    w = _clean(word)
    return bool(w) and (bool(KEYWORDS.match(w)) or w in names or emoji_for(word) is not None)


# ---------------------------------------------------------------- subtítulos animados
def _bgr(hex_color):
    h = hex_color.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


#   font: familia (como la ve libass) · file: archivo en fonts/ · size: % del ancho · upper: mayúsculas
#   base/active/key: colores · mode: pop (brinca) | box (caja detrás de la palabra) | glow (neón)
PRO_SUBS = {
    "pop": dict(name="Pop", font="Poppins Black", file="Poppins-Black.ttf", size=0.088, upper=True, words=3,
                base="#FFFFFF", active="#FFE600", key="#39FF6A", mode="pop", outline=0.11),
    "karaoke": dict(name="Karaoke caja", font="Anton", file="Anton-Regular.ttf", size=0.1, upper=True, words=3,
                    base="#FFFFFF", active="#111111", box="#FFE600", key="#FFE600", mode="box", outline=0.1),
    "neon": dict(name="Neón", font="Bebas Neue", file="BebasNeue-Regular.ttf", size=0.12, upper=True, words=3,
                 base="#FFFFFF", active="#3DF5FF", key="#FF7AE6", glow="#FF2BD6", mode="glow", outline=0.05),
    "elegante": dict(name="Elegante", font="Playfair Display", file="PlayfairDisplay-Italic.ttf", italic=True,
                     size=0.085, upper=False, words=4, base="#FFFFFF", active="#F5C66B", key="#F5C66B",
                     mode="pop", outline=0.06, soft=True),
}


def is_pro(style):
    return style in PRO_SUBS


def build_ass_pro(words, w, h, path, style="pop", pos="abajo", names=(), emoji=True):
    """Escribe el .ass y devuelve [(inicio, fin, emoji)] para dibujar los emojis encima (libass no los pinta a color)."""
    st = PRO_SUBS.get(style, PRO_SUBS["pop"])
    vertical = w < h
    size = int(w * st["size"]) if vertical else int(h * st["size"] * 0.9)
    if pos == "centro":
        align, margin_v = 5, 0
    elif pos == "arriba":
        align, margin_v = 8, int(h * (0.30 if vertical else 0.08))
    else:
        align, margin_v = 2, int(h * (0.24 if vertical else 0.08))
    outl = max(3, int(size * st["outline"]))
    shadow = 0 if st["mode"] == "glow" else (2 if st.get("soft") else 4)
    italic = -1 if st.get("italic") else 0
    base, active, key = _bgr(st["base"]), _bgr(st["active"]), _bgr(st["key"])
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{st['font']},{size},{base},{base},&H00000000,&H96000000,{-1 if st.get('soft') else 0},{italic},0,0,100,100,1,0,1,{outl},{shadow},{align},60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    names = {_clean(n) for n in names if len(_clean(n)) >= 3}
    lines, emojis = [], []
    per = st["words"]
    # grupos de palabras: se corta antes si hay una pausa larga entre palabras
    chunks, cur = [], []
    for wd in words:
        if cur and (len(cur) >= per or wd[0] - cur[-1][1] > 0.7):
            chunks.append(cur)
            cur = []
        cur.append(wd)
    if cur:
        chunks.append(cur)
    glow = ""
    if st["mode"] == "glow":
        glow = "\\3c" + _bgr(st["glow"]) + "&\\blur4"
    for ci, chunk in enumerate(chunks):
        chunk_end = chunk[-1][1]
        if ci + 1 < len(chunks):
            chunk_end = min(chunks[ci + 1][0][0], chunk_end + 0.5)
        else:
            chunk_end += 0.4
        em = next((e for e in (emoji_for(t) for _, _, t in chunk) if e), None) if emoji else None
        if em:
            emojis.append((chunk[0][0], chunk_end, em))
        for i, (s, e, _) in enumerate(chunk):
            nxt = chunk[i + 1][0] if i + 1 < len(chunk) else chunk_end
            parts = []
            for j, (_, _, txt) in enumerate(chunk):
                t = txt.replace("{", "").replace("}", "").replace("\\", "")
                t = t.upper() if st["upper"] else t
                kw = is_keyword(txt, names)
                col = key if kw else base
                if j == i:
                    if st["mode"] == "box":   # caja de color detrás: borde gordo del color de la caja
                        bb = max(outl * 2, int(size * 0.18))
                        tag = (f"\\c{active}&\\3c{_bgr(st['box'])}&\\bord{bb}\\shad0"
                               f"\\fscx80\\fscy80\\t(0,90,\\fscx108\\fscy108)\\t(90,160,\\fscx100\\fscy100)")
                        rest = f"\\c{col}&\\3c&H00000000&\\bord{outl}\\shad{shadow}\\fscx100\\fscy100"
                    else:                     # pop: brinca de 70 % a 120 % y queda en 110 %
                        tag = (f"\\c{active}&{glow}\\fscx70\\fscy70\\t(0,80,\\fscx122\\fscy122)"
                               f"\\t(80,170,\\fscx110\\fscy110)")
                        rest = f"\\c{col}&\\fscx100\\fscy100" + ("\\3c&H00000000&\\blur0" if glow else "")
                    parts.append("{" + tag + "}" + t + "{" + rest + "}")
                else:
                    parts.append(("{\\c" + col + "&}" + t + "{\\c" + base + "&}") if kw else t)
            if glow:
                parts[0] = "{" + glow + "}" + parts[0]
            lines.append(f"Dialogue: 0,{_t(s)},{_t(max(nxt, s + 0.05))},Sub,,0,0,0,,{' '.join(parts)}")
    Path(path).write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return emojis, {"size": size, "align": align, "margin_v": margin_v}


def _t(t):
    t = max(0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def emoji_y(geo, h, emoji_h):
    """Altura (px) donde va el emoji: justo encima de la línea de subtítulos."""
    size, align, mv = geo["size"], geo["align"], geo["margin_v"]
    if align == 2:
        top = h - mv - size * 1.25
    elif align == 8:
        top = mv
        return int(top + size * 1.3)
    else:
        top = h / 2 - size * 0.6
    return int(max(0, top - emoji_h - size * 0.1))


# ---------------------------------------------------------------- quitar silencios
SILENCE_LEVELS = {"suave": (1.0, -38), "normal": (0.6, -35), "agresivo": (0.35, -32)}


def find_silences(src, t_in, dur, level="normal"):
    min_d, noise = SILENCE_LEVELS.get(level, SILENCE_LEVELS["normal"])
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{t_in:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
           "-vn", "-af", f"silencedetect=noise={noise}dB:d={min_d}", "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True, timeout=600).stderr
    sil, start = [], None
    for line in err.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m:
            start = max(0.0, float(m.group(1)))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            sil.append((start, float(m.group(1))))
            start = None
    if start is not None:
        sil.append((start, dur))
    return sil


def keep_ranges(silences, dur, pad=0.15):
    """Tramos que se quedan (en segundos del corte), dejando un poco de aire alrededor de cada pausa."""
    keep, cur = [], 0.0
    for s, e in silences:
        a, b = s + pad, e - pad
        if b - a < 0.2:
            continue
        if a > cur:
            keep.append((cur, a))
        cur = b
    if cur < dur:
        keep.append((cur, dur))
    return [(round(a, 3), round(b, 3)) for a, b in keep if b - a > 0.05]


def map_time(t, ranges):
    """Segundo del corte original -> segundo del clip ya sin silencios."""
    acc = 0.0
    for a, b in ranges:
        if t < a:
            return acc
        if t <= b:
            return acc + (t - a)
        acc += b - a
    return acc


def cut_silences(src, t_in, dur, level, out_path, has_audio=True):
    """-> (ruta, rangos, duración nueva) o None si no hay nada que valga la pena quitar."""
    sil = find_silences(src, t_in, dur, level)
    ranges = keep_ranges(sil, dur)
    new_dur = sum(b - a for a, b in ranges)
    if not ranges or dur - new_dur < 0.4:
        return None
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in ranges)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t_in:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
           "-vf", f"fps=30,select='{expr}',setpts=N/30/TB"]
    if has_audio:
        cmd += ["-af", f"aselect='{expr}',asetpts=N/SR/TB", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", str(out_path)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=900)
    return out_path, ranges, new_dur


# ---------------------------------------------------------------- picos fuertes (zoom / stickers)
def strong_peaks(levels, step=0.5, max_peaks=4, min_gap=4.0, rise_db=7.0, skip_start=0.6):
    """Momentos donde el volumen sube de golpe muy por encima de lo normal del clip."""
    if len(levels) < 6:
        return []
    srt = sorted(levels)
    med = srt[len(srt) // 2]
    cand = []
    for i in range(2, len(levels)):
        x = levels[i]
        jump = x - min(levels[max(0, i - 4):i])
        if x - med >= rise_db and jump >= 4.0 and i * step >= skip_start:
            cand.append((x - med + jump * 0.5, i * step))
    cand.sort(reverse=True)
    out = []
    for _, t in cand:
        if all(abs(t - o) >= min_gap for o in out):
            out.append(t)
        if len(out) >= max_peaks:
            break
    return sorted(out)


STICKER_CYCLE = ["😱", "🔥", "😳", "💀", "👀"]
