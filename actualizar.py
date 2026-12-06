from datetime import datetime, timedelta, timezone
import difflib
import gzip
import os
import re
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
}

EPG_URLS = {
    "es_pluto": ["https://i.mjh.nz/PlutoTV/es.xml.gz"],
    "es_ripper": [
        "https://epgshare01.online/epgshare01/epg_ripper_ES1.xml.gz",
        "https://raw.githubusercontent.com/globetvapp/epg/main/Spain/spain1.xml.gz",
    ],
    "rakuten": [
        "https://raw.githubusercontent.com/globetvapp/epg/main/Rakuten/rakuten1.xml.gz",
        "https://raw.githubusercontent.com/globetvapp/epg/main/Spain/spain1.xml.gz",
    ],
    "uk_pluto": ["https://i.mjh.nz/PlutoTV/gb.xml.gz"],
    "uk_samsung": ["https://i.mjh.nz/SamsungTVPlus/gb.xml.gz"],
    "uk_ripper": [
        "https://raw.githubusercontent.com/globetvapp/epg/main/UnitedKingdom/uk1.xml.gz",
        "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
    ],
}

SOURCES = {
    "es_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/es_pluto_epg.xml.gz",
        "raw_epg": "raw_es_pluto.xml.gz",
        "out_epg": "es_pluto_epg.xml.gz",
        "id_prefix": "ch",
        "use_ripper": True,
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/es_rakuten_epg.xml.gz",
        "raw_epg": "raw_rakuten.xml.gz",
        "out_epg": "es_rakuten_epg.xml.gz",
        "id_prefix": "rk",
        "use_ripper": True,
    },
}

UK_CFG = {
    "out_m3u": "uk_all.m3u",
    "epg_url": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/uk_all_epg.xml.gz",
    "out_epg": "uk_all_epg.xml.gz",
    "id_prefix": "uk",
    "streams": [
        "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_pluto.m3u",
        "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
        "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_samsung.m3u",
    ],
}

LATAM_MARKERS = (".mx@", ".ar@", ".cl@", ".co@", ".pe@", ".ve@", ".ec@", ".uy@", ".br@", ".us@", "@latam", "(latam)")
NON_UK_MARKERS = (".us@", ".ca@", ".au@", ".nz@", ".de@", ".fr@", ".es@", ".it@", ".nl@", ".se@", ".no@", ".dk@", ".pt@", ".br@", ".mx@", ".ar@", ".in@", "@usa", "@us", "@canada", "@australia", "(us)", "[us]", "(usa)")
LOW_QUALITY = ("(240p)", "(360p)", "(480p)", "[240p]", "[360p]", "[480p]", "(low)", "[low]", "@sd")

ALIASES = {
    "caballerosdelzodiaco": ["saintseiya"],
    "tortugasninja": ["tmnt"],
    "pitufos": ["smurfs"],
    "misteriosdemurdoch": ["murdoch"],
    "lupin": ["lupinthe3rd", "lupiniii"],
    "matteljunior": ["junior"],
    "ideasen5minutos": ["5minutecrafts"],
    "mrbeananime": ["mrbean"],
    "mytimemovienetwork": ["mytime"],
}

CATEGORIES = [
    ("Infantil y Anime", ("bob esponja", "barbie", "heidi", "icarly", "tortugas", "pitufos", "junior", "kids", "teen", "dragon ball", "zodiaco", "lupin", "anime", "baby", "pocoyo", "family", "mr. bean", "mr bean", "peppa", "paw patrol", "nickelodeon", "cartoon", "moonbug")),
    ("Cine", ("cine", "películas", "peliculas", "sensacine", "thriller", "horror", "western", "zombies", "sci-fi", "romance", "acción", "accion", "drama", "mytime", "movie", "movies", "film", "cinema", "hallmark", "miramax")),
    ("Deportes", ("fifa", "realmadrid", "barça", "barca", "ufc", "snooker", "darts", "deportes", "sport", "motorsport", "red bull", "poker", "tennis", "golf", "top gear", "wwe", "boxing", "rugby", "cricket", "racing")),
    ("Noticias", ("actualidad", "cnn", "euronews", "news", "noticias", "bloomberg", "reuters", "france 24", "dw", "bbc", "sky news", "gb news", "cnbc", "al jazeera")),
    ("Documentales y Estilo", ("historia", "crimen", "crime", "paranormal", "alien", "animales", "nature", "cocina", "diseño", "mueble", "motor", "space", "cazasubastas", "jade", "documental", "travel", "viajes", "fashion", "gusto", "ideas en 5 minutos", "wonder", "history", "mystery", "discovery", "smithsonian", "homes", "garden", "food", "kitchen")),
    ("Comedia y Reality", ("comedia", "south park", "mtv", "gipsy", "alaska", "top model", "vergüenza", "catfish", "dating", "teen mom", "failarmy", "reality", "comedy", "x factor", "love island", "pawn", "judy")),
    ("Música", ("metal", "music", "música", "rock", "hits", "qwest", "stingray", "clubbing", "deluxe", "trace", "vevo", "now 70s", "now 80s", "now 90s", "kerrang", "kiss", "magic")),
]

def get_category(name, extinf):
    low = name.lower()
    for cat, kws in CATEGORIES:
        if any(k in low for k in kws):
            return cat
    m = re.search(r'group-title="([^"]*)"', extinf)
    if m and m.group(1).strip():
        g = m.group(1).strip().split(";")[0]
        t = {"Movies": "Cine", "Kids": "Infantil y Anime", "Animation": "Infantil y Anime", "Sports": "Deportes", "News": "Noticias", "Documentary": "Documentales y Estilo", "Lifestyle": "Documentales y Estilo", "Comedy": "Comedia y Reality", "Music": "Música"}
        return t.get(g, "Series")
    return "Series"

def norm_name(name):
    s = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name)
    s = re.sub(r"^(pluto|rakuten|samsung)\s*(tv\s*(plus\s*)?)?", "", s, flags=re.I)
    s = re.sub(r"\s+(spain|españa|espana|es|uk|gb)$", "", s, flags=re.I)
    s = re.sub(r"^(el|la|los|las|the)\s+", "", s, flags=re.I)
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s)

def quality_score(raw_name, extinf):
    t = f"{raw_name} {extinf}".lower()
    for tag, pts in (("2160p", 2160), ("4k", 2160), ("1080p", 1080), ("fhd", 1080), ("@hd", 1080), ("720p", 720), ("hd", 720), ("576p", 576), ("540p", 540), ("480p", 480), ("360p", 360), ("240p", 240), ("low", 240), ("@sd", 240)):
        if tag in t:
            return pts
    return 800

def download_gz(urls, dest):
    for url in urls:
        try:
            h = dict(HEADERS)
            if "i.mjh.nz" in url:
                h["Referer"] = "https://i.mjh.nz/"
            data = urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60).read()
            raw = gzip.decompress(data)
            if b"<programme" in raw and b"<channel" in raw:
                with open(dest, "wb") as f:
                    f.write(data)
                print(f"OK: {dest}")
                return True
        except Exception as e:
            print(f"Fallo {url}: {e}")
    return False

def parse_epg(path, lang=None):
    if not path or not os.path.exists(path):
        return None, {}, {}
    try:
        with open(path, "rb") as f:
            root = ET.fromstring(gzip.decompress(f.read()))
        counts = {}
        for p in root.findall("programme"):
            cid = p.attrib.get("channel", "")
            if cid:
                counts[cid] = counts.get(cid, 0) + 1
        active, logos = {}, {}
        for ch in root.findall("channel"):
            cid = ch.attrib.get("id", "")
            pref = True
            if lang == "es":
                pref = any(x in cid.lower() for x in (".es", "spain", "_es"))
            elif lang == "uk":
                pref = any(x in cid.lower() for x in (".uk", ".gb", "uk"))
            ic = ch.find("icon")
            logo = ic.attrib.get("src", "") if ic is not None else ""
            c = counts.get(cid, 0)
            for dn in ch.findall("display-name"):
                if dn.text and cid:
                    n = norm_name(dn.text)
                    if logo and (n not in logos or pref):
                        logos[n] = logo
                    if c > 0:
                        sc = c + (100000 if pref else 0)
                        if n not in active or sc > active[n]["score"]:
                            active[n] = {"id": cid, "logo": logo, "score": sc}
        return root, active, logos
    except Exception as e:
        print(f"Error XML {path}: {e}")
        return None, {}, {}

def find_match(name, mp):
    n = norm_name(name)
    if not n or not mp:
        return None
    if n in mp:
        return mp[n]
    for a in ALIASES.get(n, []):
        if a in mp:
            return mp[a]
    if len(n) >= 4:
        for k in mp:
            if len(k) >= 4 and (n in k or k in n):
                return mp[k]
    close = difflib.get_close_matches(n, list(mp.keys()), n=1, cutoff=0.72)
    return mp[close[0]] if close else None

def load_blacklist():
    if not os.path.exists("blacklist.txt"):
        return []
    with open("blacklist.txt", "r", encoding="utf-8") as f:
        return [x.strip().lower() for x in f if x.strip() and not x.startswith("#")]

def write_epg(roots, assigns, out_gz):
    tv = ET.Element("tv")
    ch_map = {k: {c.attrib.get("id", ""): c for c in r.findall("channel")} for k, r in roots.items() if r is not None}
    now = datetime.now(timezone.utc)
    t_min = (now - timedelta(hours=6)).strftime("%Y%m%d%H%M%S")
    t_max = (now + timedelta(hours=48)).strftime("%Y%m%d%H%M%S")
    id_map = {}
    for info in assigns.values():
        key = (info["src"], info["old_cid"])
        id_map[key] = info["epg_id"]
        src_ch = ch_map.get(info["src"], {}).get(info["old_cid"])
        c_el = ET.SubElement(tv, "channel", {"id": info["epg_id"]})
        ET.SubElement(c_el, "display-name").text = info["name"]
        if src_ch is not None and src_ch.find("icon") is not None:
            src_url = src_ch.find("icon").attrib.get("src", "")
            if src_url:
                ET.SubElement(c_el, "icon", {"src": src_url})
    for src, r in roots.items():
        if r is None:
            continue
        for p in r.findall("programme"):
            key = (src, p.attrib.get("channel", ""))
            if key in id_map and t_min <= p.attrib.get("start", "")[:14] <= t_max:
                np = ET.fromstring(ET.tostring(p, encoding="utf-8"))
                np.attrib["channel"] = id_map[key]
                tv.append(np)
    with gzip.open(out_gz, "wb") as f:
        f.write(ET.tostring(tv, encoding="utf-8", xml_declaration=True))

def build_es(fname, cfg, bl, rip_data):
    lines = urllib.request.urlopen(urllib.request.Request(cfg["url"], headers=HEADERS), timeout=30).read().decode("utf-8").splitlines()
    lang = "es" if "rakuten" in fname else None
    b_root, b_act, b_log = parse_epg(cfg["raw_epg"], lang)
    r_root, r_act, r_log = rip_data if cfg["use_ripper"] else (None, {}, {})
    out = [f'#EXTM3U url-tvg="{cfg["epg"]}" x-tvg-url="{cfg["epg"]}"']
    seen_n, seen_u, assigns, num = set(), set(), {}, 1
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        if ln.startswith("#EXTINF"):
            url = lines[i + 1].strip() if i + 1 < len(lines) else ""
            i += 2
            if not url or url in seen_u:
                continue
            low = ln.lower()
            cname = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", ln.split(",")[-1]).strip()
            bname = cname.lower()
            if any(m in low for m in LATAM_MARKERS) or any(b in bname or b in low for b in bl) or bname in seen_n:
                continue
            eid = f'{cfg["id_prefix"]}_{num}'
            cat = get_category(cname, ln)
            m = find_match(cname, b_act)
            src = "base"
            logo = find_match(cname, b_log)
            if not m and r_act:
                m = find_match(cname, r_act)
                if m:
                    src = "rip"
                    logo = logo or find_match(cname, r_log)
            if m and (b_root is not None or r_root is not None):
                assigns[str(num)] = {"old_cid": m["id"], "src": src, "name": cname, "epg_id": eid}
            olog = re.search(r'tvg-logo="([^"]*)"', ln)
            flog = logo or (m.get("logo", "") if m else (olog.group(1) if olog else ""))
            attrs = f' tvg-id="{eid}" tvg-name="{cname}" tvg-chno="{num}" group-title="{cat}"' + (f' tvg-logo="{flog}"' if flog else "")
            out.extend([f"#EXTINF:-1{attrs},{cname}", url])
            seen_n.add(bname)
            seen_u.add(url)
            num += 1
        else:
            i += 1
    with open(fname, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    if b_root is not None or r_root is not None:
        write_epg({"base": b_root, "rip": r_root}, assigns, cfg["out_epg"])

def build_uk(cfg, bl):
    p_root, p_act, p_log = parse_epg("raw_uk_pluto.xml.gz", "uk")
    s_root, s_act, s_log = parse_epg("raw_uk_samsung.xml.gz", "uk")
    r_root, r_act, r_log = parse_epg("raw_uk_ripper.xml.gz", "uk")
    k_root, k_act, k_log = parse_epg("raw_rakuten.xml.gz", "uk")
    cands, seen_u = {}, set()
    for surl in cfg["streams"]:
        try:
            lines = urllib.request.urlopen(urllib.request.Request(surl, headers=HEADERS), timeout=30).read().decode("utf-8").splitlines()
        except Exception as e:
            print(f"Fallo stream {surl}: {e}")
            continue
        i = 0
        while i < len(lines):
            ln = lines[i].strip()
            if ln.startswith("#EXTINF"):
                url = lines[i + 1].strip() if i + 1 < len(lines) else ""
                i += 2
                if not url or url in seen_u:
                    continue
                low = ln.lower()
                rname = ln.split(",")[-1].strip()
                rlow = rname.lower()
                if any(m in low or m in rlow for m in NON_UK_MARKERS) or any(q in low or q in rlow for q in LOW_QUALITY):
                    continue
                cname = re.sub(r"\s+(UK|GB)$", "", re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", rname).strip(), flags=re.I).strip()
                if any(b in cname.lower() or b in low for b in bl):
                    continue
                nk = norm_name(cname)
                qs = quality_score(rname, ln)
                if not nk or qs < 540:
                    continue
                seen_u.add(url)
                if nk not in cands or qs > cands[nk]["qs"]:
                    cands[nk] = {"cname": cname, "extinf": ln, "url": url, "qs": qs}
            else:
                i += 1
    items = sorted(cands.values(), key=lambda x: x["cname"].lower())
    out = [f'#EXTM3U url-tvg="{cfg["epg_url"]}" x-tvg-url="{cfg["epg_url"]}"']
    assigns = {}
    order = [("pluto", p_act, p_log), ("samsung", s_act, s_log), ("rakuten", k_act, k_log), ("rip", r_act, r_log)]
    for idx, it in enumerate(items, 1):
        eid = f'{cfg["id_prefix"]}_{idx}'
        cname, ln = it["cname"], it["extinf"]
        cat = get_category(cname, ln)
        m, src, logo = None, None, None
        for tag, amap, lmap in order:
            logo = logo or find_match(cname, lmap)
            if not m:
                f = find_match(cname, amap)
                if f:
                    m, src = f, tag
        if m:
            assigns[str(idx)] = {"old_cid": m["id"], "src": src, "name": cname, "epg_id": eid}
        olog = re.search(r'tvg-logo="([^"]*)"', ln)
        flog = logo or (m.get("logo", "") if m else (olog.group(1) if olog else ""))
        attrs = f' tvg-id="{eid}" tvg-name="{cname}" tvg-chno="{idx}" group-title="{cat}"' + (f' tvg-logo="{flog}"' if flog else "")
        out.extend([f"#EXTINF:-1{attrs},{cname}", it["url"]])
    with open(cfg["out_m3u"], "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    write_epg({"pluto": p_root, "samsung": s_root, "rakuten": k_root, "rip": r_root}, assigns, cfg["out_epg"])
    print(f"OK UK: {len(items)} canales")

if __name__ == "__main__":
    for k, dest in (("es_pluto", "raw_es_pluto.xml.gz"), ("es_ripper", "raw_es_ripper.xml.gz"), ("rakuten", "raw_rakuten.xml.gz"), ("uk_pluto", "raw_uk_pluto.xml.gz"), ("uk_samsung", "raw_uk_samsung.xml.gz"), ("uk_ripper", "raw_uk_ripper.xml.gz")):
        download_gz(EPG_URLS[k], dest)
    rip_es = parse_epg("raw_es_ripper.xml.gz", "es")
    bl = load_blacklist()
    for fn, cfg in SOURCES.items():
        try:
            build_es(fn, cfg, bl, rip_es)
        except Exception as e:
            print(f"Error {fn}: {e}")
    try:
        build_uk(UK_CFG, bl)
    except Exception as e:
        print(f"Error UK: {e}")
    for tmp in ("raw_es_pluto.xml.gz", "raw_es_ripper.xml.gz", "raw_rakuten.xml.gz", "raw_uk_pluto.xml.gz", "raw_uk_samsung.xml.gz", "raw_uk_ripper.xml.gz"):
        if os.path.exists(tmp):
            os.remove(tmp)
            
