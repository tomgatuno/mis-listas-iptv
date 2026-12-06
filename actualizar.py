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

# Palabras clave / alias para emparejar canales con distinto nombre en Pluto España
KEYWORDS_MAP = {
    "zodiaco": ["zodiaco", "saintseiya", "anime"],
    "saintseiya": ["zodiaco", "saintseiya", "anime"],
    "tortugas": ["tortugas", "tmnt"],
    "murdoch": ["murdoch"],
    "pitufos": ["pitufos", "smurfs"],
    "gipsy": ["gipsy"],
    "icarly": ["icarly"],
    "jade": ["jade"],
    "reinoinfantil": ["reinoinfantil"],
    "historiayvida": ["historiayvida", "historia"],
    "fifa": ["fifa"],
    "lupin": ["lupin"],
    "medium": ["medium"],
    "junior": ["junior"],
}

def strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")

def normalize_name(name):
    cleaned = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name)
    cleaned = re.sub(r"^pluto\s*tv\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(el|la|los|las)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = strip_accents(cleaned.lower())
    return re.sub(r"[^a-z0-9]", "", cleaned)

def download_epgs():
    for out_file, url in EPG_MIRRORS.items():
        try:
            req = urllib.request.Request(url, headers=BROWSER_HEADERS)
            data = urllib.request.urlopen(req, timeout=30).read()
            with open(out_file, "wb") as f:
                f.write(data)
        except Exception as e:
            print(f"Aviso descargando {out_file}: {e}")

def build_channel_map(gz_path):
    if not gz_path:
        return {}
    try:
        with open(gz_path, "rb") as f:
            xml_bytes = gzip.decompress(f.read())
        root = ET.fromstring(xml_bytes)
        mapping = {}
        for ch in root.findall("channel"):
            cid = ch.attrib.get("id", "")
            for dn in ch.findall("display-name"):
                if dn.text and cid:
                    mapping[normalize_name(dn.text)] = cid
        print(f"[{gz_path}] Canales cargados en XML: {len(mapping)}")
        return mapping
    except Exception as e:
        print(f"Error leyendo {gz_path}: {e}")
        return {}

def find_best_id(norm_name, epg_map):
    if not norm_name or not epg_map:
        return None
    if norm_name in epg_map:
        return epg_map[norm_name]

    # Buscar por palabras clave / alias
    for trigger, targets in KEYWORDS_MAP.items():
        if trigger in norm_name:
            for target in targets:
                for xml_name, cid in epg_map.items():
                    if target in xml_name:
                        return cid

    # Búsqueda por contención mutua (mínimo 5 caracteres)
    if len(norm_name) >= 5:
        for xml_name, cid in epg_map.items():
            if len(xml_name) >= 5 and (norm_name in xml_name or xml_name in norm_name):
                return cid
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
    epg_map = build_channel_map(cfg.get("local_epg"))

    output = [f'#EXTM3U x-tvg-url="{cfg["epg"]}"']
    seen_names = set()
    seen_urls = set()
    matched_count = 0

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

            matched_id = find_best_id(normalize_name(name), epg_map)
            if matched_id:
                matched_count += 1
                if 'tvg-id="' in extinf:
                    extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{matched_id}"', extinf)
                else:
                    extinf = extinf.replace("#EXTINF:-1", f'#EXTINF:-1 tvg-id="{matched_id}"', 1)
            elif epg_map:
                # Si usamos el XML propio de Pluto y este canal no existe en él, vaciamos tvg-id para evitar guías falsas
                extinf = re.sub(r'tvg-id="[^"]*"', 'tvg-id=""', extinf)

            seen_names.add(base_name)
            seen_urls.add(url)
            output.append(extinf)
            output.append(url)
        else:
            i += 1

    print(f"[{filename}] Total canales: {len(seen_names)} | Con EPG emparejado: {matched_count}")
    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(output) + "\n")

if __name__ == "__main__":
    download_epgs()
    bl = load_blacklist()
    for fname, config in SOURCES.items():
        clean_playlist(fname, config, bl)
