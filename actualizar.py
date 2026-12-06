import difflib
import gzip
import re
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    "Referer": "https://i.mjh.nz/",
}

EPG_MIRRORS = {
    "es_pluto_epg.xml.gz": "https://i.mjh.nz/PlutoTV/es.xml.gz",
    "uk_pluto_epg.xml.gz": "https://i.mjh.nz/PlutoTV/gb.xml.gz",
}

SOURCES = {
    "es_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/es_pluto_epg.xml.gz",
        "local_epg": "es_pluto_epg.xml.gz",
        "filter_latam": True,
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://epg.kanya.io/es/guide.xml.gz",
        "local_epg": None,
        "filter_latam": True,
    },
    "uk_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/uk_pluto_epg.xml.gz",
        "local_epg": "uk_pluto_epg.xml.gz",
        "filter_latam": False,
    },
    "uk_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
        "epg": "https://epg.kanya.io/uk/guide.xml.gz",
        "local_epg": None,
        "filter_latam": False,
    },
    "uk_samsung.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_samsung.m3u",
        "epg": "https://epg.kanya.io/uk/guide.xml.gz",
        "local_epg": None,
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

def download_epgs():
    for out_file, url in EPG_MIRRORS.items():
        try:
            req = urllib.request.Request(url, headers=BROWSER_HEADERS)
            data = urllib.request.urlopen(req, timeout=30).read()
            # Verificar que es un archivo gzip válido antes de sobrescribir
            gzip.decompress(data)
            with open(out_file, "wb") as f:
                f.write(data)
            print(f"OK descargando {out_file} ({len(data)} bytes)")
        except Exception as e:
            print(f"Aviso descargando {out_file}: {e}")

def build_channel_map(gz_path):
    if not gz_path:
        return {}, []
    try:
        with open(gz_path, "rb") as f:
            xml_bytes = gzip.decompress(f.read())
        root = ET.fromstring(xml_bytes)
        mapping = {}
        for ch in root.findall("channel"):
            cid = ch.attrib.get("id", "")
            icon_el = ch.find("icon")
            logo = icon_el.attrib.get("src", "") if icon_el is not None else ""
            for dn in ch.findall("display-name"):
                if dn.text and cid:
                    norm = normalize_name(dn.text)
                    mapping[norm] = {"id": cid, "logo": logo}
        print(f"[{gz_path}] Canales válidos en XML: {len(mapping)}")
        return mapping, list(mapping.keys())
    except Exception as e:
        print(f"Error leyendo {gz_path}: {e}")
        return {}, []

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

    close = difflib.get_close_matches(norm, xml_keys, n=1, cutoff=0.72)
    if close:
        return epg_map[close[0]]

    return None

def load_blacklist():
    try:
        with open("blacklist.txt", "r", encoding="utf-8") as f:
            return [line.strip().lower() for line in f if line.strip() and not line.startswith("#")]
    except FileNotFoundError:
        return []

def clean_playlist(filename, cfg, blacklist):
    req = urllib.request.Request(cfg["url"], headers=BROWSER_HEADERS)
    raw_lines = urllib.request.urlopen(req, timeout=30).read().decode("utf-8").splitlines()
    epg_map, xml_keys = build_channel_map(cfg.get("local_epg"))

    output = [f'#EXTM3U x-tvg-url="{cfg["epg"]}"']
    seen_names = set()
    seen_urls = set()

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

            match = find_best_match(name, epg_map, xml_keys)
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

if __name__ == "__main__":
    download_epgs()
    bl = load_blacklist()
    for fname, config in SOURCES.items():
        clean_playlist(fname, config, bl)
