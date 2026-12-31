"""Read the 7 Destatis-CSV ZIP supplements not available in z22data, plus a
second registry of topic ZIPs that are partially covered by z22data (categories)
but whose published Insgesamt totals are absent from the z22data mirror.

These 7 Zensus 2022 Gitterzellen topics were not published in the z22data GitHub
mirror (JsLth/z22data) and must be read from the official Destatis CSV ZIPs,
which the user downloads manually from:
  https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/
  _publikationen.html?nn=1391172#1418258

Expected location: data/raw/destatis/<zip-name>.zip   (see Config.destatis_raw_dir)

Column-naming convention (mirrors the notebook-era merge_gitter_level logic):
  {data_col}_{csv_stem_without_Zensus2022_prefix}
  e.g. HH_nurSenioren_Seniorenstatus_eines_privaten_Haushalts_10km-Gitter

'-' (EN DASH, U+2013) is Destatis's suppression marker -- converted to NaN.

werterlaeuternde_Zeichen columns, if present, are dropped.

DESTATIS_TOTALS_ONLY: a second registry for ZIPs whose category columns are
already provided by z22data (so we avoid duplicating them) but whose published
Insgesamt totals are absent from z22data.  Only columns whose names start with
'Insgesamt' are kept from these ZIPs (i.e. GITTER_ID + Insgesamt_* only).

These totals are independent published statistics (NOT the sum of the category
columns, which would be subject to disclosure-control perturbation).  They are
required by the topics8/extend stage.

DESTATIS_FINE_AGES: the table with eleven age groups, which z22data lacks as well.  The merge
reads it for 10 km and 1 km only and only on request (``fine_ages``), because its columns
change the age fit (docs/METHOD.md, "Single ages").  Its 100 m table corrects the ages of the
finished cells (ab90_inputs.load_fine_ages).
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

from cleancensus.logsetup import get_logger

if TYPE_CHECKING:
    import pandas as pd

log = get_logger("destatis")


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

# Each entry:
#   zip_name -> {
#       "csv_names": {level: member_path_inside_zip},
#       "data_cols": [list of data column names in the CSV],
#   }
DESTATIS_TABLES: dict[str, dict] = {
    "Seniorenstatus_eines_privaten_Haushalts.zip": {
        "csv_names": {
            "10km": "Zensus2022_Seniorenstatus_eines_privaten_Haushalts_10km-Gitter.csv",
            "1km":  "Zensus2022_Seniorenstatus_eines_privaten_Haushalts_1km-Gitter.csv",
            "100m": "Zensus2022_Seniorenstatus_eines_privaten_Haushalts_100m-Gitter.csv",
        },
        "data_cols": [
            "Insgesamt_Haushalte",
            "HH_nurSenioren",
            "HH_mitSenioren",
            "HH_ohneSenioren",
        ],
    },
    "Typ_des_privaren_Haushalts_Lebensform.zip": {
        "csv_names": {
            "10km": "Typ_des_privaren_Haushalts_Lebensform/Zensus2022_Typ_priv_HH_Lebensform_10km-Gitter.csv",
            "1km":  "Typ_des_privaren_Haushalts_Lebensform/Zensus2022_Typ_priv_HH_Lebensform_1km-Gitter.csv",
            "100m": "Typ_des_privaren_Haushalts_Lebensform/Zensus2022_Typ_priv_HH_Lebensform_100m-Gitter.csv",
        },
        "data_cols": [
            "Insgesamt_Haushalte",
            "EinpersHH_SingleHH",
            "Ehepaare",
            "EingetrLebensp",
            "NichtehelLebensg",
            "AlleinerzMuetter",
            "AlleinerzVaeter",
            "MehrpersHHohneKernfam",
        ],
    },
    "Typ_des_privaten_Haushalts_Familien.zip": {
        "csv_names": {
            "10km": "Typ_des_privaten_Haushalts_Familien/Zensus2022_Typ_priv_HH_Familie_10km-Gitter.csv",
            "1km":  "Typ_des_privaten_Haushalts_Familien/Zensus2022_Typ_priv_HH_Familie_1km-Gitter.csv",
            "100m": "Typ_des_privaten_Haushalts_Familien/Zensus2022_Typ_priv_HH_Familie_100m-Gitter.csv",
        },
        "data_cols": [
            "Insgesamt_Haushalte",
            "EinpersHH_SingleHH",
            "Paare_ohneKind",
            "Paare_mitKind",
            "Alleinerziehende",
            "MehrpersHHohneKernfam",
        ],
    },
    "Religion.zip": {
        "csv_names": {
            "10km": "Zensus2022_Religion_10km-Gitter.csv",
            "1km":  "Zensus2022_Religion_1km-Gitter.csv",
            "100m": "Zensus2022_Religion_100m-Gitter.csv",
        },
        "data_cols": [
            "Insgesamt_Bevoelkerung",
            "Roemisch_katholisch",
            "Evangelisch",
            "Sonstige_keine_ohneAngabe",
        ],
    },
    "Zahl_der_Staatsangehoerigkeiten.zip": {
        "csv_names": {
            "10km": "Zensus2022_Zahl_der_Staatsangehoerigkeiten_10km-Gitter.csv",
            "1km":  "Zensus2022_Zahl_der_Staatsangehoerigkeiten_1km-Gitter.csv",
            "100m": "Zensus2022_Zahl_der_Staatsangehoerigkeiten_100m-Gitter.csv",
        },
        "data_cols": [
            "Insgesamt_Bevoelkerung",
            "EineStaatsang",
            "Mehrere_deutsch_und_auslaendisch",
            "Mehrere_nur_auslaendisch",
            "Nicht_bekannt",
        ],
    },
    "Groesse_der_Kernfamilie.zip": {
        "csv_names": {
            # Note: Destatis typo -- "Grosse" (not "Groesse") in the actual CSV filename
            "10km": "Groesse_der_Kernfamilie/Zensus2022_Grosse_Kernfamilie_bis6undmehrPers_10km-Gitter.csv",
            "1km":  "Groesse_der_Kernfamilie/Zensus2022_Grosse_Kernfamilie_bis6undmehrPers_1km-Gitter.csv",
            "100m": "Groesse_der_Kernfamilie/Zensus2022_Grosse_Kernfamilie_bis6undmehrPers_100m-Gitter.csv",
        },
        "data_cols": [
            "Insgesamt_Familien",
            "a2Personen",
            "a3Personen",
            "a4Personen",
            "a5Personen",
            "a6Pers_und_mehr",
        ],
    },
    "Typ_der_Kernfamilie_nach_Kindern.zip": {
        "csv_names": {
            "10km": "Typ_der_Kernfamilie_nach_Kindern/Zensus2022_Typ_der_Kernfamilie_nach_Kindern_10km-Gitter.csv",
            "1km":  "Typ_der_Kernfamilie_nach_Kindern/Zensus2022_Typ_der_Kernfamilie_nach_Kindern_1km-Gitter.csv",
            "100m": "Typ_der_Kernfamilie_nach_Kindern/Zensus2022_Typ_der_Kernfamilie_nach_Kindern_100m-Gitter.csv",
        },
        "data_cols": [
            "Insgesamt_Familie",
            "Ehep_ohneKind",
            "Ehep_mind_1Kind_unter18",
            "Ehep_Kinder_ab18",
            "EingetrLP_ohneKind",
            "EingetrLP_mind_1Kind_unter18",
            "EingetrLP_Kinder_ab18",
            "NichtehelLG_ohneKind",
            "NichtehelLG_mind_1Kind_unter18",
            "NichtehelLG_Kinder_ab18",
            "Vater_mind_1Kind_unter18",
            "Vater_Kinder_ab18",
            "Mutter_mind_1Kind_unter18",
            "Mutter_Kinder_ab18",
        ],
    },
}

# ---------------------------------------------------------------------------
# Totals-only supplement registry
# ---------------------------------------------------------------------------

# Each entry:
#   zip_name -> {
#       "csv_names": {level: member_path_inside_zip},
#       "insgesamt_col": the raw column name in the CSV that starts with
#                        "Insgesamt" (only this column is kept from each ZIP).
#   }
# The produced column follows the same T: naming convention:
#   {insgesamt_col}_{csv_stem_without_Zensus2022_prefix}_{level}-Gitter
# For example:
#   Familienstand_in_Gitterzellen.zip, CSV col "Insgesamt_Bevoelkerung",
#   stem "Familienstand" -> "Insgesamt_Bevoelkerung_Familienstand_10km-Gitter"
DESTATIS_TOTALS_ONLY: dict[str, dict] = {
    "Familienstand_in_Gitterzellen.zip": {
        "csv_names": {
            "10km": "Zensus2022_Familienstand_10km-Gitter.csv",
            "1km":  "Zensus2022_Familienstand_1km-Gitter.csv",
            "100m": "Zensus2022_Familienstand_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Bevoelkerung",
    },
    "Zensus2022_Energietraeger.zip": {
        "csv_names": {
            "10km": "Zensus2022_Energietraeger_10km-Gitter.csv",
            "1km":  "Zensus2022_Energietraeger_1km-Gitter.csv",
            "100m": "Zensus2022_Energietraeger_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Energietraeger",
    },
    "Gebaeude_mit_Wohnraum_nach_ueberwiegender_Heizungsart.zip": {
        "csv_names": {
            "10km": "Gebaeude_mit_Wohnraum_nach_ueberwiegender_Heizungsart/Zensus2022_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter.csv",
            "1km":  "Gebaeude_mit_Wohnraum_nach_ueberwiegender_Heizungsart/Zensus2022_Gebaeude_nach_ueberwiegender_Heizungsart_1km-Gitter.csv",
            "100m": "Gebaeude_mit_Wohnraum_nach_ueberwiegender_Heizungsart/Zensus2022_Gebaeude_nach_ueberwiegender_Heizungsart_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Heizungsart",
    },
    "Zensus2022_Groesse_des_privaten_Haushalts_in_Gitterzellen.zip": {
        "csv_names": {
            "10km": "Zensus2022_Groesse_des_privaten_Haushalts_10km-Gitter.csv",
            "1km":  "Zensus2022_Groesse_des_privaten_Haushalts_1km-Gitter.csv",
            "100m": "Zensus2022_Groesse_des_privaten_Haushalts_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Haushalte",
    },
    "Wohnungen_nach_Zahl_der_Raeume.zip": {
        "csv_names": {
            "10km": "Wohnungen_nach_Zahl_der_Raeume/Zensus2022_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter.csv",
            "1km":  "Wohnungen_nach_Zahl_der_Raeume/Zensus2022_Wohnungen_nach_Zahl_der_Raeume_1km-Gitter.csv",
            "100m": "Wohnungen_nach_Zahl_der_Raeume/Zensus2022_Wohnungen_nach_Zahl_der_Raeume_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Wohnungen",
    },
    "Flaeche_der_Wohnung_10m2_Intervalle.zip": {
        "csv_names": {
            "10km": "Flaeche_der_Wohnung_10m2_Intervalle/Zensus2022_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter.csv",
            "1km":  "Flaeche_der_Wohnung_10m2_Intervalle/Zensus2022_Flaeche_der_Wohnung_10m2_Intervalle_1km-Gitter.csv",
            "100m": "Flaeche_der_Wohnung_10m2_Intervalle/Zensus2022_Flaeche_der_Wohnung_10m2_Intervalle_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Wohnungen",
    },
    "Zensus2022_Geburtsland_Gruppen_in_Gitterzellen.zip": {
        "csv_names": {
            "10km": "Zensus2022_Geburtsland_Gruppen_10km-Gitter.csv",
            "1km":  "Zensus2022_Geburtsland_Gruppen_1km-Gitter.csv",
            "100m": "Zensus2022_Geburtsland_Gruppen_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Bevoelkerung",
    },
    "Wohnungen_nach_Gebaeudetyp_Groesse.zip": {
        "csv_names": {
            "10km": "Zensus2022_Wohnung_Gebaeudetyp_Groesse_10km-Gitter.csv",
            "1km":  "Zensus2022_Wohnung_Gebaeudetyp_Groesse_1km-Gitter.csv",
            "100m": "Zensus2022_Wohnung_Gebaeudetyp_Groesse_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Wohnungen",
    },
    "Gebaeude_mit_Wohnraum_nach_Gebaeudetyp_Groesse.zip": {
        "csv_names": {
            "10km": "Zensus2022_Geb_Gebaeudetyp_Groesse_10km-Gitter.csv",
            "1km":  "Zensus2022_Geb_Gebaeudetyp_Groesse_1km-Gitter.csv",
            "100m": "Zensus2022_Geb_Gebaeudetyp_Groesse_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Gebaeude",
    },
    "Gebaeude_nach_Anzahl_der_Wohnungen_im_Gebaeude.zip": {
        "csv_names": {
            "10km": "Gebaeude_nach_Anzahl_der_Wohnungen_im_Gebaeude/Zensus2022_Gebaeude_nach_Anzahl_der_Wohnungen_10km-Gitter.csv",
            "1km":  "Gebaeude_nach_Anzahl_der_Wohnungen_im_Gebaeude/Zensus2022_Gebaeude_nach_Anzahl_der_Wohnungen_1km-Gitter.csv",
            "100m": "Gebaeude_nach_Anzahl_der_Wohnungen_im_Gebaeude/Zensus2022_Gebaeude_nach_Anzahl_der_Wohnungen_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Gebaeude",
    },
    "Gebaeude_nach_Baujahr_in_Mikrozensus_Klassen.zip": {
        "csv_names": {
            "10km": "Gebaeude_nach_Baujahr_in_Mikrozensus_Klassen/Zensus2022_Gebaeude_nach_Baujahr_in_MZ_Klassen_10km-Gitter.csv",
            "1km":  "Gebaeude_nach_Baujahr_in_Mikrozensus_Klassen/Zensus2022_Gebaeude_nach_Baujahr_in_MZ_Klassen_1km-Gitter.csv",
            "100m": "Gebaeude_nach_Baujahr_in_Mikrozensus_Klassen/Zensus2022_Gebaeude_nach_Baujahr_in_MZ_Klassen_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Gebaeude",
    },
    "Gebaeude_mit_Wohnraum_nach_Energietraeger_der_Heizung.zip": {
        "csv_names": {
            "10km": "Gebaeude_mit_Wohnraum_nach_Energietraeger_der_Heizung/Zensus2022_Gebaeude_nach_Energietraeger_der_Heizung_10km-Gitter.csv",
            "1km":  "Gebaeude_mit_Wohnraum_nach_Energietraeger_der_Heizung/Zensus2022_Gebaeude_nach_Energietraeger_der_Heizung_1km-Gitter.csv",
            "100m": "Gebaeude_mit_Wohnraum_nach_Energietraeger_der_Heizung/Zensus2022_Gebaeude_nach_Energietraeger_der_Heizung_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Energietraeger",
    },
    "Zensus2022_Heizungsart.zip": {
        "csv_names": {
            "10km": "Zensus2022_Heizungsart_10km-Gitter.csv",
            "1km":  "Zensus2022_Heizungsart_1km-Gitter.csv",
            "100m": "Zensus2022_Heizungsart_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Heizungsart",
    },
    "Zensus2022_Staatsangehoerigkeit_in_Gitterzellen.zip": {
        "csv_names": {
            "10km": "Zensus2022_Staatsangehoerigkeit_10km-Gitter.csv",
            "1km":  "Zensus2022_Staatsangehoerigkeit_1km-Gitter.csv",
            "100m": "Zensus2022_Staatsangehoerigkeit_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Bevoelkerung",
    },
    "Zensus2022_Staatsangehoerigkeit_Gruppen_in_Gitterzellen.zip": {
        "csv_names": {
            "10km": "Zensus2022_Staatsangehoerigkeit_Gruppen_10km-Gitter.csv",
            "1km":  "Zensus2022_Staatsangehoerigkeit_Gruppen_1km-Gitter.csv",
            "100m": "Zensus2022_Staatsangehoerigkeit_Gruppen_100m-Gitter.csv",
        },
        "insgesamt_col": "Insgesamt_Bevoelkerung",
    },
}

# ---------------------------------------------------------------------------
# Fine age groups
# ---------------------------------------------------------------------------

# Not in DESTATIS_TABLES: the merge must not read the 100 m table, and a missing archive is an
# error, not a warning. "csv_names" holds the levels of the merge, "cell_csv" the 100 m table.
# All are base names, because the folder inside the archive is not known.
# The CSV also has Insgesamt_Bevoelkerung. It is left out on purpose: ingest_totals.py would
# let it vote on the population totals.
DESTATIS_FINE_AGES: dict[str, dict] = {
    "Alter_in_infrastrukturellen_Altersgruppen.zip": {
        "csv_names": {
            "10km": "Zensus2022_Alter_INFR_10km-Gitter.csv",
            "1km":  "Zensus2022_Alter_INFR_1km-Gitter.csv",
        },
        "cell_csv": "Zensus2022_Alter_INFR_100m-Gitter.csv",
        "data_cols": [
            "Unter3",
            "a3bis5",
            "a6bis9",
            "a10bis15",
            "a16bis18",
            "a19bis24",
            "a25bis39",
            "a40bis59",
            "a60bis66",
            "a67bis74",
            "a75undaelter",
        ],
    },
}

# Suppression marker used by Destatis in the CSVs (EN DASH U+2013)
_SUPPRESSED = "–"


# ---------------------------------------------------------------------------
# Column naming
# ---------------------------------------------------------------------------

def build_col_name(data_col: str, csv_filename: str) -> str:
    """Return the canonical column name for a data column from a Destatis CSV.

    Mirrors the notebook-era _filename_suffix + rename logic:
      {data_col}_{csv_stem_without_Zensus2022_prefix}

    Parameters
    ----------
    data_col : str
        The raw column name from the CSV (e.g. "HH_nurSenioren").
    csv_filename : str
        The basename of the CSV member (e.g.
        "Zensus2022_Seniorenstatus_eines_privaten_Haushalts_10km-Gitter.csv").
        Subdirectory prefix is stripped automatically.

    Returns
    -------
    str
        e.g. "HH_nurSenioren_Seniorenstatus_eines_privaten_Haushalts_10km-Gitter"
    """
    # Strip any directory prefix
    basename = csv_filename.rsplit("/", 1)[-1]
    stem = basename.removesuffix(".csv")
    stem = re.sub(r"^Zensus2022_", "", stem)
    return f"{data_col}_{stem}"


# ---------------------------------------------------------------------------
# ZIP reader
# ---------------------------------------------------------------------------

def _read_csv_from_zip(zip_path: Path, member_name: str, na_values=(_SUPPRESSED, "")) -> "pd.DataFrame":
    """Read a semicolon-separated CSV from inside a ZIP, handling encoding."""
    import io
    import pandas as pd

    with zipfile.ZipFile(zip_path) as z:
        raw_bytes = z.read(member_name)

    for enc in ("utf-8", "ISO-8859-1"):
        try:
            text = raw_bytes.decode(enc, errors="replace")
            df = pd.read_csv(
                io.StringIO(text),
                sep=";",
                dtype=str,
                na_values=list(na_values),
                keep_default_na=False,
            )
            df.columns = df.columns.str.strip()
            return df
        except Exception:
            continue
    raise RuntimeError(f"Could not read {member_name!r} from {zip_path}")


def read_destatis_zip(zip_path: str | Path, level: str) -> "pd.DataFrame":
    """Read the level CSV from a Destatis ZIP and return a renamed wide frame.

    Parameters
    ----------
    zip_path : Path
        Path to the ZIP file.
    level : str
        "10km", "1km", or "100m".

    Returns
    -------
    pd.DataFrame
        Columns: GITTER_ID_{level} + one column per data column
        (named per the T: convention; x/y and annotation columns dropped).
        Numeric data columns are cast to float64.
    """
    import pandas as pd

    zip_path = Path(zip_path)
    zip_name = zip_path.name
    if zip_name not in DESTATIS_TABLES:
        raise ValueError(
            f"Unknown ZIP {zip_name!r}. Registered: {list(DESTATIS_TABLES)}"
        )

    info = DESTATIS_TABLES[zip_name]
    csv_member = info["csv_names"][level]
    data_cols = info["data_cols"]
    csv_basename = csv_member.rsplit("/", 1)[-1]

    df = _read_csv_from_zip(zip_path, csv_member)

    gid_col = f"GITTER_ID_{level}"
    x_col = f"x_mp_{level}"
    y_col = f"y_mp_{level}"

    # Drop coordinate columns (already in z22 table)
    drop_cols = [c for c in (x_col, y_col) if c in df.columns]
    # Drop werterlaeuternde_Zeichen annotation columns if present
    drop_cols += [c for c in df.columns if c.startswith("werterlaeuternde_Zeichen")]
    if drop_cols:
        df = df.drop(columns=drop_cols)

    # Rename data columns to T: convention
    rename_map: dict[str, str] = {}
    for col in data_cols:
        if col in df.columns:
            rename_map[col] = build_col_name(col, csv_basename)
    df = df.rename(columns=rename_map)

    # Keep only GITTER_ID + the renamed data columns (drop any unrecognised extra)
    keep = [gid_col] + [rename_map[c] for c in data_cols if c in rename_map]
    df = df[[c for c in keep if c in df.columns]]

    # Cast data columns to numeric
    for col in df.columns:
        if col != gid_col:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def read_destatis_totals_zip(zip_path: str | Path, level: str) -> "pd.DataFrame":
    """Read the level CSV from a DESTATIS_TOTALS_ONLY ZIP, keeping only GITTER_ID
    and the single Insgesamt column defined in the registry.

    Parameters
    ----------
    zip_path : Path
        Path to the ZIP file.
    level : str
        "10km", "1km", or "100m".

    Returns
    -------
    pd.DataFrame
        Columns: GITTER_ID_{level} + one renamed Insgesamt column.
        The column name follows the same T: convention as read_destatis_zip.
        The Insgesamt value is cast to float64.
    """
    import pandas as pd

    zip_path = Path(zip_path)
    zip_name = zip_path.name
    if zip_name not in DESTATIS_TOTALS_ONLY:
        raise ValueError(
            f"Unknown ZIP {zip_name!r} in DESTATIS_TOTALS_ONLY. "
            f"Registered: {list(DESTATIS_TOTALS_ONLY)}"
        )

    info = DESTATIS_TOTALS_ONLY[zip_name]
    csv_member = info["csv_names"][level]
    insgesamt_col = info["insgesamt_col"]
    csv_basename = csv_member.rsplit("/", 1)[-1]

    df = _read_csv_from_zip(zip_path, csv_member)

    gid_col = f"GITTER_ID_{level}"
    x_col = f"x_mp_{level}"
    y_col = f"y_mp_{level}"

    # Drop coordinate and annotation columns
    drop_cols = [c for c in (x_col, y_col) if c in df.columns]
    drop_cols += [c for c in df.columns if c.startswith("werterlaeuternde_Zeichen")]
    if drop_cols:
        df = df.drop(columns=drop_cols)

    # Rename the Insgesamt column to the T: canonical name
    if insgesamt_col not in df.columns:
        raise RuntimeError(
            f"Expected column {insgesamt_col!r} not found in {csv_member!r} "
            f"(available: {list(df.columns)})"
        )
    canonical_name = build_col_name(insgesamt_col, csv_basename)
    df = df.rename(columns={insgesamt_col: canonical_name})

    # Keep only GITTER_ID + the single Insgesamt column
    df = df[[gid_col, canonical_name]].copy()

    # Cast to numeric
    df[canonical_name] = pd.to_numeric(df[canonical_name], errors="coerce")

    return df


def _member_named(zip_path: Path, basename: str) -> str:
    """The one member of the ZIP with this file name, whatever folder it is in."""
    with zipfile.ZipFile(zip_path) as z:
        found = [m for m in z.namelist() if m.rsplit("/", 1)[-1] == basename]
    if len(found) != 1:
        raise ValueError(f"{zip_path} holds {f'{len(found)} files' if found else 'no file'} named {basename}")
    return found[0]


def read_fine_ages_zip(zip_path: str | Path, level: str) -> "pd.DataFrame":
    """Read GITTER_ID and the eleven age groups of a level ("10km" or "1km").

    Stricter than the readers above, because the age fit must not run on a part of the table:
    a missing column, a square that is there twice and a value that is neither plain digits nor
    the dash are errors. A dot could separate thousands, and "1.234" would become 1.2 persons.
    """
    import pandas as pd

    zip_path = Path(zip_path)
    info = DESTATIS_FINE_AGES[zip_path.name]
    csv_name, gid_col = info["csv_names"][level], f"GITTER_ID_{level}"
    df = _read_csv_from_zip(zip_path, _member_named(zip_path, csv_name), na_values=())
    missing = [c for c in (gid_col, *info["data_cols"]) if c not in df.columns]
    if missing:
        raise ValueError(f"{csv_name} in {zip_path} has no column {', '.join(missing)} (it has {list(df.columns)})")
    again = df[gid_col].str.strip().duplicated()
    if again.any():
        raise ValueError(f"{csv_name} in {zip_path} holds {df.loc[again, gid_col].iloc[0].strip()} more than once "
                         f"({again.sum()} rows too many)")
    out = df[[gid_col]].copy()
    for col in info["data_cols"]:
        dash = df[col] == _SUPPRESSED
        wrong = ~(dash | df[col].str.fullmatch("[0-9]+", na=False))
        if wrong.any():
            gid, value = df.loc[wrong, [gid_col, col]].iloc[0]
            raise ValueError(f"{csv_name} in {zip_path}, column {col}, {gid}: {value!r} is neither a whole number "
                             f"in plain digits nor the dash")
        out[build_col_name(col, csv_name)] = pd.to_numeric(df[col].mask(dash))
    return out


def require_fine_ages(raw_dir: str | Path) -> None:
    """Raise if the archive of the fine age groups is not in ``raw_dir``."""
    for zip_name in DESTATIS_FINE_AGES:
        path = Path(raw_dir) / zip_name
        if not path.exists():
            raise FileNotFoundError(
                f"{path} not found. The age fit needs its eleven fine age groups at 10 km and 1 km. Get it with "
                f"tools/download_raw_data.sh (from https://www.destatis.de/static/DE/zensus/gitterdaten/{zip_name}), "
                f"or go without it with [harmonize] fine_age_groups = false")


# The census changes every published number a little, so the groups do not add up to the population
# exactly. A table that did not find its squares is far below it.
_MAX_FINE_AGES_GAP = 0.05


def check_fine_ages_total(table: "pd.DataFrame", level: str, population: str) -> None:
    """Raise if the fine age groups of a merged table do not hold about the persons of its column ``population``."""
    for zip_name, info in DESTATIS_FINE_AGES.items():
        if level not in info["csv_names"]:
            continue
        groups = table[[build_col_name(c, info["csv_names"][level]) for c in info["data_cols"]]].sum().sum()
        persons = table[population].sum()
        if not groups or abs(groups - persons) > _MAX_FINE_AGES_GAP * persons:
            raise ValueError(
                f"level={level}: the fine age groups of {zip_name} hold {groups:,.0f} persons, the population is "
                f"{persons:,.0f}. Likely causes: the ids in the archive are not those of the grid "
                f"(GITTER_ID_{level}), or its CSV is empty or cut off")


# ---------------------------------------------------------------------------
# Multi-table merge
# ---------------------------------------------------------------------------

# Each 100m ZIP needs ~2 GB while it is parsed (read_csv with dtype=str), so the
# reader pool is capped below the usual cores-2 to keep the peak around 25 GB.
_MAX_READ_WORKERS = 12


def _read_any_zip(zip_path: Path, level: str):
    """Read one registered ZIP (worker side). Returns ``(df, None)`` or ``(None, msg)``.

    The error is returned as its message so the caller can log exactly what the
    serial loop logged (``f"{exc}"``), whatever the exception type.
    """
    try:
        if zip_path.name in DESTATIS_TABLES:
            return read_destatis_zip(zip_path, level), None
        if zip_path.name in DESTATIS_FINE_AGES:
            return read_fine_ages_zip(zip_path, level), None
        return read_destatis_totals_zip(zip_path, level), None
    except Exception as exc:  # noqa: BLE001 - reported like the serial loop does
        return None, f"{exc}"


def _read_workers(n_tasks: int) -> int:
    """ZIP reader processes: the quota-aware default (or ``CLEANCENSUS_MAX_WORKERS``),
    then capped at ``_MAX_READ_WORKERS`` and the number of ZIPs."""
    from cleancensus.parallel import default_workers

    return max(1, min(default_workers(), _MAX_READ_WORKERS, n_tasks))


def _outer_join_on_key(frames: list, key: str) -> "pd.DataFrame | None":
    """``frames[0].merge(frames[1], on=key, how="outer").merge(frames[2], ...)`` in one go.

    The chain of pairwise outer merges re-hashes and re-sorts a growing ~3M-row string
    key 21 times at 100m (~90 s). Its result is fully determined by:

    * rows: the union of all keys, sorted lexicographically (pandas sorts the keys of
      an outer merge), with a fresh RangeIndex;
    * columns: the key, then every frame's data columns in frame order;
    * values: a frame's value where it has the key, NaN elsewhere; an int64 column stays
      int64 only if its frame has every key of the union (otherwise some merge step
      introduced a missing row and upcast it to float64 for good).

    This builds exactly that with pyarrow (hash-unique, byte-order sort, which for UTF-8
    is code-point order, i.e. Python's string order). It applies only to the frames the
    readers above produce; anything else (fewer than two frames, a key that is not a
    unique non-null str first column, data columns other than int64/float64, a column
    name in more than one frame) returns None and the caller runs the merge chain.
    """
    import numpy as np
    import pandas as pd
    import pyarrow as pa
    import pyarrow.compute as pc

    if len(frames) < 2:
        return None
    seen: set = set()
    for f in frames:
        cols = list(f.columns)
        if not cols or cols[0] != key or cols.count(key) != 1:
            return None
        if f[key].dtype != object or len(f) == 0:
            return None
        for c, dt in zip(cols[1:], f.dtypes.iloc[1:]):
            if c in seen or not isinstance(dt, np.dtype) or dt not in (np.int64, np.float64):
                return None
            seen.add(c)
    keys = []
    for f in frames:
        k = f[key].to_numpy()
        if pd.api.types.infer_dtype(k, skipna=False) != "string":
            return None
        try:
            keys.append(pa.array(k, type=pa.string()))
        except (pa.ArrowException, UnicodeError, TypeError, ValueError):
            return None

    # One hash pass over all keys: the dictionary is the key union (first-seen
    # order) and each chunk's indices point into it. Arrow grows one dictionary
    # across chunks, so every chunk's dictionary is a prefix of the last one.
    encoded = pc.dictionary_encode(pa.chunked_array(keys)).chunks
    union = encoded[-1].dictionary
    for ch in encoded:
        if not union.slice(0, len(ch.dictionary)).equals(ch.dictionary):
            return None
    n = len(union)
    order = pc.sort_indices(union).to_numpy()
    rank = np.empty(n, dtype=np.int64)
    rank[order] = np.arange(n, dtype=np.int64)

    data = {key: union.take(pa.array(order)).to_numpy(zero_copy_only=False)}
    for f, ch in zip(frames, encoded):
        pos = rank[ch.indices.to_numpy()]
        if np.bincount(pos, minlength=n).max(initial=0) > 1:
            return None                              # duplicate keys: merge multiplies rows
        covers_union = len(f) == n                   # unique keys, all inside the union
        for c in f.columns[1:]:
            v = f[c].to_numpy()
            if covers_union and v.dtype == np.int64:
                col = np.empty(n, dtype=np.int64)
            else:
                col = np.full(n, np.nan)             # int64 values cast like take_nd does
            col[pos] = v
            data[c] = col
    return pd.DataFrame(data)


def merge_destatis_tables(
    level: str, raw_dir: str | Path, max_workers: int | None = None, fine_ages: bool = False
) -> "pd.DataFrame | None":
    """Read all Destatis ZIPs for the given level and outer-merge on GITTER_ID.

    Includes both the 7 full-table ZIPs (DESTATIS_TABLES) and the 15 totals-only
    ZIPs (DESTATIS_TOTALS_ONLY).  For DESTATIS_TOTALS_ONLY entries, only the
    single Insgesamt column is kept (category columns are dropped before merging to
    avoid collision with z22data which already covers those categories).

    Parameters
    ----------
    level : str
        "10km", "1km", or "100m".
    raw_dir : Path
        Directory containing the ZIP files.
    max_workers : int, optional
        Reader processes (default: cores - 2, at most 12 and at most one per ZIP).
        1 reads in-process.
    fine_ages : bool
        Also read the fine age groups (DESTATIS_FINE_AGES) at the levels they are used at.
        Their columns come last. Unlike the other ZIPs, a missing or unreadable one raises.

    Returns
    -------
    pd.DataFrame or None
        Wide frame with GITTER_ID_{level} and all available data columns,
        outer-joined across tables. Returns None if no ZIP files are found.

    Notes
    -----
    The ZIPs are parsed in worker processes (parsing holds the GIL); results are
    consumed in the registry order and warnings are logged in that order too. The
    outer merge of all tables is done at once by :func:`_outer_join_on_key` (falling
    back to the pairwise chain when its guards do not hold), so the result and the log
    lines are those of the serial loop.
    """
    import pandas as pd

    from cleancensus.progress import progress_iter

    raw_dir = Path(raw_dir)
    gid_col = f"GITTER_ID_{level}"

    frames: list[pd.DataFrame] = []

    all_zips = list(DESTATIS_TABLES) + list(DESTATIS_TOTALS_ONLY)
    fine = [z for z, info in DESTATIS_FINE_AGES.items() if fine_ages and level in info["csv_names"]]
    if fine:
        require_fine_ages(raw_dir)
        all_zips += fine
    present = [z for z in all_zips if (raw_dir / z).exists()]
    workers = (_read_workers(len(present)) if max_workers is None
               else max(1, min(int(max_workers), len(present))))

    pool = None
    futures = {}
    if workers > 1:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor

        ctx = mp.get_context(
            "forkserver" if "forkserver" in mp.get_all_start_methods() else "spawn")
        pool = ProcessPoolExecutor(max_workers=workers, mp_context=ctx)
        futures = {z: pool.submit(_read_any_zip, raw_dir / z, level) for z in present}

    try:
        for zip_name in progress_iter(all_zips, "destatis/tables", total=len(all_zips)):
            zip_path = raw_dir / zip_name
            if zip_name not in present:
                log.warning(f"ZIP not found, skipping: {zip_path}")
                continue

            if pool is not None:
                df, err = futures.pop(zip_name).result()
            else:
                df, err = _read_any_zip(zip_path, level)
            if err is not None:
                if zip_name in DESTATIS_FINE_AGES:
                    raise ValueError(f"cannot read {zip_path} for level={level!r}: {err}")
                log.warning(f"Failed to read {zip_name} for level={level!r}: {err}")
                continue

            frames.append(df)
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)

    if not frames:
        return None
    merged = _outer_join_on_key(frames, gid_col)
    if merged is None:
        merged = frames[0]
        for df in frames[1:]:
            merged = merged.merge(df, on=gid_col, how="outer")
    return merged
