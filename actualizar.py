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
    "es_pluto": "https://i.mjh.nz/PlutoTV/es.xml.gz",
    "uk_pluto": "https://i.mjh.nz/PlutoTV/gb.xml.gz",
    "es_ripper": "https://epgshare01.online/epgshare01/epg_ripper_ES1.xml.gz",
}

SOURCES = {
    "es_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/es_pluto_epg.xml.gz",
        "raw_epg": "raw_es_pluto.xml.gz",
        "out_epg": "es_pluto_epg.xml.gz",
        "use_ripper_fallback": True,
        "filter_latam": True,
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/es_pluto_epg.xml.gz",
        "raw_epg": None,
        "out_epg": None,
        "use_ripper_fallback": False,
        "filter_latam": True,
    },
    "uk_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/uk_pluto_epg.xml.gz",
        "raw_epg": "raw_uk_pluto.xml.gz",
        "out_epg": "uk_pluto_epg.xml.gz",
        "use_ripper_fallback": False,
        "filter_latam": False,
    },
    "uk_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
        "epg": "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
        "raw_epg": None,
        "out_epg": None,
        "use_ripper_fallback": False,
        "filter_latam": False,
    },
    "uk_samsung.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_samsung.m3u",
        "epg": "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
        "raw_epg": None,
        "out_epg": None,
        "use_ripper_fallback": False,
        "filter_latam": False,
    },
}

LATAM_MARKERS = (
    ".mx@", ".ar@", ".cl@", ".co@", ".pe@", ".ve@", ".ec@", ".uy@", ".br@", ".us@",
    "@latam", "@mexico", "@argentina", "(latam)", "[latam]"
)

MANUAL_ALIASES = {
    "loscaballerosdelzodiaco": ["saintseiya", "caballerosdelzodiaco", "anime"],
    "caballerosdelzodiaco": ["saintseiya", "caballerosdelzodiaco", "anime"],
    "lastortugasninja": ["tortugasninja", "tmnt"],
    "losgipsykings": ["gipsykings"],
    "lospitufos": ["pitufos", "smurfs"],
    "losmisteriosdemurdoch": ["misteriosdemurdoch", "murdoch"],
}

def strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")

def normalize_name(name):
    cleaned = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name)
    cleaned = re.sub(r"^pluto\s*tv\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+de\s+pluto\s*tv$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(el|la|los|las)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = strip_accents(cleaned.lower())
    return re.sub(r"[^a-z0-9]", "", cleaned)

def download_file(url, dest_path):
    try:
        headers = dict(BROWSER_HEADERS)
        if "i.mjh.nz" in url:
            headers["Referer"] = "https://i.mjh.nz/"
        req = urllib.request.Request(url, headers=headers)
        data = urllib.request.urlopen(req, timeout=60).read()
        gzip.decompress(data)
        with open(dest_path, "wb") as f:
            f.write(data)
        print(f"OK descargando {dest_path} ({len(data)} bytes)")
        return True
    except Exception as e:
        print(f"Aviso descargando {dest_path}: {e}")
        return False

def parse_xml_gz(gz_path):
    if not gz_path or not os.path.exists(gz_path):
        return None, {}, set()
    try:
        with open(gz_path, "rb") as f:
            xml_bytes = gzip.decompress(f.read())
        root = ET.fromstring(xml_bytes)
        channels_with_progs = {p.attrib.get("channel", "") for p in root.findall("programme")}
        mapping = {}
        for ch in root.findall("channel"):
            cid = ch.attrib.get("id", "")
            icon_el = ch.find("icon")
            logo = icon_el.attrib.get("src", "") if icon_el is not None else ""
            has_progs = cid in channels_with_progs
            for dn in ch.findall("display-name"):
                if dn.text and cid:
                    norm = normalize_name(dn.text)
                    if norm not in mapping or (has_progs and not mapping[norm]["has_progs"]):
                        mapping[norm] = {"id": cid, "logo": logo, "has_progs": has_progs}
        return root, mapping, channels_with_progs
    except Exception as e:
        print(f"Error leyendo {gz_path}: {e}")
        return None, {}, set()

def find_best_match(raw_name, epg_map, xml_keys):
    norm = normalize_name(raw_name)
    if not norm or not epg_map:
        return None
    if norm in epg_map:
        return epg_map[norm]

    for alias in MANUAL_ALIASES.get(norm, []):
        if alias in epg_map:
            return epg_map[alias]
        for k in xml_keys:
            if alias in k:
                return epg_map[k]

    if len(norm) >= 4:
        for k in xml_keys:
            if len(k) >= 4 and (norm in k or k in norm):
                return epg_map[k]

    close = difflib.get_close_matches(norm, xml_keys, n=1, cutoff=0.75)
    if close:
        return epg_map[close[0]]

    return None

def load_blacklist():
    try:
        with open("blacklist.txt", "r", encoding="utf-8") as f:
            return [line.strip().lower() for line in f if line.strip() and not line.startswith("#")]
    except FileNotFoundError:
        return []

def process_playlist(filename, cfg, blacklist, ripper_data):
    req = urllib.request.Request(cfg["url"], headers=BROWSER_HEADERS)
    raw_lines = urllib.request.urlopen(req, timeout=30).read().decode("utf-8").splitlines()

    base_root, base_map, _ = parse_xml_gz(cfg.get("raw_epg"))
    base_keys = list(base_map.keys())

    rip_root, rip_map, _ = ripper_data if cfg.get("use_ripper_fallback") else (None, {}, set())
    rip_keys = list(rip_map.keys())

    output = [f'#EXTM3U x-tvg-url="{cfg["epg"]}"']
    seen_names = set()
    seen_urls = set()
    extra_cids_needed = set()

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
            name = extinf.split(",")[-1].strip()
            base_name = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name).strip().lower()

            if cfg.get("filter_latam"):
                if any(marker in extinf_lower for marker in LATAM_MARKERS):
                    continue

            if any(b in name.lower() or b in extinf_lower for b in blacklist):
                continue

            if base_name in seen_names:
                continue

            match = find_best_match(name, base_map, base_keys)
            # Si no está en es.xml.gz o no tiene programas ahí, buscar en epg_ripper_ES1.xml.gz
            if (not match or not match["has_progs"]) and rip_map:
                fb = find_best_match(name, rip_map, rip_keys)
                if fb and fb["has_progs"]:
                    logo = match["logo"] if (match and match["logo"]) else fb["logo"]
                    match = {"id": fb["id"], "logo": logo, "has_progs": True}
                    extra_cids_needed.add(fb["id"])

            if match:
                cid = match["id"]
                logo = match["logo"]
                if 'tvg-id="' in extinf:
                    extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf)
                else:
                    extinf = extinf.replace("#EXTINF:-1", f'#EXTINF:-1 tvg-id="{cid}"', 1)

                if logo:
                    if 'tvg-logo="' in extinf:
                        extinf = re.sub(r'tvg-logo="[^"]*"', f'tvg-logo="{logo}"', extinf)
                    else:
                        extinf = extinf.replace("#EXTINF:-1", f'#EXTINF:-1 tvg-logo="{logo}"', 1)

            seen_names.add(base_name)
            seen_urls.add(url)
            output.append(extinf)
            output.append(url)
        else:
            i += 1

    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(output) + "\n")

    out_epg = cfg.get("out_epg")
    if out_epg and base_root is not None:
        if extra_cids_needed and rip_root is not None:
            existing_cids = {ch.attrib.get("id", "") for ch in base_root.findall("channel")}
            for ch in rip_root.findall("channel"):
                cid = ch.attrib.get("id", "")
                if cid in extra_cids_needed and cid not in existing_cids:
                    base_root.append(ch)
            for prog in rip_root.findall("programme"):
                if prog.attrib.get("channel", "") in extra_cids_needed:
                    base_root.append(prog)
            print(f"[{out_epg}] Rellenados {len(extra_cids_needed)} canales desde epg_ripper_ES1.xml.gz")

        xml_out = ET.tostring(base_root, encoding="utf-8", xml_declaration=True)
        with gzip.open(out_epg, "wb") as f:
            f.write(xml_out)

    if cfg.get("raw_epg") and os.path.exists(cfg["raw_epg"]):
        os.remove(cfg["raw_epg"])

if __name__ == "__main__":
    download_file(EPG_URLS["es_pluto"], "raw_es_pluto.xml.gz")
    download_file(EPG_URLS["uk_pluto"], "raw_uk_pluto.xml.gz")
    download_file(EPG_URLS["es_ripper"], "raw_es_ripper.xml.gz")

    ripper_data = parse_xml_gz("raw_es_ripper.xml.gz")
    bl = load_blacklist()

    for fname, config in SOURCES.items():
        process_playlist(fname, config, bl, ripper_data)

    if os.path.exists("raw_es_ripper.xml.gz"):
        os.remove("raw_es_ripper.xml.gz")
