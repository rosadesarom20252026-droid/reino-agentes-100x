#!/usr/bin/env python3
"""
REINO DESIGN — FULL HARD 100X PSD DNA DISSECTOR
Extracts deep structural, typographic, chromatic, lighting, effect, and
finishing-stack DNA from every PSD in a gospel poster pack.
"""

import json
import math
import os
import re
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image
from psd_tools import PSDImage


def rgb_to_hex(r, g, b):
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(round(r)))),
        max(0, min(255, int(round(g)))),
        max(0, min(255, int(round(b)))),
    )


def safe_str(val):
    if val is None:
        return ""
    if isinstance(val, bytes):
        try:
            return val.decode("utf-8", errors="ignore")
        except Exception:
            return str(val)
    return str(val)


def classify_layer_role(name_lower, kind):
    if kind == "type":
        return "typography"
    adj_kinds = {
        "curves", "levels", "hue_saturation", "color_balance", "gradient_map",
        "selective_color", "photo_filter", "vibrance", "brightness_contrast",
        "exposure", "color_lookup", "channel_mixer", "black_white", "invert",
        "posterize", "threshold", "solid_color", "gradient_fill", "pattern_fill",
    }
    if kind in adj_kinds or any(
        k in name_lower
        for k in [
            "lut", "color", "tratamento", "acabamento", "camera raw", "grading",
            "curva", "curve", "nivel", "level", "vibra", "matiz", "satura",
            "contraste", "brilho", "filtro", "vinheta", "vignette", "ambienta",
            "tonal", "mapa de deg", "gradient map", "equilibrio", "cor seletiva",
            "pesquisa de cores", "color lookup", "exposi", "ruido", "noise", "grain",
        ]
    ):
        return "color_grading"
    if any(
        k in name_lower
        for k in [
            "luz", "light", "flare", "glow", "brilho", "partic", "fogo", "fire",
            "fuma", "smoke", "nevoa", "fog", "raio", "beam", "bokeh", "spark",
            "faisca", "neon", "efeito", "fx", "ilumina", "rim", "recorte luz",
            "lens", "aura", "gloria", "halo", "cloud", "nuvem",
        ]
    ):
        return "lighting_fx"
    if any(
        k in name_lower
        for k in [
            "preletor", "pastor", "pr ", "pr.", "bispo", "apostolo", "cantor",
            "cantora", "foto", "pessoa", "modelo", "recorte", "rosto", "equipe",
            "banda", "louvor", "convidado", "palestrante", "pregador", "artista",
            "ministro", "homem", "mulher", "jovem", "retrato", "portrait",
        ]
    ):
        return "subject_person"
    if any(
        k in name_lower
        for k in [
            "bg", "fundo", "background", "textura", "texture", "cenario",
            "ceu", "sky", "montanha", "igreja", "parede", "wall", "paper",
            "papel", "marble", "marmore", "concrete", "concreto", "base",
        ]
    ):
        return "background"
    if any(
        k in name_lower
        for k in [
            "logo", "icone", "icon", "selo", "data", "hora", "local", "endereco",
            "rodape", "footer", "faixa", "retangulo", "rectangle", "forma",
            "shape", "moldura", "borda", "frame", "insta", "youtube", "whats",
            "qrcode", "qr ", "elipse", "ellipse", "linha", "line", "barra",
        ]
    ):
        return "branding_ui"
    if kind == "shape":
        return "branding_ui"
    return "other"


def extract_effects(layer):
    effects_found = []
    try:
        if not hasattr(layer, "effects") or not layer.effects:
            return effects_found
        for eff in layer.effects:
            try:
                if hasattr(eff, "enabled") and not eff.enabled:
                    continue
                ename = eff.__class__.__name__
                info = {"type": ename}
                for attr in ("opacity", "angle", "distance", "size", "choke", "spread", "blend_mode"):
                    if hasattr(eff, attr):
                        v = getattr(eff, attr)
                        if v is not None:
                            info[attr] = safe_str(v) if not isinstance(v, (int, float, bool)) else v
                if hasattr(eff, "color") and eff.color:
                    c = eff.color
                    try:
                        # psd_tools Color descriptor
                        r = c.get(b"Rd  ", c.get("Rd  ", None))
                        g = c.get(b"Grn ", c.get("Grn ", None))
                        b = c.get(b"Bl  ", c.get("Bl  ", None))
                        if r is not None and g is not None and b is not None:
                            info["color"] = rgb_to_hex(float(r), float(g), float(b))
                    except Exception:
                        pass
                effects_found.append(info)
            except Exception:
                continue
    except Exception:
        pass
    return effects_found


def extract_type_details(layer, canvas_w, canvas_h):
    info = {
        "layer_name": safe_str(layer.name),
        "text": "",
        "fonts": [],
        "font_sizes_raw": [],
        "font_sizes_rendered": [],
        "colors": [],
        "tracking": [],
        "all_caps": False,
        "zone_y": "mid",
        "align_x": "center",
        "bbox_norm": None,
        "effects": extract_effects(layer),
    }
    try:
        raw_text = safe_str(layer.text)
        info["text"] = re.sub(r"[\r\n]+", " | ", raw_text).strip()
    except Exception:
        pass

    # Scale factor from affine transform [xx, xy, yx, yy, tx, ty]
    scale_y = 1.0
    try:
        tf = layer.transform
        if tf and len(tf) >= 4:
            scale_y = math.hypot(float(tf[2]), float(tf[3]))
            if scale_y <= 0.001 or scale_y > 500:
                scale_y = 1.0
    except Exception:
        scale_y = 1.0

    # Bounding box normalized
    try:
        left, top, right, bottom = layer.bbox
        if canvas_w > 0 and canvas_h > 0 and right > left and bottom > top:
            cx = ((left + right) / 2.0) / canvas_w
            cy = ((top + bottom) / 2.0) / canvas_h
            info["bbox_norm"] = [
                round(left / canvas_w, 3),
                round(top / canvas_h, 3),
                round(right / canvas_w, 3),
                round(bottom / canvas_h, 3),
            ]
            info["zone_y"] = "top" if cy < 0.32 else ("bottom" if cy > 0.68 else "mid")
            info["align_x"] = "left" if cx < 0.36 else ("right" if cx > 0.64 else "center")
    except Exception:
        pass

    # Fonts from resource_dict
    font_set = []
    try:
        rdict = layer.resource_dict
        if rdict and "FontSet" in rdict:
            for f in rdict["FontSet"]:
                fname = safe_str(f.get("Name", "")).strip("'\" ")
                if fname and fname not in font_set:
                    font_set.append(fname)
    except Exception:
        pass

    # Styles from engine_dict
    used_font_indices = set()
    try:
        edict = layer.engine_dict
        if edict and "StyleRun" in edict:
            runs = edict["StyleRun"].get("RunArray", [])
            for run in runs:
                sd = run.get("StyleSheet", {}).get("StyleSheetData", {})
                if "Font" in sd:
                    used_font_indices.add(int(sd["Font"]))
                if "FontSize" in sd:
                    fs = float(sd["FontSize"])
                    if fs > 0:
                        info["font_sizes_raw"].append(round(fs, 1))
                        info["font_sizes_rendered"].append(round(fs * scale_y, 1))
                if "Tracking" in sd:
                    info["tracking"].append(int(sd["Tracking"]))
                if sd.get("FontCaps", 0) in (1, 2):
                    info["all_caps"] = True
                fc = sd.get("FillColor", {})
                vals = fc.get("Values", None)
                if vals and len(vals) >= 4:
                    # ARGB in 0..1
                    r, g, b = float(vals[1]) * 255, float(vals[2]) * 255, float(vals[3]) * 255
                    hx = rgb_to_hex(r, g, b)
                    if hx not in info["colors"]:
                        info["colors"].append(hx)
    except Exception:
        pass

    if used_font_indices and font_set:
        for idx in sorted(used_font_indices):
            if 0 <= idx < len(font_set):
                fname = font_set[idx]
                if fname not in info["fonts"]:
                    info["fonts"].append(fname)
    if not info["fonts"] and font_set:
        # Filter out AdobeInvisFont / MyriadPro fallback when possible
        cleaned = [f for f in font_set if "AdobeInvis" not in f]
        info["fonts"] = cleaned[:3] if cleaned else font_set[:2]

    # Deduplicate sizes
    info["font_sizes_raw"] = sorted(set(info["font_sizes_raw"]), reverse=True)[:5]
    info["font_sizes_rendered"] = sorted(set(info["font_sizes_rendered"]), reverse=True)[:5]
    info["tracking"] = sorted(set(info["tracking"]))[:5]
    return info


def analyze_image_palette(img_rgb):
    """Fast numpy color & lighting metrics from PIL RGB image."""
    small = img_rgb.copy()
    small.thumbnail((200, 200), Image.Resampling.LANCZOS)
    arr = np.asarray(small, dtype=np.float32)  # H, W, 3
    h, w, _ = arr.shape

    # Luminance (Rec.709)
    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    brightness_mean = float(np.mean(luma))
    contrast_std = float(np.std(luma))
    dark_ratio = float(np.mean(luma < 45.0))
    highlight_ratio = float(np.mean(luma > 210.0))

    # Saturation approx
    cmax = np.max(arr, axis=2)
    cmin = np.min(arr, axis=2)
    sat = np.where(cmax > 1.0, (cmax - cmin) / np.maximum(cmax, 1.0), 0.0)
    saturation_mean = float(np.mean(sat))

    # Warm vs Cool (R - B normalized)
    warm_cool = float(np.mean(arr[:, :, 0] - arr[:, :, 2]))

    # Vertical brightness profile (top / mid / bottom)
    t1 = max(1, h // 3)
    t2 = max(t1 + 1, (2 * h) // 3)
    v_prof = {
        "top": round(float(np.mean(luma[:t1, :])), 1),
        "mid": round(float(np.mean(luma[t1:t2, :])), 1),
        "bottom": round(float(np.mean(luma[t2:, :])), 1),
    }

    # Quantize with Pillow adaptive palette to get top 6 distinct colors
    q = small.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = q.getpalette()
    counts = Counter(q.getdata())
    total_px = sum(counts.values()) or 1
    dominant = []
    for idx, cnt in counts.most_common(6):
        r, g, b = palette[idx * 3 : idx * 3 + 3]
        dominant.append({
            "hex": rgb_to_hex(r, g, b),
            "pct": round((cnt / total_px) * 100.0, 1),
            "luma": round(0.2126 * r + 0.7152 * g + 0.0722 * b, 1),
        })

    # Find highest-saturation accent color
    accent_hex = dominant[0]["hex"] if dominant else "#FFFFFF"
    best_sat = -1.0
    for idx, cnt in counts.most_common(8):
        if cnt / total_px < 0.015:
            continue
        r, g, b = palette[idx * 3 : idx * 3 + 3]
        mx, mn = max(r, g, b), min(r, g, b)
        s = (mx - mn) / mx if mx > 25 else 0
        if s > best_sat:
            best_sat = s
            accent_hex = rgb_to_hex(r, g, b)

    return {
        "dominant_colors": dominant,
        "accent_color": accent_hex,
        "brightness_mean": round(brightness_mean, 1),
        "contrast_std": round(contrast_std, 1),
        "saturation_mean": round(saturation_mean, 3),
        "warm_cool_score": round(warm_cool, 1),
        "temperature": "quente" if warm_cool > 12 else ("fria" if warm_cool < -12 else "neutra"),
        "dark_ratio": round(dark_ratio, 3),
        "highlight_ratio": round(highlight_ratio, 3),
        "vertical_brightness": v_prof,
    }


def classify_event_category(all_text_lower, filename_lower):
    blob = f"{filename_lower} {all_text_lower}"
    rules = [
        ("Santa Ceia", ["santa ceia", "ceia do senhor", "ceia", "pao e vinho"]),
        ("Congresso / Conferência", ["congresso", "conferencia", "conferência", "encontro", "simposio", "convencao", "convenção", "umad", "cib"]),
        ("Jovens / Adolescentes", ["jovens", "jovem", "adolescente", "youth", "geracao", "geração", "teens", "mocidade", "umade", "awake", "fire"]),
        ("Mulheres / Irmãs", ["mulher", "mulheres", "irmas", "irmãs", "circulo de oracao", "círculo de oração", "feminino", "virtuosa", "princesa", "rosa"]),
        ("Homens / Varões", ["homens", "varoes", "varões", "masculino", "guerreiros", "pais"]),
        ("Vigília / Oração / Clamor", ["vigilia", "vigília", "oracao", "oração", "clamor", "intercess", "jejum", "madrugada", "consagracao", "consagração"]),
        ("Campanha / Propósito", ["campanha", "proposito", "propósito", "semanas", "dias de", "quebrando", "milagre", "libertacao", "libertação", "cura", "vitoria", "vitória", "batalha"]),
        ("Culto / Celebração", ["culto", "celebracao", "celebração", "familia", "família", "domingo", "quarta", "sexta", "ensino", "doutrina", "missoes", "missões"]),
        ("Festividade / Aniversário", ["festividade", "aniversario", "aniversário", "anos de", "jubileu", "gratidao", "gratidão"]),
        ("Infantil / Kids", ["kids", "infantil", "crianca", "criança", "criancas", "crianças", "ebd"]),
        ("Agenda / Preletor / Live", ["agenda", "live", "transmissao", "transmissão", "youtube", "preletor", "ministério", "ministerio"]),
        ("Música / Louvor / Adoração", ["louvor", "adoracao", "adoração", "worship", "coral", "banda", "single", "lancamento", "lançamento"]),
    ]
    matched = []
    for cat, kws in rules:
        if any(kw in blob for kw in kws):
            matched.append(cat)
    return matched if matched else ["Culto / Geral"]


def classify_visual_archetype(palette, blend_modes, text_list):
    dark = palette.get("dark_ratio", 0.5)
    warm = palette.get("warm_cool_score", 0.0)
    bright = palette.get("brightness_mean", 100.0)
    sat = palette.get("saturation_mean", 0.3)
    glow_heavy = blend_modes.get("screen", 0) + blend_modes.get("linear_dodge", 0) + blend_modes.get("color_dodge", 0)

    if bright > 155 and dark < 0.18:
        return "Editorial Clean / Claro Moderno"
    if dark > 0.35 and warm > 20 and sat > 0.35:
        if glow_heavy >= 3:
            return "Fogo & Glória Cinemático"
        return "Dourado Solene / Realeza"
    if dark > 0.35 and warm < -14:
        if glow_heavy >= 2 or sat > 0.42:
            return "Noite Profética / Azul Neon & Atmosfera"
        return "Azul Profundo / Institucional Solene"
    if dark > 0.45 and abs(warm) <= 14:
        return "Monocromático Dramático / Alto Contraste"
    if warm > 15:
        return "Quente / Dourado & Terra Editorial"
    return "Híbrido Atmosférico / Contemporâneo"


def dissect_single_psd(psd_path, previews_dir):
    rel = str(psd_path)
    fname = psd_path.name
    num_match = re.search(r"(\d{3,4})", fname)
    art_id = num_match.group(1) if num_match else psd_path.stem

    psd = PSDImage.open(psd_path)
    w, h = psd.width, psd.height
    ar = round(w / h, 3) if h else 0
    if abs(ar - 1.0) < 0.06:
        format_label = "Quadrado 1:1"
    elif abs(ar - 0.8) < 0.07:
        format_label = "Feed Retrato 4:5"
    elif ar < 0.65:
        format_label = "Story 9:16"
    elif ar > 1.3:
        format_label = "Telão / Banner 16:9"
    else:
        format_label = f"Custom ({w}x{h})"

    layers_summary = []
    role_counts = Counter()
    blend_modes = Counter()
    adjustment_layers = []
    effects_counter = Counter()
    type_layers = []
    top_level_stack = []
    max_depth = 0
    total_layers = 0
    visible_layers = 0

    def walk(node, depth=0, group_path=""):
        nonlocal max_depth, total_layers, visible_layers
        max_depth = max(max_depth, depth)
        for child in node:
            total_layers += 1
            is_vis = bool(child.is_visible())
            if is_vis:
                visible_layers += 1
            cname = safe_str(child.name).strip()
            kind = safe_str(child.kind)
            bmode = safe_str(child.blend_mode).lower().replace("blendmode.", "")
            opacity = int(getattr(child, "opacity", 255))
            role = classify_layer_role(cname.lower(), kind)

            if depth == 0:
                top_level_stack.append({
                    "name": cname,
                    "kind": kind,
                    "role": role,
                    "blend_mode": bmode,
                    "visible": is_vis,
                    "child_count": len(list(child)) if child.is_group() else 0,
                })

            if is_vis:
                role_counts[role] += 1
                if bmode not in ("normal", "pass_through", ""):
                    blend_modes[bmode] += 1

            effs = extract_effects(child) if is_vis else []
            for e in effs:
                effects_counter[e["type"]] += 1

            if kind in {
                "curves", "levels", "hue_saturation", "color_balance", "gradient_map",
                "selective_color", "photo_filter", "vibrance", "brightness_contrast",
                "exposure", "color_lookup", "channel_mixer", "black_white",
            } and is_vis:
                adjustment_layers.append({
                    "kind": kind,
                    "name": cname,
                    "blend_mode": bmode,
                    "opacity_pct": round((opacity / 255.0) * 100),
                    "group": group_path,
                })

            if kind == "type" and is_vis:
                td = extract_type_details(child, w, h)
                td["group"] = group_path
                td["blend_mode"] = bmode
                if td["text"]:
                    type_layers.append(td)

            if child.is_group():
                next_path = f"{group_path}/{cname}" if group_path else cname
                walk(child, depth + 1, next_path)

    walk(psd, 0, "")

    # Fast embedded composite preview ONLY (never slow full-layer composite!)
    palette_data = {}
    preview_rel = None
    try:
        pil_img = psd.topil() if psd.has_preview() else None
        if pil_img is not None:
            rgb_img = pil_img.convert("RGB")
            palette_data = analyze_image_palette(rgb_img)
            # Save compressed preview JPEG
            prev = rgb_img.copy()
            prev.thumbnail((540, 675), Image.Resampling.LANCZOS)
            safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{art_id}_{psd_path.stem}")[:64]
            prev_path = previews_dir / f"{safe_stem}.jpg"
            prev.save(prev_path, format="JPEG", quality=80, optimize=True)
            preview_rel = prev_path.name
    except Exception as e:
        palette_data = {"error": str(e)}

    # Identify hero headline vs secondary vs info texts by rendered font size
    sorted_texts = sorted(
        type_layers,
        key=lambda t: (t["font_sizes_rendered"][0] if t["font_sizes_rendered"] else 0),
        reverse=True,
    )
    hero_texts = sorted_texts[:2]
    all_text_joined = " ".join(t["text"] for t in type_layers)
    categories = classify_event_category(all_text_joined.lower(), str(psd_path).lower())
    archetype = classify_visual_archetype(palette_data, blend_modes, type_layers)

    # All unique fonts in this PSD
    psd_fonts = []
    for t in sorted_texts:
        for f in t["fonts"]:
            if f not in psd_fonts:
                psd_fonts.append(f)

    return {
        "art_id": art_id,
        "filename": fname,
        "rel_path": rel,
        "file_size_mb": round(psd_path.stat().st_size / (1024 * 1024), 2),
        "canvas": {
            "width": w,
            "height": h,
            "aspect_ratio": ar,
            "format": format_label,
            "color_mode": safe_str(psd.color_mode),
            "depth": int(psd.depth),
        },
        "complexity": {
            "total_layers": total_layers,
            "visible_layers": visible_layers,
            "max_depth": max_depth,
            "top_level_groups": len(top_level_stack),
        },
        "categories": categories,
        "archetype": archetype,
        "preview_file": preview_rel,
        "palette": palette_data,
        "top_level_stack": top_level_stack,
        "role_counts": dict(role_counts),
        "blend_modes": dict(blend_modes),
        "effects_counts": dict(effects_counter),
        "adjustment_layers": adjustment_layers,
        "fonts_used": psd_fonts,
        "hero_typography": [
            {
                "text": t["text"][:100],
                "fonts": t["fonts"],
                "size_rendered": t["font_sizes_rendered"][:2],
                "colors": t["colors"][:3],
                "zone_y": t["zone_y"],
                "effects": [e["type"] for e in t["effects"]],
            }
            for t in hero_texts
        ],
        "type_layers": type_layers,
    }


def _worker_dissect(args):
    psd_path, previews_dir = args
    try:
        return ("ok", dissect_single_psd(psd_path, previews_dir))
    except Exception as e:
        return ("err", {"file": str(psd_path), "error": str(e)})


def aggregate_dna(dossiers):
    n = len(dossiers)
    if n == 0:
        return {}

    font_freq = Counter()
    hero_font_freq = Counter()
    body_font_freq = Counter()
    format_freq = Counter()
    category_freq = Counter()
    archetype_freq = Counter()
    blend_freq = Counter()
    blend_in_psds = Counter()
    effect_freq = Counter()
    effect_in_psds = Counter()
    adj_freq = Counter()
    adj_in_psds = Counter()
    temp_freq = Counter()
    zone_hero_freq = Counter()
    top_group_names = Counter()
    palette_by_archetype = defaultdict(list)
    title_to_body_ratios = []
    brightness_vals = []
    dark_ratios = []
    contrast_vals = []
    layer_counts = []
    v_top, v_mid, v_bot = [], [], []
    color_hex_freq = Counter()
    accent_hex_freq = Counter()

    for d in dossiers:
        format_freq[d["canvas"]["format"]] += 1
        layer_counts.append(d["complexity"]["total_layers"])
        archetype_freq[d["archetype"]] += 1
        for c in d["categories"]:
            category_freq[c] += 1
        for f in d["fonts_used"]:
            font_freq[f] += 1
        for ht in d["hero_typography"]:
            zone_hero_freq[ht["zone_y"]] += 1
            for f in ht["fonts"]:
                hero_font_freq[f] += 1
        # Body/info fonts (non-hero text layers)
        if len(d["type_layers"]) >= 2:
            sizes = sorted(
                [t["font_sizes_rendered"][0] for t in d["type_layers"] if t["font_sizes_rendered"]],
                reverse=True,
            )
            if len(sizes) >= 2 and sizes[-1] > 0:
                ratio = sizes[0] / sizes[-1]
                if 1.0 <= ratio <= 25.0:
                    title_to_body_ratios.append(ratio)
            hero_set = set(ht["text"] for ht in d["hero_typography"])
            for t in d["type_layers"]:
                if t["text"][:100] not in hero_set:
                    for f in t["fonts"]:
                        body_font_freq[f] += 1

        for bm, cnt in d["blend_modes"].items():
            blend_freq[bm] += cnt
            blend_in_psds[bm] += 1
        for ef, cnt in d["effects_counts"].items():
            effect_freq[ef] += cnt
            effect_in_psds[ef] += 1

        seen_adj = set()
        for adj in d["adjustment_layers"]:
            adj_freq[adj["kind"]] += 1
            seen_adj.add(adj["kind"])
        for a in seen_adj:
            adj_in_psds[a] += 1

        for g in d["top_level_stack"]:
            nm = re.sub(r"\s+", " ", g["name"].strip()).upper()
            if nm and len(nm) <= 40:
                top_group_names[nm] += 1

        pal = d.get("palette", {})
        if "brightness_mean" in pal:
            brightness_vals.append(pal["brightness_mean"])
            dark_ratios.append(pal["dark_ratio"])
            contrast_vals.append(pal["contrast_std"])
            temp_freq[pal["temperature"]] += 1
            vp = pal.get("vertical_brightness", {})
            if "top" in vp:
                v_top.append(vp["top"])
                v_mid.append(vp["mid"])
                v_bot.append(vp["bottom"])
            accent_hex_freq[pal.get("accent_color", "")] += 1
            for dc in pal.get("dominant_colors", [])[:4]:
                color_hex_freq[dc["hex"]] += 1
            palette_by_archetype[d["archetype"]].append({
                "art_id": d["art_id"],
                "dominant": [c["hex"] for c in pal.get("dominant_colors", [])[:5]],
                "accent": pal.get("accent_color"),
            })

    return {
        "total_psds_dissected": n,
        "avg_layers_per_psd": round(float(np.mean(layer_counts)), 1) if layer_counts else 0,
        "max_layers_in_psd": max(layer_counts) if layer_counts else 0,
        "min_layers_in_psd": min(layer_counts) if layer_counts else 0,
        "formats_distribution": dict(format_freq.most_common()),
        "categories_distribution": dict(category_freq.most_common()),
        "archetypes_distribution": dict(archetype_freq.most_common()),
        "temperature_distribution": dict(temp_freq.most_common()),
        "lighting_metrics": {
            "avg_brightness": round(float(np.mean(brightness_vals)), 1) if brightness_vals else 0,
            "avg_contrast_std": round(float(np.mean(contrast_vals)), 1) if contrast_vals else 0,
            "avg_dark_ratio_pct": round(float(np.mean(dark_ratios)) * 100, 1) if dark_ratios else 0,
            "vertical_luminance_curve": {
                "top_avg": round(float(np.mean(v_top)), 1) if v_top else 0,
                "mid_avg": round(float(np.mean(v_mid)), 1) if v_mid else 0,
                "bottom_avg": round(float(np.mean(v_bot)), 1) if v_bot else 0,
            },
        },
        "typography_dna": {
            "top_fonts_overall": font_freq.most_common(35),
            "top_hero_display_fonts": hero_font_freq.most_common(25),
            "top_body_info_fonts": body_font_freq.most_common(25),
            "hero_vertical_zone_distribution": dict(zone_hero_freq.most_common()),
            "avg_title_to_body_scale_ratio": round(float(np.mean(title_to_body_ratios)), 2) if title_to_body_ratios else 0,
            "median_title_to_body_scale_ratio": round(float(np.median(title_to_body_ratios)), 2) if title_to_body_ratios else 0,
        },
        "blend_modes_dna": {
            "total_occurrences": blend_freq.most_common(20),
            "presence_in_psds": [
                {"mode": m, "psds": c, "pct": round((c / n) * 100, 1)}
                for m, c in blend_in_psds.most_common(15)
            ],
        },
        "layer_effects_dna": {
            "total_occurrences": effect_freq.most_common(15),
            "presence_in_psds": [
                {"effect": e, "psds": c, "pct": round((c / n) * 100, 1)}
                for e, c in effect_in_psds.most_common(15)
            ],
        },
        "finishing_adjustments_dna": {
            "total_occurrences": adj_freq.most_common(15),
            "presence_in_psds": [
                {"adjustment": a, "psds": c, "pct": round((c / n) * 100, 1)}
                for a, c in adj_in_psds.most_common(15)
            ],
        },
        "common_top_level_groups": top_group_names.most_common(30),
        "archetype_palette_samples": {
            k: v[:6] for k, v in palette_by_archetype.items()
        },
    }


def main():
    from concurrent.futures import ProcessPoolExecutor, as_completed

    if len(sys.argv) < 3:
        print("Usage: dissect_psds.py <input_dir> <output_dir>")
        sys.exit(1)

    in_dir = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    previews_dir = out_dir / "previews"
    previews_dir.mkdir(parents=True, exist_ok=True)

    psd_files = sorted(
        [p for p in in_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".psd", ".psb") and "__MACOSX" not in str(p)]
    )
    extra_assets = {
        "fonts": sorted([p.name for p in in_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".ttf", ".otf") and "__MACOSX" not in str(p)]),
        "images": sorted([p.name for p in in_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and "__MACOSX" not in str(p)]),
    }

    print(f"Found {len(psd_files)} PSD files, {len(extra_assets['fonts'])} font files, {len(extra_assets['images'])} image files.")

    dossiers = []
    errors = []
    workers = min(4, os.cpu_count() or 2)

    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_worker_dissect, (p, previews_dir)): p for p in psd_files}
        done_cnt = 0
        for fut in as_completed(futs):
            done_cnt += 1
            status, payload = fut.result()
            if status == "ok":
                dossiers.append(payload)
                print(
                    f"[{done_cnt:02d}/{len(psd_files):02d}] OK {payload['art_id']} | {payload['canvas']['width']}x{payload['canvas']['height']} "
                    f"| layers={payload['complexity']['total_layers']} | fonts={len(payload['fonts_used'])} | {payload['archetype']}"
                )
            else:
                errors.append(payload)
                print(f"[{done_cnt:02d}/{len(psd_files):02d}] ERR {payload['file']}: {payload['error']}")

    dossiers.sort(key=lambda d: d["art_id"])
    dna_master = aggregate_dna(dossiers)
    dna_master["bundled_extra_assets"] = {
        "font_files_count": len(extra_assets["fonts"]),
        "font_files_sample": extra_assets["fonts"][:50],
        "image_files_count": len(extra_assets["images"]),
    }
    dna_master["errors"] = errors

    with open(out_dir / "posters_dossier.json", "w", encoding="utf-8") as f:
        json.dump(dossiers, f, ensure_ascii=False, indent=2)

    with open(out_dir / "dna_master_100x.json", "w", encoding="utf-8") as f:
        json.dump(dna_master, f, ensure_ascii=False, indent=2)

    print(f"\nDONE! Dissected {len(dossiers)}/{len(psd_files)} PSDs ({len(errors)} errors).")
    print(f"Saved: {out_dir / 'dna_master_100x.json'} and {out_dir / 'posters_dossier.json'}")


if __name__ == "__main__":
    main()
