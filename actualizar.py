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
        "prefix": "pluto_es",
        "use_ripper_fallback": True,
        "filter_latam": True,
    },
    "es_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/es_rakuten.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/es_pluto_epg.xml.gz",
        "raw_epg": None,
        "out_epg": None,
        "prefix": None,
        "use_ripper_fallback": False,
        "filter_latam": True,
    },
    "uk_pluto.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_pluto.m3u",
        "epg": "https://raw.githubusercontent.com/tomgatuno/mis-listas-iptv/main/uk_pluto_epg.xml.gz",
        "raw_epg": "raw_uk_pluto.xml.gz",
        "out_epg": "uk_pluto_epg.xml.gz",
        "prefix": "pluto_uk",
        "use_ripper_fallback": False,
        "filter_latam": False,
    },
    "uk_rakuten.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
        "epg": "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
        "raw_epg": None,
        "out_epg": None,
        "prefix": None,
        "use_ripper_fallback": False,
        "filter_latam": False,
    },
    "uk_samsung.m3u": {
        "url": "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_samsung.m3u",
        "epg": "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
        "raw_epg": None,
        "out_epg": None,
        "prefix": None,
        "use_ripper_fallback": False,
        "filter_latam": False,
    },
}

LATAM_MARKERS = (
    ".mx@", ".ar@", ".cl@", ".co@", ".pe@", ".ve@", ".ec@", ".uy@", ".br@", ".us@",
    "@latam", "@mexico", "@argentina", "(latam)", "[latam]"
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
        return True
    except Exception as e:
        print(f"Aviso descargando {dest_path}: {e}")
        return False

def parse_xml_gz(gz_path, id_prefix=None):
    if not gz_path or not os.path.exists(gz_path):
        return None, {}, {}, {}
    try:
        with open(gz_path, "rb") as f:
            xml_bytes = gzip.decompress(f.read())
        root = ET.fromstring(xml_bytes)

        # Si se indica id_prefix, reescribir todos los IDs largos a IDs cortos limpios
        id_remap = {}
        if id_prefix:
            idx = 1
            for ch in root.findall("channel"):
                old_id = ch.attrib.get("id", "")
                if old_id and old_id not in id_remap:
                    new_id = f"{id_prefix}_{idx:03d}"
                    id_remap[old_id] = new_id
                    ch.attrib["id"] = new_id
                    idx += 1
            for p in root.findall("programme"):
                old_c = p.attrib.get("channel", "")
                if old_c in id_remap:
                    p.attrib["channel"] = id_remap[old_c]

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
            icon_el = ch.find("icon")
            logo = icon_el.attrib.get("src", "") if icon_el is not None else ""
            if cid and logo:
                cid_to_logo[cid] = logo
            count = prog_counts.get(cid, 0)
            for dn in ch.findall("display-name"):
                if dn.text and cid:
                    norm = normalize_name(dn.text)
                    if logo and norm not in logo_map:
                        logo_map[norm] = logo
                    if count > 0:
                        if norm not in active_map or count > active_map[norm]["count"]:
                            active_map[norm] = {"id": cid, "logo": logo, "count": count}

        for tnorm, cid in title_to_cid.items():
            if tnorm not in active_map and prog_counts.get(cid, 0) > 0:
                active_map[tnorm] = {"id": cid, "logo": cid_to_logo.get(cid, ""), "count": prog_counts[cid]}

        return root, active_map, logo_map, id_remap
    except Exception as e:
        print(f"Error leyendo {gz_path}: {e}")
        return None, {}, {}, {}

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

def merge_extra_epg(base_root, rip_root, extra_cids, out_epg):
    if extra_cids and rip_root is not None:
        now_utc = datetime.now(timezone.utc)
        min_str = (now_utc - timedelta(hours=6)).strftime("%Y%m%d%H%M%S")
        max_str = (now_utc + timedelta(hours=48)).strftime("%Y%m%d%H%M%S")

        existing_cids = {ch.attrib.get("id", "") for ch in base_root.findall("channel")}
        for ch in rip_root.findall("channel"):
            cid = ch.attrib.get("id", "")
            if cid in extra_cids and cid not in existing_cids:
                base_root.append(ch)

        for prog in rip_root.findall("programme"):
            if prog.attrib.get("channel", "") in extra_cids:
                start_t = prog.attrib.get("start", "")[:14]
                if min_str <= start_t <= max_str:
                    base_root.append(prog)

    xml_out = ET.tostring(base_root, encoding="utf-8", xml_declaration=True)
    with gzip.open(out_epg, "wb") as f:
        f.write(xml_out)

def process_playlist(filename, cfg, blacklist, ripper_data):
    req = urllib.request.Request(cfg["url"], headers=BROWSER_HEADERS)
    raw_lines = urllib.request.urlopen(req, timeout=30).read().decode("utf-8").splitlines()

    base_root, base_active, base_logos, id_remap = parse_xml_gz(cfg.get("raw_epg"), cfg.get("prefix"))
    rip_root, rip_active, rip_logos, _ = ripper_data if cfg.get("use_ripper_fallback") else (None, {}, {}, {})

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

            # Extraer el ID original si existía y mapearlo al ID corto
            orig_id_match = re.search(r'tvg-id="([^"]*)"', extinf)
            orig_id = orig_id_match.group(1) if orig_id_match else ""
            remapped_id = id_remap.get(orig_id, "")

            match = lookup_value(name, base_active)
            logo = lookup_value(name, base_logos)

            if not match and rip_active:
                fb = lookup_value(name, rip_active)
                if fb:
                    match = fb
                    extra_cids_needed.add(fb["id"])
                    if not logo:
                        logo = lookup_value(name, rip_logos)

            final_id = match["id"] if match else (remapped_id if remapped_id else orig_id)
            final_logo = logo if logo else (match.get("logo", "") if match else "")

            attrs = ""
            if final_id:
                attrs += f' tvg-id="{final_id}"'
            if final_logo:
                attrs += f' tvg-logo="{final_logo}"'

            extinf = f"#EXTINF:-1{attrs},{name}"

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
        try:
            merge_extra_epg(base_root, rip_root, extra_cids_needed, out_epg)
        except Exception as e:
            print(f"Error generando {out_epg}: {e}")

    if cfg.get("raw_epg") and os.path.exists(cfg["raw_epg"]):
        os.remove(cfg["raw_epg"])

if __name__ == "__main__":
    download_file(EPG_URLS["es_pluto"], "raw_es_pluto.xml.gz")
    download_file(EPG_URLS["uk_pluto"], "raw_uk_pluto.xml.gz")
    download_file(EPG_URLS["es_ripper"], "raw_es_ripper.xml.gz")

    ripper_data = parse_xml_gz("raw_es_ripper.xml.gz")
    bl = load_blacklist()

    for fname, config in SOURCES.items():
        try:
            process_playlist(fname, config, bl, ripper_data)
        except Exception as e:
            print(f"Error procesando {fname}: {e}")

    if os.path.exists("raw_es_ripper.xml.gz"):
        os.remove("raw_es_ripper.xml.gz")
        
