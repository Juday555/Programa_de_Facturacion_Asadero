import pyodbc
from config import get_connection_string

class UsuarioModel:
    def validar_usuario(self, user, pwd):
        """Valida credenciales y retorna el rol del usuario."""
        try:
            with pyodbc.connect(get_connection_string()) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT rol FROM Usuario WHERE nombreUsuario = ? AND password = ?", (user, pwd))
                result = cursor.fetchone()
                return result[0] if result else None
        except Exception as e:
            print(f"Error en validación: {e}")
            return None