import re
import urllib.request

SOURCES = {
    "es_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/es.m3u8",
        "epg": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/es.xml.gz",
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://epg.kanya.io/es/guide.xml.gz",
    },
    "uk_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/gb.m3u8",
        "epg": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/PlutoTV/gb.xml.gz",
    },
    "uk_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
        "epg": "https://epg.kanya.io/uk/guide.xml.gz",
    },
    "uk_samsung.m3u": {
        "url": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/gb.m3u8",
        "epg": "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/SamsungTVPlus/gb.xml.gz",
    },
}

def load_blacklist():
    try:
        with open("blacklist.txt", "r", encoding="utf-8") as f:
            return [line.strip().lower() for line in f if line.strip() and not line.startswith("#")]
    except FileNotFoundError:
        return []

def clean_playlist(filename, cfg, blacklist):
    req = urllib.request.Request(cfg["url"], headers={"User-Agent": "Mozilla/5.0"})
    raw_lines = urllib.request.urlopen(req, timeout=30).read().decode("utf-8").splitlines()

    output = [f'#EXTM3U x-tvg-url="{cfg["epg"]}"']
    seen_names = set()
    seen_urls = set()

    i = 0
    while i < len(raw_lines):
        line = raw_lines[i].strip()
        if line.startswith("#EXTINF"):
            extinf = line
            extra_tags = []
            j = i + 1
            while j < len(raw_lines) and raw_lines[j].strip().startswith("#"):
                extra_tags.append(raw_lines[j].strip())
                j += 1
            url = raw_lines[j].strip() if j < len(raw_lines) else ""
            i = j + 1

            if not url or url in seen_urls:
                continue

            name = extinf.split(",")[-1].strip()
            base_name = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name).strip().lower()

            if any(b in name.lower() or b in extinf.lower() for b in blacklist):
                continue

            if base_name in seen_names:
                continue

            seen_names.add(base_name)
            seen_urls.add(url)
            output.append(extinf)
            output.extend(extra_tags)
            output.append(url)
        else:
            i += 1

    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(output) + "\n")

if __name__ == "__main__":
    bl = load_blacklist()
    for fname, config in SOURCES.items():
        clean_playlist(fname, config, bl)
