import pyodbc
import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from config import get_connection_string

def inicializar_db():
    try:
        with pyodbc.connect(get_connection_string()) as conn:
            cursor = conn.cursor()
            # Crear tabla Venta si no existe
            cursor.execute("""
                IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[Venta]') AND type in (N'U'))
                BEGIN
                    CREATE TABLE Venta (
                        idVenta INT PRIMARY KEY IDENTITY(1,1),
                        total DECIMAL(10, 2) NOT NULL,
                        forma_pago VARCHAR(50),
                        fecha DATETIME DEFAULT GETDATE()
                    )
                END
            """)
            conn.commit()
            return "Conexión y tablas listas en Azure"
    except Exception as e:
        return f"Error: {str(e)}"