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
    """
    Ejemplos:
    17.15.04d.0.311 -> 17.15.4d
    17.12.06.0.7364 -> 17.12.6
    16.12.14.0.11028 -> 16.12.14
    15.2(7)E13 -> 15.2(7)E13
    """

    if not version:
        return None

    version = version.strip()

    patron_iosxe = re.match(
        r'^(\d+)\.(\d+)\.(\d+)([a-zA-Z]?)\.0\.\d+$',
        version
    )

    if patron_iosxe:

        major = int(patron_iosxe.group(1))
        minor = int(patron_iosxe.group(2))
        release = int(patron_iosxe.group(3))
        sufijo = patron_iosxe.group(4)

        return f"{major}.{minor}.{release}{sufijo}"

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


print("=" * 40)
print("NORMALIZANDO VERSIONES DE IMAGENES")
print("=" * 40)

cursor.execute("""
SELECT
    dna_inventory_id,
    version
FROM dna_image_repository
""")

registros = cursor.fetchall()

actualizados = 0

for row in registros:

    inventory_id = row[0]
    version_original = row[1]

    version_normalizada = normalizar_version(version_original)
    version_sort = generar_version_sort(version_normalizada)

    cursor.execute("""
        UPDATE dna_image_repository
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