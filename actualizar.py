import re
import urllib.request

SOURCES = {
    "es_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_pluto.m3u",
        "epg": "https://epg.kanya.io/es/guide.xml.gz",
        "pluto": True,
        "only_spain": True,
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://epg.kanya.io/es/guide.xml.gz",
        "pluto": False,
        "only_spain": True,
    },
    "uk_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_pluto.m3u",
        "epg": "https://epg.kanya.io/uk/guide.xml.gz",
        "pluto": True,
        "only_spain": False,
    },
    "uk_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
        "epg": "https://epg.kanya.io/uk/guide.xml.gz",
        "pluto": False,
        "only_spain": False,
    },
    "uk_samsung.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_samsung.m3u",
        "epg": "https://epg.kanya.io/uk/guide.xml.gz",
        "pluto": False,
        "only_spain": False,
    },
}

LATAM_US_MARKERS = (
    ".us@", ".mx@", ".ar@", ".cl@", ".co@", ".pe@", ".ve@", ".ec@", ".uy@", ".br@",
    "@us", "@latam", "@mexico", "@argentina", "(latam)", "[latam]"
)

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
            url = raw_lines[i + 1].strip() if i + 1 < len(raw_lines) else ""
            i += 2

            if not url or url in seen_urls:
                continue

            extinf_lower = extinf.lower()
            name = extinf.split(",")[-1].strip()
            base_name = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name).strip().lower()

            if cfg.get("only_spain"):
                if any(marker in extinf_lower for marker in LATAM_US_MARKERS):
                    continue

            if any(b in name.lower() or b in extinf_lower for b in blacklist):
                continue

            if base_name in seen_names:
                continue

            if cfg["pluto"] and 'tvg-id=""' in extinf:
                match = re.search(r"plu-([a-f0-9]+)\.m3u8", url)
                if match:
                    extinf = extinf.replace('tvg-id=""', f'tvg-id="{match.group(1)}"', 1)

            seen_names.add(base_name)
            seen_urls.add(url)
            output.append(extinf)
            output.append(url)
        else:
            i += 1

    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(output) + "\n")

if __name__ == "__main__":
    bl = load_blacklist()
    for fname, config in SOURCES.items():
        clean_playlist(fname, config, bl)
