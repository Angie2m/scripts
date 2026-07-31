import pandas as pd
from sqlalchemy import create_engine
from urllib.parse import quote_plus
import sys
from pathlib import Path

# ------- Rutas
ruta_actual = Path(__file__).resolve().parent
ruta_padre = ruta_actual.parent

if str(ruta_padre) not in sys.path:
    sys.path.append(str(ruta_padre))

# ------- Settings
from settings import Settings

settings = Settings()

server = settings.db_server
database = settings.db_database
username = settings.db_user
password = settings.db_password

# ------- Conexion
conn_string = (
    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
    f"SERVER={server};"
    f"DATABASE={database};"
    f"UID={username};"
    f"PWD={password};"
)

engine = create_engine(
    f"mssql+pyodbc:///?odbc_connect={quote_plus(conn_string)}"
)

print("=" * 80)
print("DETECCION DE PLATAFORMAS NUEVAS")
print("=" * 80)

# ------- Consulta
query = """

SELECT DISTINCT
       d.platformId
FROM dna_network_devices_inventario d

LEFT JOIN DNA_Platform_Family_Map pf
       ON d.platformId = pf.platformId

WHERE pf.platformId IS NULL
  AND d.platformId IS NOT NULL

"""

df = pd.read_sql(query, engine)

print(f"Plataformas sin mapear encontradas: {len(df)}")

# ------- Nada para cargar
if len(df) == 0:

    print("No se encontraron plataformas nuevas.")
    print("=" * 80)
    sys.exit()

# ------- Evitar duplicados
query_existentes = """

SELECT DISTINCT
       platformId
FROM DNA_Platforms_Pendientes

"""

df_existentes = pd.read_sql(query_existentes, engine)

if len(df_existentes) > 0:

    df = df[
        ~df["platformId"].isin(
            df_existentes["platformId"]
        )
    ]

print(f"Plataformas realmente nuevas: {len(df)}")

if len(df) == 0:

    print("Todas ya estaban registradas en pendientes.")
    print("=" * 80)
    sys.exit()

# ------ Campos adicionales
df["procesado"] = 0

# ------- Insertar
df.to_sql(
    "DNA_Platforms_Pendientes",
    con=engine,
    if_exists="append",
    index=False
)

print(f"Registros insertados: {len(df)}")

print("=" * 80)
print("PROCESO FINALIZADO")
print("=" * 80)