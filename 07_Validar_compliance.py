import pandas as pd
from sqlalchemy import create_engine
from urllib.parse import quote_plus
import sys
from pathlib import Path

ruta_actual = Path(__file__).resolve().parent
ruta_padre = ruta_actual.parent

if str(ruta_padre) not in sys.path:
    sys.path.append(str(ruta_padre))

from settings import Settings

settings = Settings()

server = settings.db_server
database = settings.db_database
username = settings.db_user
password = settings.db_password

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

query = """
SELECT
    compliance_status,
    COUNT(*) cantidad
FROM DNA_Compliance
GROUP BY compliance_status
ORDER BY compliance_status
"""

df = pd.read_sql(query, engine)

print("=" * 40)
print("RESUMEN COMPLIANCE")
print("=" * 40)

print(df.to_string(index=False))

print("=" * 40)