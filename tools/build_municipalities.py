"""Sestaví číselník obcí (config/obce.json) z RÚIAN (ČÚZK ArcGIS REST).

Obsahuje všech ~6 250 obcí ČR (kód, název, okres, kraj, ORP, přibližný střed).
Celá ČR je potřeba k rozlišení obcí stejného jména (Újezdec, Dřínov, …).
U Dřínova (okres Mělník) navíc seznam sousedních obcí (sdílí hranici).

Spouští se ručně (data se mění zřídka):  python tools/build_municipalities.py
"""
import json
import pathlib
import time

import requests

B = "https://ags.cuzk.gov.cz/arcgis/rest/services/RUIAN/MapServer"
ROOT = pathlib.Path(__file__).resolve().parent.parent
S = requests.Session()


def q(layer, where, fields="*", geometry=None, extra=None):
    params = {"where": where, "outFields": fields, "returnGeometry": "false", "f": "json"}
    if geometry:
        params.update(geometry)
    if extra:
        params.update(extra)
    out, offset = [], 0
    while True:
        params["resultOffset"] = offset
        for attempt in range(4):
            try:
                r = S.post(f"{B}/{layer}/query", data=params, timeout=60)
                r.raise_for_status()
                d = r.json()
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(3)
        feats = d.get("features", [])
        out += [f["attributes"] for f in feats]
        if not d.get("exceededTransferLimit"):
            return out
        offset += len(feats)


def _centroids():
    """Přibližné středy obcí (průměr bodů zjednodušené hranice, WGS84)."""
    out = {}
    for okres in q(15, "1=1", "kod"):
        d = S.post(f"{B}/12/query", data={
            "where": f"okres={okres['kod']}", "outFields": "kod", "returnGeometry": "true",
            "maxAllowableOffset": "0.005", "geometryPrecision": "4", "outSR": "4326", "f": "json"}, timeout=120).json()
        for f in d.get("features", []):
            pts = [p for r in f["geometry"]["rings"] for p in r]
            out[f["attributes"]["kod"]] = (round(sum(p[1] for p in pts) / len(pts), 4),
                                           round(sum(p[0] for p in pts) / len(pts), 4))
    return out


def _kraj_name(n):
    return {"Hlavní město Praha": "Praha", "Kraj Vysočina": "Vysočina"}.get(n, n.replace(" kraj", ""))


def main():
    kraje = {k["kod"]: _kraj_name(k["nazev"]) for k in q(17, "1=1", "kod,nazev")}
    okresy = {o["kod"]: o for o in q(15, "1=1", "kod,nazev,vusc")}
    orp = {o["kod"]: o["nazev"] for o in q(14, "1=1", "kod,nazev")}
    pou = {p["kod"]: p for p in q(13, "1=1", "kod,orp")}
    obce = q(12, "1=1", "kod,nazev,okres,pou")
    stredy = _centroids()

    result = []
    for o in obce:
        ok = okresy.get(o["okres"])
        p = pou.get(o["pou"])
        if not ok:   # Praha nemá okres v RÚIAN – obec = kraj
            ok = {"nazev": "Praha", "vusc": 19}
        lat, lon = stredy.get(o["kod"], (None, None))
        result.append({
            "kod": o["kod"], "nazev": o["nazev"], "okres": ok["nazev"],
            "kraj": kraje.get(ok["vusc"], ""), "orp": orp.get(p["orp"]) if p else None,
            "lat": lat, "lon": lon,
        })
    result.sort(key=lambda x: (x["kraj"], x["okres"], x["nazev"]))

    # Sousedé Dřínova (okres Mělník): obce, jejichž hranice se dotýká
    drinov = next(o for o in result if o["nazev"] == "Dřínov" and o["okres"] == "Mělník")
    geom = S.post(f"{B}/12/query", data={"where": f"kod={drinov['kod']}", "returnGeometry": "true",
                                          "outFields": "kod", "f": "json"}, timeout=60).json()
    g = geom["features"][0]["geometry"]
    sr = geom.get("spatialReference", {})
    g["spatialReference"] = sr
    sousede = q(12, f"kod<>{drinov['kod']}", "kod,nazev", geometry={
        "geometry": json.dumps(g), "geometryType": "esriGeometryPolygon",
        "spatialRel": "esriSpatialRelIntersects", "inSR": json.dumps(sr)})
    drinov["sousede"] = sorted(s["nazev"] for s in sousede)

    # Katastrální území s víceslovným názvem odlišným od obce („Záluží u Litvínova“ -> Litvínov).
    # Rozpoznávání podle nich přiřadí zmínku „k. ú. …“ správné obci.
    jmena = {o["kod"]: o["nazev"] for o in result}
    katastry = sorted([k["nazev"], k["obec"]] for k in q(7, "1=1", "nazev,obec")
                      if " " in k["nazev"] and k["nazev"] != jmena.get(k["obec"]) and k["obec"] in jmena)
    (ROOT / "config" / "katastry.json").write_text(json.dumps(katastry, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(katastry), "katastrálních území s odlišným názvem")

    (ROOT / "config" / "obce.json").write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(result), "obcí; sousedé Dřínova:", drinov["sousede"], "ORP:", drinov["orp"])


if __name__ == "__main__":
    main()
