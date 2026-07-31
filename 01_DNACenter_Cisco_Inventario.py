import http.client
import ssl
import json
import base64
from datetime import datetime, timedelta
import pyodbc
import re 
#from settings import Settings   #------- importar settings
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


settings = Settings()           #------- asigno settings


class DNACAuthenticator:
    def __init__(self, host, username, password):
        self.host = host
        self.username = username
        self.password = password
        self.token = None
        self.token_expiration = None
    
    def get_auth_token(self):
        conn = http.client.HTTPSConnection(self.host, context=ssl._create_unverified_context())
        
        auth_string = f"{self.username}:{self.password}"
        encoded_auth = base64.b64encode(auth_string.encode('utf-8')).decode('utf-8')
        
        headers = {
            'Authorization': f'Basic {encoded_auth}',
            'Content-Type': 'application/json'
        }
        
        try:
            conn.request("POST", "/dna/system/api/v1/auth/token", headers=headers)
            res = conn.getresponse()
            
            if res.status == 200:
                data = json.loads(res.read().decode('utf-8'))
                self.token = data['Token']
                self.token_expiration = datetime.now() + timedelta(seconds=3500)
                return self.token
            else:
                print(f"Error al obtener token: {res.status} - {res.reason}")
                return None
                
        except Exception as e:
            print(f"Error en la autenticación: {str(e)}")
            return None
        finally:
            conn.close()

    def get_valid_token(self):
        if self.token and self.token_expiration and datetime.now() < self.token_expiration:
            return self.token
        return self.get_auth_token()
    

#-------
def sanitize_column_name(name):
    """Convierte nombres de campos a nombres válidos para SQL Server"""
    # ------- Remover caracteres especiales y reemplazar espacios
    name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
    # ------- Asegurar que no empiece con número
    if name[0].isdigit():
        name = 'col_' + name
    # ------- Limitar longitud a 128 caracteres (limite de SQL Server)
    return name[:128]

def create_table_schema(cursor, table_name, fields):
    """Crea la tabla en SQL Server con los campos detectados"""
    drop_table_sql = f"IF OBJECT_ID('{table_name}', 'U') IS NOT NULL DROP TABLE {table_name}"
    
    # ------- Construir columnas base primero
    base_columns = [
        "dna_inventory_id INT IDENTITY(1,1) PRIMARY KEY",
        "fecha_extraccion DATETIME2 DEFAULT GETDATE()",
        "version_normalizada VARCHAR(100) Null",
        "version_sort VARCHAR(50) NULL"
    ]
    
    # ------- Agregar campos dinamicos
    dynamic_columns = []
    for field in fields:
        sql_field_name = sanitize_column_name(field)
        if sql_field_name.lower() != 'id':
            dynamic_columns.append(f"{sql_field_name} NVARCHAR(MAX)")
    
    # ------- Combinar todas las columnas
    all_columns = base_columns + dynamic_columns
    create_table_sql = f"CREATE TABLE {table_name} ({', '.join(all_columns)})"
    
    try:
        cursor.execute(drop_table_sql)
        cursor.execute(create_table_sql)
        cursor.commit()
        print(f"Tabla {table_name} creada exitosamente")
        return True
    except Exception as e:
        print(f"Error creando tabla: {str(e)}")
        cursor.rollback()
        return False

def insert_device_data(cursor, table_name, device, fields):
    """Inserta los datos de un dispositivo en la tabla"""
    # ------- Preparar nombres de columnas (excluyendo 'id')
    columns = []
    values = []
    
    for field in fields:
        sql_field_name = sanitize_column_name(field)
        # Saltar el campo 'id'
        if sql_field_name.lower() != 'id':
            columns.append(sql_field_name)
            
            value = device.get(field, 'N/A')
            if isinstance(value, (list, dict)):
                value = json.dumps(value, ensure_ascii=False)
            elif value is None:
                value = 'N/A'
            values.append(str(value))
    
    if not columns:
        print("No hay columnas válidas para insertar")
        return False
    
    placeholders = ', '.join(['?'] * len(columns))
    
    # ------- Construir y ejecutar INSERT
    insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
    
    try:
        cursor.execute(insert_sql, values)
        return True
    except Exception as e:
        print(f"Error insertando datos: {str(e)}")
        print(f"SQL: {insert_sql}")
        print(f"Valores: {values}")
        return False

def export_to_sql_server(dnac_auth, sql_config, table_name):
    """
    Exporta todos los campos de dispositivos a SQL Server
    """
    # ------- Obtener token valido
    token = dnac_auth.get_valid_token()
    if not token:
        print("No se pudo obtener un token válido")
        return
    
    # ------- Conexion a SQL Server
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
        print("Conexion a SQL Server establecida exitosamente")
    except Exception as e:
        print(f"Error conectando a SQL Server: {str(e)}")
        return
    
    # ------- Configuracion SSL sin verificar para DNA Center
    ssl_context = ssl._create_unverified_context()
    dnac_conn = http.client.HTTPSConnection(dnac_auth.host, context=ssl_context)
    
    headers = {
        'X-Auth-Token': token,
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }
    
    try:
        print("Obteniendo datos completos de dispositivos...")
        dnac_conn.request("GET", "/dna/intent/api/v1/network-device", headers=headers)
        res = dnac_conn.getresponse()
        raw_data = res.read()
        data = json.loads(raw_data.decode('utf-8'))
        
        if res.status == 200:
            all_fields = set()
            devices = data.get('response', [])
            
            if not devices:
                print("No se encontraron dispositivos")
                return
            
            # ------- Recopilar todos los campos
            for device in devices:
                all_fields.update(device.keys())
            
            if not all_fields:
                print("No se encontraron campos en la respuesta")
                return
                
            all_fields = sorted(all_fields)
            print(f"Campos detectados: {len(all_fields)}")
            
            # ------- Crear tabla en SQL Server
            if not create_table_schema(cursor, table_name, all_fields):
                return
            
            # ------- Insertar datos
            success_count = 0
            total_devices = len(devices)
            
            for i, device in enumerate(devices, 1):
                if insert_device_data(cursor, table_name, device, all_fields):
                    success_count += 1
                
                # ------- Mostrar progreso cada 10 dispositivos
                if i % 10 == 0 or i == total_devices:
                    print(f"Procesados {i}/{total_devices} dispositivos")
            
            # ------- Hacer commit de todas las inserciones
            sql_conn.commit()
            
            print(f"Datos exportados a SQL Server")
            print(f"Tabla: {table_name}")
            print(f"Dispositivos procesados exitosamente: {success_count}/{total_devices}")
            print(f"Total de campos: {len(all_fields)}")
            
        else:
            error_detail = data.get('error', {}).get('detail', 'Sin detalles adicionales')
            print(f"Error en la API: {res.status} - {res.reason}")
            print(f"Detalles: {error_detail}")
            
    except json.JSONDecodeError:
        print("Error: JSON invalido")
        print(f"Respuesta: {raw_data.decode('utf-8')}")
    except Exception as e:
        print(f"Error inesperado: {str(e)}")
        sql_conn.rollback()
    finally:
        dnac_conn.close()
        cursor.close()
        sql_conn.close()
#-------

# ------- Configuración accesos principal
if __name__ == "__main__":

    # ------- Credenciales desde settigns
    DNAC_HOST = settings.dnac_host
    DNAC_USERNAME = settings.dnac_username
    DNAC_PASSWORD = settings.dnac_password

    SQL_CONFIG = {
        'server': settings.db_server,
        'database': settings.db_database,
        'username': settings.db_user,
        'password': settings.db_password
    }

    # ------- Nombre de la tabla sql
    TABLE_NAME = "dna_network_devices_inventario"

    # ------- Autenticador DNA Center
    dnac_auth = DNACAuthenticator(DNAC_HOST, DNAC_USERNAME, DNAC_PASSWORD)

    # ------- Exportar a SQL Server
    export_to_sql_server(dnac_auth, SQL_CONFIG, TABLE_NAME)