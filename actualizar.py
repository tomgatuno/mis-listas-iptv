import gzip
import re
import urllib.request
import xml.etree.ElementTree as ET

SOURCES = {
    "es_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/es.xml.gz,https://epg.kanya.io/es/guide.xml.gz",
        "pluto_xml": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/es.xml.gz",
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://epg.kanya.io/es/guide.xml.gz",
        "pluto_xml": None,
    },
    "uk_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/gb.xml.gz,https://epg.kanya.io/uk/guide.xml.gz",
        "pluto_xml": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/gb.xml.gz",
    },
    "uk_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
        "epg": "https://epg.kanya.io/uk/guide.xml.gz",
        "pluto_xml": None,
    },
    "uk_samsung.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_samsung.m3u",
        "epg": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/gb.xml.gz,https://epg.kanya.io/uk/guide.xml.gz",
        "pluto_xml": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/gb.xml.gz",
    },
}

def normalize_name(name):
    cleaned = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name)
    cleaned = re.sub(r"^pluto\s*tv\s*", "", cleaned, flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9áéíóúüñ]", "", cleaned.lower())

def load_xml_channel_map(xml_url):
    if not xml_url:
        return {}
    try:
        req = urllib.request.Request(xml_url, headers={"User-Agent": "Mozilla/5.0"})
        compressed = urllib.request.urlopen(req, timeout=30).read()
        xml_data = gzip.decompress(compressed)
        root = ET.fromstring(xml_data)
        channel_map = {}
        for ch in root.findall("channel"):
            ch_id = ch.attrib.get("id", "")
            for dn in ch.findall("display-name"):
                if dn.text and ch_id:
                    channel_map[normalize_name(dn.text)] = ch_id
        return channel_map
    except Exception:
        return {}

def load_blacklist():
    try:
        with open("blacklist.txt", "r", encoding="utf-8") as f:
            return [line.strip().lower() for line in f if line.strip() and not line.startswith("#")]
    except FileNotFoundError:
        return []

def clean_playlist(filename, cfg, blacklist):
    req = urllib.request.Request(cfg["url"], headers={"User-Agent": "Mozilla/5.0"})
    raw_lines = urllib.request.urlopen(req, timeout=30).read().decode("utf-8").splitlines()
    xml_map = load_xml_channel_map(cfg.get("pluto_xml"))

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

            name = extinf.split(",")[-1].strip()
            base_name = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name).strip().lower()

            if any(b in name.lower() or b in extinf.lower() for b in blacklist):
                continue

            if base_name in seen_names:
                continue

            norm = normalize_name(name)
            matched_id = xml_map.get(norm)
            if matched_id:
                if 'tvg-id="' in extinf:
                    extinf = re.sub(r'tvg-id="[^"]*"', f'tvg
