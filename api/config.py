# Datos de tu Azure SQL
SERVER = 'asadero-bd.database.windows.net'
DATABASE = 'asadero-murgeon-db'
USERNAME = 'admin_asadero'
PASSWORD = 'supermarlon5.' # Reemplaza con la que creaste
DRIVER = '{ODBC Driver 18 for SQL Server}'

def get_connection_string():
    return f'DRIVER={DRIVER};SERVER={SERVER};PORT=1433;DATABASE={DATABASE};UID={USERNAME};PWD={PASSWORD}'