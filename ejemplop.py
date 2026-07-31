import pandas as pd
from sqlalchemy import create_engine
from datetime import datetime, timedelta
import urllib
 
# -------
import sys
from pathlib import Path
 
# ------- ruta de la carpeta actual
ruta_actual = Path(__file__).resolve().parent
 
# ------- ruta de la carpeta padre o principal(SCRIPTS)
ruta_padre = ruta_actual.parent
 
# ------- Agrega la carpeta padre al sistema de rutas de Python si no existe
if str(ruta_padre) not in sys.path:
    sys.path.append(str(ruta_padre))
 
# -------
from settings import Settings
 
settings = Settings()
 
password = urllib.parse.quote_plus(
    settings.db_password
)
 
engine = create_engine(
    f"mssql+pyodbc://{settings.db_user}:{password}@"
    f"{settings.db_server}/{settings.db_database}?"
    "driver=ODBC+Driver+17+for+SQL+Server"
)
 
#---------------------------------------------
 
hoy = datetime.now()
 
if hoy.day == 1:
    print("Hoy no corresponde generar snapshot.")
    raise SystemExit()
 
fecha_referencia = (hoy.replace(
    hour=0,
    minute=0,
    second=0,
    microsecond=0
) - timedelta(days=1)).date()
 
periodo = fecha_referencia.strftime("%Y-%m")
 
# ------- SQL
 
sql = """SELECT COUNT(*) Total, SUM(CASE
WHEN compliance_status ='Actualizado'
THEN 1 ELSE 0 END) Actualizados,
 
SUM(CASE
WHEN compliance_status ='Desactualizado'
THEN 1 ELSE 0 END) Desactualizados
 
FROM VW_DNA_Compliance_Master
"""
 
df = pd.read_sql(sql, engine)
 
total = int(df.loc[0, "Total"])
ok = int(df.loc[0, "Actualizados"])
no = int(df.loc[0, "Desactualizados"])
 
porcentaje = round(ok * 100 / total, 2)
 
# ------- Evitar snapshot duplicado
 
sql = f"""
SELECT COUNT(*) FROM Historico_cisco WHERE periodo='{periodo}'
"""
 
existe = pd.read_sql(sql, engine).iloc[0, 0]
 
if existe == 0:
 
    snapshot = pd.DataFrame([{
        "fecha_extraccion": hoy,
        "fecha_referencia": fecha_referencia,
        "periodo": periodo,
        "total_dispositivos": total,
        "actualizados": ok,
        "desactualizados": no,
        "porcentaje_compliance": porcentaje
    }])
 
    snapshot.to_sql(
        "Historico_cisco",
        engine,
        if_exists="append",
        index=False
    )
 
# ------- Mantener solo 6 meses
 
with engine.begin() as conn:
 
    conn.exec_driver_sql("""
    DELETE FROM Historico_cisco
    WHERE fecha_referencia < DATEADD(MONTH,-6,CAST(GETDATE() AS DATE))
    """)