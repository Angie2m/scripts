import re
import pyodbc
import urllib

from sqlalchemy import create_engine
from pathlib import Path
import sys

# ------- ruta de la carpeta actual
ruta_actual = Path(__file__).resolve().parent

# ------- ruta de la carpeta padre o principal(SCRIPTS)
ruta_padre = ruta_actual.parent

# ------- Agrega la carpeta padre al sistema de rutas de Python si no existe
if str(ruta_padre) not in sys.path:
    sys.path.append(str(ruta_padre))

# ------- importar settings normalmente
from settings import Settings

settings = Settings()

# ------- Configuracion credenciales
server = settings.db_server
database = settings.db_database
username = settings.db_user
password = settings.db_password

# ------- Conexion SQL Server
conn_string_pyodbc = (
    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
    f"SERVER={server};"
    f"DATABASE={database};"
    f"UID={username};"
    f"PWD={password};"
)

params = urllib.parse.quote_plus(conn_string_pyodbc)
engine = create_engine(f"mssql+pyodbc:///?odbc_connect={params}")

conn = pyodbc.connect(conn_string_pyodbc)
cursor = conn.cursor()


def normalizar_version(version):

    if not version:
        return None

    version = version.strip()

    patron = re.match(
        r'^(\d+)\.(\d+)\.(\d+)\.\d+$',
        version
    )

    if patron:

        major = int(patron.group(1))
        minor = int(patron.group(2))
        release = int(patron.group(3))

        return f"{major}.{minor}.{release}"

    return version


def generar_version_sort(version_normalizada):

    if not version_normalizada:
        return None

    numeros = re.findall(r'\d+', version_normalizada)

    while len(numeros) < 3:
        numeros.append("0")

    return ''.join(
        str(int(n)).zfill(3)
        for n in numeros[:3]
    )


print("=" * 80)
print("NORMALIZANDO VERSIONES DE DISPOSITIVOS")
print("=" * 80)

cursor.execute("""
SELECT
    dna_inventory_id,
    softwareVersion
FROM dna_network_devices_inventario
""")

registros = cursor.fetchall()

actualizados = 0

for row in registros:

    inventory_id = row[0]
    software_version = row[1]

    version_normalizada = normalizar_version(software_version)
    version_sort = generar_version_sort(version_normalizada)

    cursor.execute("""
        UPDATE dna_network_devices_inventario
        SET
            version_normalizada = ?,
            version_sort = ?
        WHERE dna_inventory_id = ?
    """,
    version_normalizada,
    version_sort,
    inventory_id)

    actualizados += 1

conn.commit()

print(f"Registros actualizados: {actualizados}")

cursor.close()
conn.close()

print("Proceso finalizado")