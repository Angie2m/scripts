import pandas as pd
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus
import sys
from pathlib import Path

# ------------------------------------------------------------------
# RUTAS
# ------------------------------------------------------------------

ruta_actual = Path(__file__).resolve().parent
ruta_padre = ruta_actual.parent

if str(ruta_padre) not in sys.path:
    sys.path.append(str(ruta_padre))

# ------------------------------------------------------------------
# SETTINGS
# ------------------------------------------------------------------

from settings import Settings

settings = Settings()

server = settings.db_server
database = settings.db_database
username = settings.db_user
password = settings.db_password

# ------------------------------------------------------------------
# CONEXION
# ------------------------------------------------------------------

conn_string_pyodbc = (
    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
    f"SERVER={server};"
    f"DATABASE={database};"
    f"UID={username};"
    f"PWD={password};"
)

engine = create_engine(
    f"mssql+pyodbc:///?odbc_connect={quote_plus(conn_string_pyodbc)}"
)

# ------------------------------------------------------------------
# FUNCION COMPLIANCE
# ------------------------------------------------------------------

def compliance_status(device_version, golden_version, es_golden):

    if pd.isna(device_version):
        return "Sin_datos"

    if es_golden == "Si":
        return "Actualizado"

    if pd.isna(golden_version):
        return "No_Golden"

    device_version = str(device_version)
    golden_version = str(golden_version)

    if device_version < golden_version:
        return "Desactualizado"

    if device_version > golden_version:
        return "Post_Golden"

    return "Actualizado"

# ------------------------------------------------------------------
# INICIO
# ------------------------------------------------------------------

print("=" * 40)
print("GENERACION DE COMPLIANCE")
print("=" * 40)

with engine.begin() as conn:

    print("Limpiando DNA_Compliance...")

    conn.execute(
        text("TRUNCATE TABLE DNA_Compliance")
    )

query = """
SELECT

    d.hostname,
    d.managementIpAddress,
    d.platformId,

    pf.family,

    d.softwareVersion,
    d.version_normalizada,
    d.version_sort,

    gl.displayVersion AS golden_version,
    gl.version_sort AS golden_version_sort,

    CASE
        WHEN EXISTS
        (
            SELECT 1
            FROM DNA_Golden_Image gx
            WHERE gx.family = pf.family
              AND gx.version_sort = d.version_sort
        )
        THEN 'Si'
        ELSE 'No'
    END AS es_golden

FROM dna_network_devices_inventario d

INNER JOIN DNA_Platform_Family_Map pf
    ON LTRIM(RTRIM(
        CASE
            WHEN CHARINDEX(',', d.platformId) > 0
                THEN LEFT(d.platformId, CHARINDEX(',', d.platformId)-1)
            ELSE d.platformId
        END
    )) = pf.platformId

LEFT JOIN VW_DNA_Golden_Latest gl
    ON pf.family = gl.family

WHERE
    d.reachabilityStatus = 'Reachable'
    AND d.family <> 'Unified AP' AND d.managementState <> 'Inservice Maintenance'
"""

df = pd.read_sql(query, engine)

print(f"Equipos procesados: {len(df)}")

df["compliance_status"] = df.apply(
    lambda x: compliance_status(
        x["version_sort"],
        x["golden_version_sort"],
        x["es_golden"]
    ),
    axis=1
)

# --------------------------------------------------------------
# Orden explícito de columnas
# --------------------------------------------------------------

df = df[
    [
        "hostname",
        "managementIpAddress",
        "platformId",
        "family",
        "softwareVersion",
        "version_normalizada",
        "version_sort",
        "golden_version",
        "golden_version_sort",
        "compliance_status",
        "es_golden"
    ]
]

df.to_sql(
    "DNA_Compliance",
    con=engine,
    if_exists="append",
    index=False
)

print(f"Registros insertados: {len(df)}")

print("=" * 40)
print("PROCESO FINALIZADO")
print("=" * 40)