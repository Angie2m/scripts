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
# INICIO
# ------------------------------------------------------------------

print("=" * 40)
print("CARGA DE GOLDEN IMAGES")
print("=" * 40)

with engine.begin() as conn:

    print("Limpiando DNA_Golden_Image...")

    conn.execute(
        text("TRUNCATE TABLE DNA_Golden_Image")
    )

query = """
SELECT DISTINCT

    family,
    displayVersion,
    version,
    version_normalizada,
    version_sort,
    imageName,
    createdTime

FROM dna_image_repository

WHERE LOWER(isTaggedGolden) = 'true'
"""

df = pd.read_sql(query, engine)

print(f"Golden encontradas: {len(df)}")

df = df[
    [
        "family",
        "displayVersion",
        "version",
        "version_normalizada",
        "version_sort",
        "imageName",
        "createdTime"
    ]
]

df.columns = [
    "family",
    "displayVersion",
    "version_original",
    "version_normalizada",
    "version_sort",
    "imageName",
    "createdTime"
]

df.to_sql(
    "DNA_Golden_Image",
    con=engine,
    if_exists="append",
    index=False
)

print(f"Registros cargados: {len(df)}")

print("=" * 40)
print("PROCESO FINALIZADO")
print("=" * 40)