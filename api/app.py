from flask import Flask, render_template, request, redirect, session, url_for, jsonify, make_response
import pyodbc
import pdfkit
from datetime import datetime
from config import get_connection_string
import base64
import os

app = Flask(__name__)
app.secret_key = 'ups_computacion_2026'

# --- AUTENTICACIÓN Y LOGIN ---

@app.route('/')
def login():
    return render_template('login.html')

@app.route('/auth', methods=['POST'])
def auth():
    user = request.form.get('usuario')
    pwd = request.form.get('password')
    
    with pyodbc.connect(get_connection_string()) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT rol FROM Usuario WHERE nombreUsuario = ? AND password = ?", (user, pwd))
        result = cursor.fetchone()
        
        if result:
            session['user'] = user
            session['rol'] = result[0]
            if result[0] == 'Gerente':
                return redirect(url_for('reporte_ventas'))
            else:
                return redirect(url_for('pos'))
        return "Usuario o contraseña incorrectos"

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- MÓDULO DEL CAJERO (POS) ---

@app.route('/pos')
def pos():
    if 'rol' in session and session['rol'] == 'Cajero':
        return render_template('pos_inicio.html')
    return redirect(url_for('login'))

@app.route('/pos/nuevo-pedido')
def nuevo_pedido():
    if 'rol' in session and session['rol'] == 'Cajero':
        with pyodbc.connect(get_connection_string()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT idProducto, nombre, precio FROM Producto")
            productos = cursor.fetchall()
        return render_template('pos.html', productos=productos) 
    return redirect(url_for('login'))

@app.route('/pos/pendientes')
def pendientes():
    if 'rol' in session and session['rol'] == 'Cajero':
        with pyodbc.connect(get_connection_string()) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT idVenta, numOrdenDia FROM Venta 
                WHERE pagado = 0 AND CAST(fecha AS DATE) = CAST(GETDATE() AS DATE)
            """)
            ordenes = cursor.fetchall()
        return render_template('pendientes.html', ordenes=ordenes)
    return redirect(url_for('login'))

@app.route('/pos/gestionar-pago/<int:id_venta>')
def gestionar_pago(id_venta):
    if 'rol' in session and session['rol'] == 'Cajero':
        with pyodbc.connect(get_connection_string()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT numOrdenDia, total, idVenta FROM Venta WHERE idVenta = ?", (id_venta,))
            orden = cursor.fetchone()
            cursor.execute("SELECT nombreProducto, precio FROM DetalleVenta WHERE idVenta = ?", (id_venta,))
            detalles = cursor.fetchall()
            cursor.execute("SELECT idProducto, nombre, precio FROM Producto")
            productos = cursor.fetchall()
            
        return render_template('gestionar_pago.html', orden=orden, detalles=detalles, productos=productos)
    return redirect(url_for('login'))

@app.route('/guardar_pedido', methods=['POST'])
def guardar_pedido():
    if 'rol' in session and session['rol'] == 'Cajero':
        datos = request.get_json()
        items, total_nuevo = datos['items'], datos['total']
        id_venta_existente = datos.get('id_venta') 

        try:
            with pyodbc.connect(get_connection_string()) as conn:
                cursor = conn.cursor()
                if id_venta_existente:
                    cursor.execute("UPDATE Venta SET total = total + ? WHERE idVenta = ?", (total_nuevo, id_venta_existente))
                    id_venta_db = id_venta_existente
                    cursor.execute("SELECT numOrdenDia FROM Venta WHERE idVenta = ?", (id_venta_db,))
                    num_orden = cursor.fetchone()[0]
                else:
                    cursor.execute("SELECT CAST(GETDATE() AS DATE)")
                    fecha_servidor = cursor.fetchone()[0]
                    cursor.execute("SELECT COUNT(*) FROM Venta WHERE CAST(fecha AS DATE) = ?", (fecha_servidor,))
                    num_orden = cursor.fetchone()[0] + 1
                    cursor.execute("""
                        INSERT INTO Venta (total, forma_pago, numOrdenDia, pagado) 
                        OUTPUT INSERTED.idVenta VALUES (?, ?, ?, 0)
                    """, (total_nuevo, 'Efectivo', num_orden))
                    id_venta_db = cursor.fetchone()[0]

                for item in items:
                    cursor.execute("INSERT INTO DetalleVenta (idVenta, nombreProducto, precio) VALUES (?, ?, ?)", 
                                   (id_venta_db, item['nombre'], item['precio']))
                conn.commit()
                return jsonify({"status": "success", "num_orden": num_orden})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500
    return jsonify({"status": "unauthorized"}), 401

# --- ÚNICA FUNCIÓN PARA CONFIRMAR PAGO ---
@app.route('/pos/confirmar-pago/<int:id_venta>', methods=['POST'])
def confirmar_pago(id_venta):
    """Marca la orden como pagada y devuelve confirmación."""
    try:
        with pyodbc.connect(get_connection_string()) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE Venta SET pagado = 1 WHERE idVenta = ?", (id_venta,))
            conn.commit()
        return jsonify({"status": "success", "message": "Orden pagada correctamente"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# --- MÓDULO DEL GERENTE ---

@app.route('/gerente/reporte')
def reporte_ventas():
    if 'rol' in session and session['rol'] == 'Gerente':
        periodo = request.args.get('periodo', 'dia') 
        fecha_reporte = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
        
        with pyodbc.connect(get_connection_string()) as conn:
            cursor = conn.cursor()
            if periodo == 'mes':
                sql = "SELECT SUM(total), COUNT(*) FROM Venta WHERE MONTH(fecha) = MONTH(GETDATE()) AND YEAR(fecha) = YEAR(GETDATE())"
            elif periodo == 'semana':
                sql = "SELECT SUM(total), COUNT(*) FROM Venta WHERE fecha >= DATEADD(day, -7, GETDATE())"
            else: 
                sql = "SELECT SUM(total), COUNT(*) FROM Venta WHERE CAST(fecha AS DATE) = CAST(GETDATE() AS DATE)"
            
            cursor.execute(sql)
            res = cursor.fetchone()
            total_dinero = res[0] if res[0] else 0.0
            cantidad_ordenes = res[1]

        return render_template('reporte.html', total=total_dinero, cantidad=cantidad_ordenes, periodo=periodo, fecha_creacion=fecha_reporte)
    return redirect(url_for('login'))

@app.route('/gerente/descargar-pdf')
def descargar_reporte_pdf():
    if 'rol' in session and session['rol'] == 'Gerente':
        # Configuración de wkhtmltopdf
        path_wkhtmltopdf = r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe'
        config = pdfkit.configuration(wkhtmltopdf=path_wkhtmltopdf)

        # --- LÓGICA PARA CONVERTIR EL LOGO A BASE64 ---
        try:
            # Construimos la ruta dinámica a la imagen
            logo_path = os.path.join(app.root_path, 'static', 'img', 'logo.png')
            with open(logo_path, "rb") as image_file:
                # Convertimos la imagen a una cadena de texto Base64
                encoded_logo = base64.b64encode(image_file.read()).decode('utf-8')
            logo_base64 = f"data:image/png;base64,{encoded_logo}"
        except Exception as e:
            print(f"Error al cargar el logo: {e}")
            logo_base64 = "" # Evita que el programa falle si no encuentra la imagen
        # -----------------------------------------------

        periodo = request.args.get('periodo', 'dia')
        fecha_gen = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
        
        with pyodbc.connect(get_connection_string()) as conn:
            cursor = conn.cursor()
            if periodo == 'mes':
                sql = "SELECT numOrdenDia, total, fecha, forma_pago FROM Venta WHERE MONTH(fecha) = MONTH(GETDATE()) ORDER BY fecha ASC"
            elif periodo == 'semana':
                sql = "SELECT numOrdenDia, total, fecha, forma_pago FROM Venta WHERE fecha >= DATEADD(day, -7, GETDATE()) ORDER BY fecha ASC"
            else:
                sql = "SELECT numOrdenDia, total, fecha, forma_pago FROM Venta WHERE CAST(fecha AS DATE) = CAST(GETDATE() AS DATE) ORDER BY numOrdenDia ASC"
            
            cursor.execute(sql)
            movimientos = cursor.fetchall()
            total_sumado = sum(m[1] for m in movimientos)

        # Pasamos 'logo_data' a la plantilla HTML
        html_rendereado = render_template('pdf_template.html', 
                                          movimientos=movimientos, 
                                          total=total_sumado, 
                                          periodo=periodo, 
                                          fecha=fecha_gen,
                                          logo_data=logo_base64)
        
        # Generación del PDF desde el string HTML rendereado
        pdf = pdfkit.from_string(html_rendereado, False, configuration=config)
        
        response = make_response(pdf)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename=Libro_Diario_{periodo}.pdf'
        return response
        
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)