#!/usr/bin/env bash
#
# download_raw_data.sh — fetch every automatable raw input for the full pipeline.
#
# Covers the three manual sources that have stable direct URLs:
#   1. 22 Destatis Zensus 2022 grid ZIPs   -> data/raw/destatis/
#   2. BKG VG250 GeoPackage                -> data/raw/vg250/DE_VG250.gpkg
#   3. BBSR RegioStaR reference workbook   -> data/raw/regiostar/
#
# NOT covered (no anonymous download exists — see the note at the end):
#   4. GENESIS 1000A-2027 Gemeinde CSV     -> data/raw/genesis/
#
# The 480 z22data parquet files are NOT fetched here either: the pipeline's
# `merge` stage downloads them itself into data/raw/z22/.
#
# Idempotent: files that already exist with non-zero size are skipped.
# Usage:  bash tools/download_raw_data.sh   [--force]
#
# Licence of all fetched data: dl-de/by-2-0 <https://www.govdata.de/dl-de/by-2-0>
#   Census content: © Statistische Ämter des Bundes und der Länder, Zensus 2022
#   Grid geometry:  © GeoBasis-DE / BKG 2023
set -uo pipefail

FORCE=0
[[ "${1:-}" == "--force" ]] && FORCE=1

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAW="$REPO_ROOT/data/raw"
UA="Mozilla/5.0 (cleancensus raw-data fetch)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

ok=0; skip=0; fail=0

# fetch <url> <destination>
fetch() {
  local url="$1" dest="$2" name; name="$(basename "$dest")"
  if [[ $FORCE -eq 0 && -s "$dest" ]]; then
    printf '  skip  %s (already present)\n' "$name"; ((skip++)); return 0
  fi
  if curl -fL --retry 3 --retry-delay 2 -A "$UA" -o "$dest" "$url" \
       -w "  ok    %{size_download} bytes  $name"$'\n' 2>/dev/null; then
    ((ok++))
  else
    printf '  FAIL  %s\n' "$name"; rm -f "$dest"; ((fail++))
  fi
}

# ---------------------------------------------------------------------------
# 1. Destatis Zensus 2022 grid ZIPs (22)
# ---------------------------------------------------------------------------
# NOTE: .../Publikationen/Downloads-Publikationen/Gitterdaten/ returns 404 for every
# ZIP — it only hosts the datensatzbeschreibung_*.xlsx metadata. This is the real
# host directory, verified 2026-08-20 and 2026-12-15.
DESTATIS_BASE="https://www.destatis.de/static/DE/zensus/gitterdaten"

# Leave these zipped. destatis_csv.py reads CSV members from inside each archive
# and hard-codes the member path per grid level. Filenames must match exactly —
# read_destatis_zip() looks the name up in a dict.
#
# "Typ_des_privaren_..." is Destatis's own typo and is required as-is;
# "Typ_des_privaten_..." is a different, correctly-spelled file. Both are needed.
DESTATIS_ZIPS=(
  # -- the 8 feeding the always-on topics8 stage --
  Familienstand_in_Gitterzellen.zip
  Zensus2022_Energietraeger.zip
  Gebaeude_mit_Wohnraum_nach_ueberwiegender_Heizungsart.zip
  Zensus2022_Groesse_des_privaten_Haushalts_in_Gitterzellen.zip
  Typ_des_privaren_Haushalts_Lebensform.zip
  Wohnungen_nach_Zahl_der_Raeume.zip
  Flaeche_der_Wohnung_10m2_Intervalle.zip
  Zensus2022_Geburtsland_Gruppen_in_Gitterzellen.zip
  # -- tier 1: buildings & dwellings --
  Gebaeude_mit_Wohnraum_nach_Gebaeudetyp_Groesse.zip
  Gebaeude_nach_Anzahl_der_Wohnungen_im_Gebaeude.zip
  Gebaeude_nach_Baujahr_in_Mikrozensus_Klassen.zip
  Gebaeude_mit_Wohnraum_nach_Energietraeger_der_Heizung.zip
  Wohnungen_nach_Gebaeudetyp_Groesse.zip
  Zensus2022_Heizungsart.zip
  # -- tier 2: households & citizenship --
  Seniorenstatus_eines_privaten_Haushalts.zip
  Typ_des_privaten_Haushalts_Familien.zip
  Zensus2022_Staatsangehoerigkeit_in_Gitterzellen.zip
  # -- tier 3: detailed citizenship, religion, families --
  Zensus2022_Staatsangehoerigkeit_Gruppen_in_Gitterzellen.zip
  Zahl_der_Staatsangehoerigkeiten.zip
  Religion.zip
  Groesse_der_Kernfamilie.zip
  Typ_der_Kernfamilie_nach_Kindern.zip
)

echo "[1/3] Destatis grid ZIPs (${#DESTATIS_ZIPS[@]}) -> data/raw/destatis/"
mkdir -p "$RAW/destatis"
for z in "${DESTATIS_ZIPS[@]}"; do
  fetch "$DESTATIS_BASE/$z" "$RAW/destatis/$z"
done

# ---------------------------------------------------------------------------
# 2. BKG VG250 GeoPackage
# ---------------------------------------------------------------------------
# Not the VG250-EW product (with population figures): gemeinde_stage.py wants plain
# VG250, Gebietsstand 01.01, UTM32s. The archive's inner path matches the
# docstring at gemeinde_stage.py:14.
echo "[2/3] BKG VG250 GeoPackage -> data/raw/vg250/"
mkdir -p "$RAW/vg250"
VG250_DEST="$RAW/vg250/DE_VG250.gpkg"
if [[ $FORCE -eq 0 && -s "$VG250_DEST" ]]; then
  echo "  skip  DE_VG250.gpkg (already present)"; ((skip++))
else
  VG250_URL="https://daten.gdz.bkg.bund.de/produkte/vg/vg250_ebenen_0101/2022/vg250_01-01.utm32s.gpkg.ebenen.zip"
  if curl -fL --retry 3 -A "$UA" -o "$TMP/vg250.zip" "$VG250_URL" \
       -w "  ok    %{size_download} bytes  vg250_01-01.utm32s.gpkg.ebenen.zip"$'\n'; then
    unzip -o -q -j "$TMP/vg250.zip" \
      "vg250_01-01.utm32s.gpkg.ebenen/vg250_ebenen_0101/DE_VG250.gpkg" -d "$RAW/vg250/"
    echo "  ok    extracted DE_VG250.gpkg (layer v_vg250_gem, EPSG:25832)"
    ((ok++))
  else
    echo "  FAIL  VG250"; ((fail++))
  fi
fi

# ---------------------------------------------------------------------------
# 3. BBSR RegioStaR reference workbook
# ---------------------------------------------------------------------------
# The workbook lives on the BBSR Referenztabellen download page (the older
# .../Raumtypen2022/raumtypen2022.html page is a 404). Sheet
# "Gemeindereferenz (inkl. Kreise)" carries RS22022 / RSS2022 / RS72022 / RS52022,
# which is what enrich.py:_normalize_bbsr2022 expects.
echo "[3/3] BBSR RegioStaR reference -> data/raw/regiostar/"
mkdir -p "$RAW/regiostar"
BBSR_URL="https://www.bbsr.bund.de/BBSR/DE/forschung/raumbeobachtung/Raumabgrenzungen/downloads/raumgliederungen-referenzen-2022.xlsx?__blob=publicationFile&v=2"
fetch "$BBSR_URL" "$RAW/regiostar/bbsr-referenz-gebietsstand-2022.xlsx"

# ---------------------------------------------------------------------------
# Summary + integrity check
# ---------------------------------------------------------------------------
echo
echo "downloaded=$ok  skipped=$skip  failed=$fail"
echo
echo "Verifying Destatis archives ..."
bad=0
for f in "$RAW"/destatis/*.zip; do
  unzip -tq "$f" >/dev/null 2>&1 || { echo "  CORRUPT: $(basename "$f")"; bad=$((bad+1)); }
done
n_zip=$(ls "$RAW"/destatis/*.zip 2>/dev/null | wc -l | tr -d ' ')
echo "  $n_zip/22 ZIPs present, $bad corrupt"
echo
echo "Run 'python tools/verify_raw_data.py' for a full member-path check."
echo
cat <<'EOF'
STILL MANUAL — GENESIS 1000A-2027 (needed by the `gender` stage, #5 of 12):

  https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027
    -> "Anpassen" -> set the regional level to *Gemeinden* -> download CSV
    -> save as data/raw/genesis/1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv

  The REST API (/api/rest/2020/data/tablefile) rejects anonymous requests with
  HTTP 401; only helloworld/* accepts the GAST user. A free account or the
  browser export are the only routes.

  CHECK THE GEO LEVEL. The default export is Bundesland-level and will NOT work:
  gender_stage.py needs one column per Gemeinde keyed by 12-digit ARS
  (see docs/GENDER_GATE_REPORT.md:9). A Länder-level file fails in
  _build_geo_schema with "Geo header line not found."
EOF
exit $(( fail > 0 ? 1 : 0 ))
