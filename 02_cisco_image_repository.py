import http.client
import ssl
import json
import base64
from datetime import datetime, timedelta
import pyodbc
import re
#from settings import Settings
import sys
from pathlib import Path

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

# ------- Auntenticador
class DNACAuthenticator:
    def __init__(self, host, username, password):
        self.host = host
        self.username = username
        self.password = password
        self.token = None
        self.token_expiration = None

    def get_auth_token(self):
        conn = http.client.HTTPSConnection(
            self.host,
            context=ssl._create_unverified_context()
        )

        auth_string = f"{self.username}:{self.password}"
        encoded_auth = base64.b64encode(
            auth_string.encode('utf-8')
        ).decode('utf-8')

        headers = {
            'Authorization': f'Basic {encoded_auth}',
            'Content-Type': 'application/json'
        }

        try:
            conn.request(
                "POST",
                "/dna/system/api/v1/auth/token",
                headers=headers
            )
            res = conn.getresponse()

            if res.status == 200:
                data = json.loads(res.read().decode('utf-8'))
                self.token = data['Token']
                self.token_expiration = datetime.now() + timedelta(seconds=3500)
                return self.token
            else:
                print(f"Error obteniendo token: {res.status} - {res.reason}")
                return None

        except Exception as e:
            print(f"Error en autenticación: {str(e)}")
            return None
        finally:
            conn.close()

    def get_valid_token(self):
        if self.token and self.token_expiration and datetime.now() < self.token_expiration:
            return self.token
        return self.get_auth_token()


# ------- SQL
def sanitize_column_name(name):
    name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
    if name[0].isdigit():
        name = 'col_' + name
    return name[:128]


def create_table_schema(cursor, table_name, fields):

    drop_sql = f"IF OBJECT_ID('{table_name}', 'U') IS NOT NULL DROP TABLE {table_name}"

    base_columns = [
        "dna_inventory_id INT IDENTITY(1,1) PRIMARY KEY",
        "fecha_extraccion DATETIME2 DEFAULT GETDATE()",
        "version_normalizada VARCHAR(100) Null",
        "version_sort VARCHAR(50) NULL"
    ]

    dynamic_columns = []

    for field in fields:
        sql_field = sanitize_column_name(field)
        if sql_field.lower() != 'id':
            dynamic_columns.append(f"{sql_field} NVARCHAR(MAX)")

    all_columns = base_columns + dynamic_columns
    create_sql = f"CREATE TABLE {table_name} ({', '.join(all_columns)})"

    try:
        cursor.execute(drop_sql)
        cursor.execute(create_sql)
        cursor.commit()
        print(f"Tabla {table_name} creada correctamente")
        return True
    except Exception as e:
        print(f"Error creando tabla: {str(e)}")
        cursor.rollback()
        return False


def insert_device_data(cursor, table_name, device, fields):

    columns = []
    values = []

    for field in fields:
        sql_field = sanitize_column_name(field)
        if sql_field.lower() != 'id':
            columns.append(sql_field)

            value = device.get(field, 'N/A')
            if isinstance(value, (list, dict)):
                value = json.dumps(value, ensure_ascii=False)
            elif value is None:
                value = 'N/A'

            values.append(str(value))

    placeholders = ', '.join(['?'] * len(columns))
    insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"

    try:
        cursor.execute(insert_sql, values)
        return True
    except Exception as e:
        print(f"Error insertando: {str(e)}")
        return False


# ------- Exportar informacion
def export_info(dnac_auth, sql_config, table_name):

    token = dnac_auth.get_valid_token()
    if not token:
        print("No se pudo obtener token válido")
        return

    # ------- Conexión SQL
    try:
        conn_string = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER={sql_config['server']};"
            f"DATABASE={sql_config['database']};"
            f"UID={sql_config['username']};"
            f"PWD={sql_config['password']}"
        )
        sql_conn = pyodbc.connect(conn_string)
        cursor = sql_conn.cursor()
        #---print("Conectado a SQL Server")
    except Exception as e:
        print(f"Error conectando SQL: {str(e)}")
        return

    ssl_context = ssl._create_unverified_context()
    dnac_conn = http.client.HTTPSConnection(dnac_auth.host, context=ssl_context)

    headers = {
        'X-Auth-Token': token,
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }

    # ------- Ruta endpoint
    try:
        print("Obteniendo datos...")
        dnac_conn.request(
            "GET",
            "/dna/intent/api/v1/image/importation",
            headers=headers
        )

        res = dnac_conn.getresponse()
        raw_data = res.read()
        print("Status:", res.status)
        #print("Respuesta:")
        #print(raw_data.decode("utf-8"))
        data = json.loads(raw_data.decode('utf-8'))

        if res.status == 200:

            devices = data.get('response', [])

            if not devices:
                print("No se encontraron dispositivos")
                return

            all_fields = set()
            for device in devices:
                all_fields.update(device.keys())

            all_fields = sorted(all_fields)

            if not create_table_schema(cursor, table_name, all_fields):
                return

            total = len(devices)
            success = 0

            for i, device in enumerate(devices, 1):
                if insert_device_data(cursor, table_name, device, all_fields):
                    success += 1

                if i % 10 == 0 or i == total:
                    print(f"Procesados {i}/{total}")

            sql_conn.commit()

            print("Exportación finalizada")
            print(f"Tabla: {table_name}")
            print(f"Insertados: {success}/{total}")

        else:
            print(f"Error API: {res.status} - {res.reason}")

    except Exception as e:
        print(f"Error general: {str(e)}")
        sql_conn.rollback()
    finally:
        dnac_conn.close()
        cursor.close()
        sql_conn.close()


# ------- Constructor
if __name__ == "__main__":

    DNAC_HOST = settings.dnac_host
    DNAC_USERNAME = settings.dnac_username
    DNAC_PASSWORD = settings.dnac_password

    SQL_CONFIG = {
        'server': settings.db_server,
        'database': settings.db_database,
        'username': settings.db_user,
        'password': settings.db_password
    }

    # ------- Nombre de la tabla a crear
    #-TABLE_NAME = "dna_devices_inventario_NW-1"
    TABLE_NAME = "dna_image_repository"

    dnac_auth = DNACAuthenticator(
        DNAC_HOST,
        DNAC_USERNAME,
        DNAC_PASSWORD
    )

    export_info(
        dnac_auth,
        SQL_CONFIG,
        TABLE_NAME
    )