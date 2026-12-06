from datetime import datetime, timedelta, timezone
import difflib
import gzip
import os
import re
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
}

EPG_URLS = {
    "es_pluto": [
        "https://i.mjh.nz/PlutoTV/es.xml.gz",
    ],
    "es_ripper": [
        "https://epgshare01.online/epgshare01/epg_ripper_ES1.xml.gz",
        "https://raw.githubusercontent.com/globetvapp/epg/main/Spain/spain1.xml.gz",
    ],
    "rakuten": [
        "https://raw.githubusercontent.com/globetvapp/epg/main/Rakuten/rakuten1.xml.gz",
        "https://raw.githubusercontent.com/globetvapp/epg/main/Spain/spain1.xml.gz",
        "https://epgshare01.online/epgshare01/epg_ripper_RAKUTENTV1.xml.gz",
    ],
    "uk_pluto": [
        "https://i.mjh.nz/PlutoTV/gb.xml.gz",
    ],
    "uk_samsung": [
        "https://i.mjh.nz/SamsungTVPlus/gb.xml.gz",
    ],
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
        "use_ripper_fallback": True,
        "filter_latam": True,
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/es_rakuten_epg.xml.gz",
        "raw_epg": "raw_rakuten.xml.gz",
        "out_epg": "es_rakuten_epg.xml.gz",
        "id_prefix": "rk",
        "use_ripper_fallback": True,
        "filter_latam": True,
    },
}

UK_COMBINED_CFG = {
    "out_m3u": "uk_all.m3u",
    "epg_url": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/uk_all_epg.xml.gz",
    "out_epg": "uk_all_epg.xml.gz",
    "id_prefix": "uk",
    "streams": [
        ("Pluto UK", "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_pluto.m3u"),
        ("Rakuten UK", "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u"),
        ("Samsung UK", "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_samsung.m3u"),
    ],
}

LATAM_MARKERS = (
    ".mx@", ".ar@", ".cl@", ".co@", ".pe@", ".ve@", ".ec@", ".uy@", ".br@", ".us@",
    "@latam", "@mexico", "@argentina", "(latam)", "[latam]"
)

NON_UK_MARKERS = (
    ".us@", ".ca@", ".au@", ".nz@", ".de@", ".fr@", ".es@", ".it@", ".nl@", ".se@",
    ".no@", ".dk@", ".fi@", ".pt@", ".br@", ".mx@", ".ar@", ".in@", ".jp@", ".kr@",
    ".pl@", ".tr@", ".za@", ".ae@", ".sg@",
    "@usa", "@us", "@canada", "@australia", "@germany", "@france", "@spain", "@italy",
    "@latam", "@india", "(us)", "[us]", "(usa)", "[usa]", "(ca)", "[ca]", "(au)", "[au]"
)

LOW_QUALITY_MARKERS = (
    "(240p)", "(360p)", "(480p)", "[240p]", "[360p]", "[480p]",
    "(low)", "[low]", " low)", "@sd"
)

MANUAL_ALIASES = {
    "caballerosdelzodiaco": ["saintseiya", "caballerosdelzodiaco"],
    "tortugasninja": ["tortugasninja", "tmnt"],
    "gipsykings": ["gipsykings"],
    "pitufos": ["pitufos", "smurfs"],
    "misteriosdemurdoch": ["misteriosdemurdoch", "murdoch"],
    "fiebredejade": ["fiebredejade"],
    "reinoinfantil": ["reinoinfantil"],
    "lupin": ["lupinthe3rd", "lupiniii", "lupin"],
    "matteljunior": ["junior", "matteljunior"],
    "peliculastop": ["peliculastop", "topmovies"],
    "cineaccion": ["cineaccion", "actionmovies"],
    "cinedrama": ["cinedrama", "dramamovies"],
    "cinecomedia": ["cinecomedia", "comedymovies"],
    "cineromance": ["cineromance", "romancemovies"],
    "cinethriller": ["cinethriller", "thrillermovies"],
    "cineespanol": ["cineespanol", "spanishmovies"],
    "family": ["family"],
    "ideasen5minutos": ["5minutecrafts", "ideasen5minutos", "5minutecraftsespanol"],
    "mrbeananime": ["mrbean", "mrbeananime", "mrbeananimated"],
    "mytimemovienetwork": ["mytimemovienetwork", "mytime"],
    "travelxp": ["travelxp"],
    "vevopop": ["vevopop"],
}

CATEGORY_RULES = [
    ("Infantil y Anime", ("bob esponja", "barbie", "heidi", "icarly", "tortugas ninja", "pitufos", "junior", "monster high", "rugrats", "winx", "kids", "teen", "dragon ball", "caballeros del zodiaco", "lupin", "anime", "reino infantil", "érase una vez", "baby", "pocoyo", "caillou", "family", "supertoons", "ducktv", "pingu", "mr. bean", "mr bean", "teletubbies", "peppa", "paw patrol", "nickelodeon", "cartoon", "moonbug", "smurfs")),
    ("Cine", ("cine", "películas", "peliculas", "sensacine", "thriller", "horror", "gore", "western", "zombies", "sci-fi", "psycho", "catástrofes", "romance", "acción", "accion", "drama", "grjngo", "mocro", "dark matter", "runtime", "cines verdi", "flou cine", "planet horror", "mytime", "movie", "movies", "film", "films", "cinema", "hallmark", "miramax", "wedo movies", "great! movies", "talking pictures", "rakuten tv top")),
    ("Deportes", ("fifa", "realmadrid", "barça", "barca", "ufc", "snooker", "darts", "deportes", "sport", "motorsport", "red bull", "world poker", "wpt", "billar", "tennis", "golf", "trace sport", "fuel tv", "hard knocks", "pbr", "glory", "top gear", "fifa+", "wwe", "boxing", "rugby", "cricket", "racing", "f1", "formula", "beIN", "dazn", "sky sports")),
    ("Noticias", ("actualidad", "cnn", "euronews", "news", "noticias", "bloomberg", "reuters", "france 24", "dw", "africanews", "ticker", "bbc", "sky news", "gb news", "talktv", "cnbc", "al jazeera", "lbc")),
    ("Documentales y Estilo", ("historia", "crimen", "true crime", "paranormal", "alien", "animales", "nature", "cocina", "diseño", "el mueble", "motor", "gasolina", "space", "cazasubastas", "ciudadanos", "vestido", "fiebre del jade", "documental", "travel", "viajes", "fashion", "hola", "hello", "gusto", "tastemade", "bon appétit", "waterbear", "love nature", "wild", "ideas en 5 minutos", "wonder", "history", "crime", "mystery", "forensic", "discovery", "national geographic", "smithsonian", "inside", "antique", "homes", "garden", "food", "cooking", "jamie oliver", "gordon ramsay", "kitchen")),
    ("Comedia y Reality", ("comedia", "south park", "mtv", "gipsy", "alaska", "top model", "verguenza", "vergüenza", "catfish", "dating", "jerseys", "teen mom", "embarazada", "failarmy", "just for laughs", "people are awesome", "pet collective", "reality", "crimen e investigación", "comedy", "stand up", "britain's got", "x factor", "love island", "hell's kitchen", "storage", "pawn", "judy", "dr. phil")),
    ("Música", ("metal", "music", "música", "rock", "hits", "qwest", "stingray", "clubbing", "deluxe", "trace urban", "trace latina", "vevo", "now 70s", "now 80s", "now 90s", "now rock", "kerrang", "kiss", "magic", "box hits")),
]

def detect_category(name, orig_extinf):
    low = name.lower()
    for cat, keywords in CATEGORY_RULES:
        if any(kw in low for kw in keywords):
            return cat
    grp_match = re.search(r'group-title="([^"]*)"', orig_extinf)
    if grp_match and grp_match.group(1).strip():
        g = grp_match.group(1).strip().split(";")[0]
        translations = {
            "Movies": "Cine",
            "Series": "Series",
            "Kids": "Infantil y Anime",
            "Animation": "Infantil y Anime",
            "Sports": "Deportes",
            "News": "Noticias",
            "Documentary": "Documentales y Estilo",
            "Lifestyle": "Documentales y Estilo",
            "Comedy": "Comedia y Reality",
            "Entertainment": "Comedia y Reality",
            "Music": "Música",
        }
        return translations.get(g, "Series")
    return "Series"

def strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")

def normalize_name(name):
    cleaned = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name)
    cleaned = re.sub(r"^(pluto|rakuten|samsung)\s*(tv\s*(plus\s*)?)?", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+de\s+(pluto|rakuten)\s*tv$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+(spain|españa|espana|es|uk|gb)$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(el|la|los|las|the)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = strip_accents(cleaned.lower())
    return re.sub(r"[^a-z0-9]", "", cleaned)

def get_quality_score(raw_name, extinf):
    text = f"{raw_name} {extinf}".lower()
    if "2160p" in text or "4k" in text:
        return 2160
    if "1080p" in text or "fhd" in text or "@hd" in text:
        return 1080
    if "720p" in text or "hd" in text:
        return 720
    if "576p" in text:
        return 576
    if "540p" in text:
        return 540
    if "480p" in text:
        return 480
    if "360p" in text:
        return 360
    if "240p" in text or "low" in text or "@sd" in text:
        return 240
    # Sin etiqueta explícita suele ser el stream adaptativo maestro (720p/1080p)
    return 800

def download_file(url_list, dest_path):
    if isinstance(url_list, str):
        url_list = [url_list]
    for url in url_list:
        try:
            headers = dict(BROWSER_HEADERS)
            if "i.mjh.nz" in url:
                headers["Referer"] = "https://i.mjh.nz/"
            req = urllib.request.Request(url, headers=headers)
            data = urllib.request.urlopen(req, timeout=60).read()
            xml_bytes = gzip.decompress(data)
            if b"<programme" in xml_bytes and b"<channel" in xml_bytes:
                with open(dest_path, "wb") as f:
                    f.write(data)
                print(f"OK descargado {dest_path} desde {url}")
                return True
        except Exception as e:
            print(f"Aviso descargando {url}: {e}")
    return False

def parse_xml_gz(gz_path, prefer_lang=None):
    if not gz_path or not os.path.exists(gz_path):
        return None, {}, {}
    try:
        with open(gz_path, "rb") as f:
            xml_bytes = gzip.decompress(f.read())
        root = ET.fromstring(xml_bytes)

        prog_counts = {}
        title_to_cid = {}
        for p in root.findall("programme"):
            cid = p.attrib.get("channel", "")
            if cid:
                prog_counts[cid] = prog_counts.get(cid, 0) + 1
                t_el = p.find("title")
                if t_el is not None and t_el.text:
                    tnorm = normalize_name(t_el.text)
                    if len(tnorm) >= 4 and tnorm not in title_to_cid:
                        title_to_cid[tnorm] = cid

        active_map = {}
        logo_map = {}
        cid_to_logo = {}
        for ch in root.findall("channel"):
            cid = ch.attrib.get("id", "")
            is_preferred = True
            if prefer_lang == "es":
                cid_low = cid.lower()
                is_preferred = (".es" in cid_low or "spain" in cid_low or "_es" in cid_low)
            elif prefer_lang == "uk":
                cid_low = cid.lower()
                is_preferred = (".uk" in cid_low or ".gb" in cid_low or "uk" in cid_low)

            icon_el = ch.find("icon")
            logo = icon_el.attrib.get("src", "") if icon_el is not None else ""
            if cid and logo:
                cid_to_logo[cid] = logo
            count = prog_counts.get(cid, 0)
            for dn in ch.findall("display-name"):
                if dn.text and cid:
                    norm = normalize_name(dn.text)
                    if logo and (norm not in logo_map or is_preferred):
                        logo_map[norm] = logo
                    if count > 0:
                        score = count + (100000 if is_preferred else 0)
                        if norm not in active_map or score > active_map[norm]["score"]:
                            active_map[norm] = {"id": cid, "logo": logo, "count": count, "score": score}

        for tnorm, cid in title_to_cid.items():
            if tnorm not in active_map and prog_counts.get(cid, 0) > 0:
                active_map[tnorm] = {"id": cid, "logo": cid_to_logo.get(cid, ""), "count": prog_counts[cid], "score": prog_counts[cid]}

        return root, active_map, logo_map
    except Exception as e:
        print(f"Error leyendo {gz_path}: {e}")
        return None, {}, {}

def lookup_value(raw_name, target_map):
    norm = normalize_name(raw_name)
    if not norm or not target_map:
        return None
    keys = list(target_map.keys())

    if norm in target_map:
        return target_map[norm]

    for alias in MANUAL_ALIASES.get(norm, []):
        if alias in target_map:
            return target_map[alias]
        for k in keys:
            if alias in k or k in alias:
                return target_map[k]

    if len(norm) >= 4:
        for k in keys:
            if len(k) >= 4 and (norm in k or k in norm):
                return target_map[k]

    close = difflib.get_close_matches(norm, keys, n=1, cutoff=0.72)
    if close:
        return target_map[close[0]]

    return None

def load_blacklist():
    try:
        with open("blacklist.txt", "r", encoding="utf-8") as f:
            return [line.strip().lower() for line in f if line.strip() and not line.startswith("#")]
    except FileNotFoundError:
        return []

def build_multi_source_epg(source_roots, channel_assignments, out_epg):
    new_root = ET.Element("tv")
    channels_by_src = {}
    for src_name, root in source_roots.items():
        if root is not None:
            channels_by_src[src_name] = {ch.attrib.get("id", ""): ch for ch in root.findall("channel")}
        else:
            channels_by_src[src_name] = {}

    now_utc = datetime.now(timezone.utc)
    min_str = (now_utc - timedelta(hours=6)).strftime("%Y%m%d%H%M%S")
    max_str = (now_utc + timedelta(hours=48)).strftime("%Y%m%d%H%M%S")

    old_to_epg_id = {}
    for ch_num, info in channel_assignments.items():
        old_cid = info["old_cid"]
        source = info["source"]
        epg_id = info["epg_id"]
        old_to_epg_id[(source, old_cid)] = epg_id

        src_ch = channels_by_src.get(source, {}).get(old_cid)
        new_ch = ET.SubElement(new_root, "channel", {"id": epg_id})
        dn = ET.SubElement(new_ch, "display-name")
        dn.text = info["name"]
        if src_ch is not None:
            icon = src_ch.find("icon")
            if icon is not None and icon.attrib.get("src"):
                ET.SubElement(new_ch, "icon", {"src": icon.attrib["src"]})

    for src_name, root in source_roots.items():
        if root is None:
            continue
        for prog in root.findall("programme"):
            key = (src_name, prog.attrib.get("channel", ""))
            if key in old_to_epg_id:
                start_t = prog.attrib.get("start", "")[:14]
                if min_str <= start_t <= max_str:
                    new_prog = ET.fromstring(ET.tostring(prog, encoding="utf-8"))
                    new_prog.attrib["channel"] = old_to_epg_id[key]
                    new_root.append(new_prog)

    xml_out = ET.tostring(new_root, encoding="utf-8", xml_declaration=True)
    with gzip.open(out_epg, "wb") as f:
        f.write(xml_out)

def process_playlist(filename, cfg, blacklist, ripper_data):
    req = urllib.request.Request(cfg["url"], headers=BROWSER_HEADERS)
    raw_lines = urllib.request.urlopen(req, timeout=30).read().decode("utf-8").splitlines()

    prefer_lang = "es" if filename == "es_rakuten.m3u" else None
    base_root, base_active, base_logos = parse_xml_gz(cfg.get("raw_epg"), prefer_lang=prefer_lang)
    rip_root, rip_active, rip_logos = ripper_data if cfg.get("use_ripper_fallback") else (None, {}, {})
    prefix = cfg.get("id_prefix", "ch")

    output = [f'#EXTM3U url-tvg="{cfg["epg"]}" x-tvg-url="{cfg["epg"]}"']
    seen_names = set()
    seen_urls = set()
    channel_assignments = {}
    ch_counter = 1

    i = 0
    while i < len(raw_lines):
        line = raw_lines[i].strip()
        if line.startswith("#EXTINF"):
            extinf = line
            url = raw_lines[i + 1].strip() if i + 1 < len(raw_lines) else ""
            i += 2

            if not url or url in seen_urls:
                continue

            extinf_lower = extinf.lower()
            raw_name = extinf.split(",")[-1].strip()
            clean_name = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", raw_name).strip()
            base_name = clean_name.lower()

            if cfg.get("filter_latam"):
                if any(marker in extinf_lower for marker in LATAM_MARKERS):
                    continue

            if any(b in base_name or b in extinf_lower for b in blacklist):
                continue

            if base_name in seen_names:
                continue

            ch_num = str(ch_counter)
            ch_counter += 1
            epg_id = f"{prefix}_{ch_num}"
            category = detect_category(clean_name, extinf)

            match = lookup_value(clean_name, base_active)
            source_tag = "base"
            logo = lookup_value(clean_name, base_logos)

            if not match and rip_active:
                fb = lookup_value(clean_name, rip_active)
                if fb:
                    match = fb
                    source_tag = "rip"
                    if not logo:
                        logo = lookup_value(clean_name, rip_logos)

            if match and (base_root is not None or rip_root is not None):
                channel_assignments[ch_num] = {
                    "old_cid": match["id"],
                    "source": source_tag,
                    "name": clean_name,
                    "epg_id": epg_id,
                }

            orig_logo_match = re.search(r'tvg-logo="([^"]*)"', extinf)
            orig_logo = orig_logo_match.group(1) if orig_logo_match else ""
            final_logo = logo if logo else (match.get("logo", "") if match else orig_logo)

            attrs = f' tvg-id="{epg_id}" tvg-name="{clean_name}" tvg-chno="{ch_num}" group-title="{category}"'
            if final_logo:
                attrs += f' tvg-logo="{final_logo}"'

            extinf = f"#EXTINF:-1{attrs},{clean_name}"

            seen_names.add(base_name)
            seen_urls.add(url)
            output.append(extinf)
            output.append(url)
        else:
            i += 1

    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(output) + "\n")

    out_epg = cfg.get("out_epg")
    if out_epg and (base_root is not None or rip_root is not None):
        try:
            build_multi_source_epg({"base": base_root, "rip": rip_root}, channel_assignments, out_epg)
        except Exception as e:
            print(f"Error generando {out_epg}: {e}")

def process_uk_combined(cfg, blacklist):
    pluto_root, pluto_active, pluto_logos = parse_xml_gz("raw_uk_pluto.xml.gz", prefer_lang="uk")
    samsung_root, samsung_active, samsung_logos = parse_xml_gz("raw_uk_samsung.xml.gz", prefer_lang="uk")
    rip_root, rip_active, rip_logos = parse_xml_gz("raw_uk_ripper.xml.gz", prefer_lang="uk")
    rak_root, rak_active, rak_logos = parse_xml_gz("raw_rakuten.xml.gz", prefer_lang="uk")

    candidates = {}
    seen_urls = set()

    for label, stream_url in cfg["streams"]:
        try:
            req = urllib.request.Request(stream_url, headers=BROWSER_HEADERS)
            raw_lines = urllib.request.urlopen(req, timeout=30).read().decode("utf-8").splitlines()
        except Exception as e:
            print(f"Aviso descargando {label}: {e}")
            continue

        i = 0
        while i < len(raw_lines):
            line = raw_lines[i].strip()
            if line.startswith("#EXTINF"):
                extinf = line
                url = raw_lines[i + 1].strip() if i + 1 < len(raw_lines) else ""
