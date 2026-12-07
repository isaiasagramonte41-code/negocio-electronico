import os
import re
import smtplib
import threading
import xml.sax.saxutils as saxutils
import uuid
import base64
import hashlib
import random
from email.message import EmailMessage
from datetime import datetime
from flask import Flask, render_template, request, jsonify, session, Response
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clave-secreta-negocio-electronico-2026")


def _cargar_o_generar_clave_privada():
    """Carga una clave RSA PEM desde entorno si existe; si no, genera una en memoria."""
    pem_env = os.environ.get("ECF_PRIVATE_KEY_PEM", "").strip()
    if pem_env:
        return serialization.load_pem_private_key(pem_env.encode("utf-8"), password=None)
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


PRIVATE_KEY = _cargar_o_generar_clave_privada()


def _esc_xml(valor) -> str:
    """Escapa caracteres especiales para mantener XML válido."""
    return saxutils.escape("" if valor is None else str(valor))


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


# Catálogo completo de productos por categoría
PRODUCTOS = [
    {
        "id": 1,
        "nombre": "Samsung Galaxy A56 5G",
        "categoria": "Celulares y Tablets",
        "descripcion": "Pantalla AMOLED 120Hz, 256GB, cámara triple 50MP.",
        "precio_b2c": 18749.00,
        "precio_antes": 24999.00,
        "descuento": "-25%",
        "tag": "ofertas mas-vendidos",
        "precio_b2b": 16200.00,
        "min_b2b": 3,
        "stock": 30,
        "imagen": "📱"
    },
    {
        "id": 2,
        "nombre": "iPad Air 11\" M2 128GB",
        "categoria": "Celulares y Tablets",
        "descripcion": "Chip M2, pantalla Liquid Retina, compatible con Apple Pencil.",
        "precio_b2c": 36500.00,
        "precio_antes": 41000.00,
        "descuento": "-11%",
        "tag": "nuevos",
        "precio_b2b": 32000.00,
        "min_b2b": 2,
        "stock": 20,
        "imagen": "📲"
    },
    {
        "id": 3,
        "nombre": "Laptop Empresarial Pro 15\"",
        "categoria": "Computadoras y Laptops",
        "descripcion": "Intel Core i7, 16GB RAM, 512GB NVMe, Windows 11 Pro.",
        "precio_b2c": 48500.00,
        "precio_antes": 56000.00,
        "descuento": "-13%",
        "tag": "mas-vendidos",
        "precio_b2b": 42000.00,
        "min_b2b": 3,
        "stock": 25,
        "imagen": "💻"
    },
    {
        "id": 4,
        "nombre": "PlayStation 5 Slim Edición Disco",
        "categoria": "Consolas y Videojuegos",
        "descripcion": "SSD 1TB ultrarrápido, control DualSense, salida 4K 120Hz.",
        "precio_b2c": 34999.00,
        "precio_antes": 49999.00,
        "descuento": "-30%",
        "tag": "ofertas mas-vendidos",
        "precio_b2b": 31000.00,
        "min_b2b": 2,
        "stock": 18,
        "imagen": "🎮"
    },
    {
        "id": 5,
        "nombre": "Cargador Rápido USB-C GaN 65W",
        "categoria": "Accesorios",
        "descripcion": "Carga rápida multipuerto para laptops, celulares y tablets.",
        "precio_b2c": 1850.00,
        "precio_antes": 2400.00,
        "descuento": "-23%",
        "tag": "promociones",
        "precio_b2b": 1350.00,
        "min_b2b": 10,
        "stock": 80,
        "imagen": "🔌"
    },
    {
        "id": 6,
        "nombre": "Smart TV OLED 55\" 4K UHD",
        "categoria": "Pantallas y TV",
        "descripcion": "HDR10+, tasa de refresco 120Hz, sonido envolvente Dolby.",
        "precio_b2c": 44900.00,
        "precio_antes": 52900.00,
        "descuento": "-15%",
        "tag": "ofertas",
        "precio_b2b": 39500.00,
        "min_b2b": 2,
        "stock": 15,
        "imagen": "🖥️"
    },
    {
        "id": 7,
        "nombre": "Audífonos Inalámbricos ANC Pro",
        "categoria": "Audio",
        "descripcion": "Cancelación activa de ruido, estuche de carga rápida, baja latencia.",
        "precio_b2c": 3999.00,
        "precio_antes": 4999.00,
        "descuento": "-20%",
        "tag": "ofertas mas-vendidos",
        "precio_b2b": 2900.00,
        "min_b2b": 6,
        "stock": 55,
        "imagen": "🎧"
    },
    {
        "id": 8,
        "nombre": "Smartwatch Serie 9 GPS 45mm",
        "categoria": "Smartwatch y Wearables",
        "descripcion": "Monitor de actividad, llamadas Bluetooth, resistencia al agua.",
        "precio_b2c": 5199.00,
        "precio_antes": 7999.00,
        "descuento": "-35%",
        "tag": "promociones ofertas",
        "precio_b2b": 3900.00,
        "min_b2b": 5,
        "stock": 45,
        "imagen": "⌚"
    },
    {
        "id": 9,
        "nombre": "Cámara de Seguridad Wi-Fi 360°",
        "categoria": "Hogar Inteligente",
        "descripcion": "Visión nocturna a color, audio bidireccional, alertas en app.",
        "precio_b2c": 2450.00,
        "precio_antes": 3100.00,
        "descuento": "-21%",
        "tag": "nuevos",
        "precio_b2b": 1850.00,
        "min_b2b": 5,
        "stock": 50,
        "imagen": "🏠"
    },
    {
        "id": 10,
        "nombre": "SSD NVMe PCIe 4.0 1TB",
        "categoria": "Componentes PC",
        "descripcion": "Lectura hasta 7,000 MB/s para PC de escritorio y laptops.",
        "precio_b2c": 4650.00,
        "precio_antes": 5800.00,
        "descuento": "-20%",
        "tag": "mas-vendidos",
        "precio_b2b": 3750.00,
        "min_b2b": 5,
        "stock": 70,
        "imagen": "🧩"
    },
    {
        "id": 11,
        "nombre": "Dron 4K con Gimbal de 3 Ejes",
        "categoria": "Cámaras y Drones",
        "descripcion": "Video 4K estabilizado, retorno automático, autonomía de 32 min.",
        "precio_b2c": 26900.00,
        "precio_antes": 32500.00,
        "descuento": "-17%",
        "tag": "nuevos",
        "precio_b2b": 22800.00,
        "min_b2b": 2,
        "stock": 12,
        "imagen": "📷"
    },
    {
        "id": 12,
        "nombre": "Router Wi-Fi 6 Empresarial Mesh",
        "categoria": "Electrónica en General",
        "descripcion": "Doble banda AX3000, soporte VPN y hasta 120 dispositivos.",
        "precio_b2c": 6800.00,
        "precio_antes": 8200.00,
        "descuento": "-17%",
        "tag": "promociones",
        "precio_b2b": 5400.00,
        "min_b2b": 5,
        "stock": 60,
        "imagen": "📡"
    }
]

ORDENES = {}
PUBLICACIONES_C2C = []
USUARIOS_CUENTA = {}
RECUPERACION_CODIGOS = {}
CORREOS_BIENVENIDA_ENVIADOS = set()
GASTO_ACUMULADO = {}
TIEMPO_ENTREGA_MAXIMO = "Su pedido llegará en 4 a 6 días como máximo."
TIEMPO_ACCESO_ESTIMADO = os.environ.get(
    "TIEMPO_ACCESO_ESTIMADO",
    "Acceso inmediato (hasta 1-2 minutos si requiere sincronización de correo)"
)


def _credenciales_smtp() -> tuple[str, str]:
    remitente = (os.environ.get("SMTP_EMAIL") or os.environ.get("MAIL_USERNAME") or "").strip()
    password = (os.environ.get("SMTP_APP_PASSWORD") or os.environ.get("MAIL_PASSWORD") or "").strip()
    return remitente, password


def enviar_correo_desde_tu_cuenta(destinatario: str, asunto: str, cuerpo_texto: str, cuerpo_html: str | None = None) -> tuple[bool, str]:
    """Envía correos usando tu correo SMTP configurado en variables de entorno (SMTP_EMAIL / SMTP_APP_PASSWORD)."""
    dest = (destinatario or "").strip()
    if not dest or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", dest):
        return False, "Correo de destino no válido o no indicado."

    remitente, password = _credenciales_smtp()
    if not remitente or not password:
        return False, "Configura SMTP_EMAIL y SMTP_APP_PASSWORD en las variables de entorno de Render."

    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = f"TechStore RD <{remitente}>"
    msg["To"] = dest
    msg["Reply-To"] = remitente
    msg.set_content(cuerpo_texto)
    if cuerpo_html:
        msg.add_alternative(cuerpo_html, subtype="html")

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
            smtp.login(remitente, password)
            smtp.send_message(msg)
        return True, f"Enviado desde {remitente}"
    except Exception as exc:
        app.logger.warning("Error enviando correo a %s: %s", dest, exc)
        return False, f"Error SMTP: {exc}"


def _enviar_correo_bienvenida_smtp(destinatario: str, usuario: str) -> None:
    texto = (
        f"Hola {usuario},\n\n"
        "¡Bienvenido a TechStore RD! Tu registro con este correo se completó correctamente.\n\n"
        f"Tiempo estimado para entrar: {TIEMPO_ACCESO_ESTIMADO}.\n"
        f"Plazo máximo de entrega en compras: {TIEMPO_ENTREGA_MAXIMO}\n"
    )
    html = f"""
    <html>
      <body>
        <h2>¡Bienvenido a TechStore RD!</h2>
        <p>Hola <strong>{_esc_xml(usuario)}</strong>, tu registro con este correo se completó correctamente.</p>
        <p><strong>Tiempo estimado para entrar:</strong> {_esc_xml(TIEMPO_ACCESO_ESTIMADO)}</p>
        <p><strong>Entrega en tienda:</strong> {_esc_xml(TIEMPO_ENTREGA_MAXIMO)}</p>
      </body>
    </html>
    """
    enviar_correo_desde_tu_cuenta(
        destinatario,
        "Bienvenido a TechStore RD — Confirmación de registro y acceso",
        texto,
        html,
    )


def notificar_bienvenida_si_correo(identificador: str) -> None:
    limpio = (identificador or "").strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", limpio):
        return
    clave = limpio.lower()
    if clave in CORREOS_BIENVENIDA_ENVIADOS:
        return
    CORREOS_BIENVENIDA_ENVIADOS.add(clave)
    threading.Thread(target=_enviar_correo_bienvenida_smtp, args=(limpio, limpio), daemon=True).start()


def firmar_xml_ecf(xml_contenido: str) -> str:
    """Firma digitalmente el contenido XML del e-CF usando SHA-256 + RSA."""
    firma_bytes = PRIVATE_KEY.sign(
        xml_contenido.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256()
    )
    return base64.b64encode(firma_bytes).decode("utf-8")


def generar_ecf_xml(orden: dict):
    """Construye el XML de Comprobante Fiscal Electrónico (e-CF) DGII firmado."""
    tipo_ecf = "31" if orden["modelo"] == "B2B" else "32"
    ncf = f"E{tipo_ecf}{str(orden['secuencia']).zfill(10)}"
    fecha_emision = _esc_xml(orden["fecha"])
    metodo_pago = _esc_xml(orden["metodo_pago"])
    rnc_comprador = _esc_xml(orden.get("rnc") or "000000000")
    nombre_comprador = _esc_xml(orden["cliente_nombre"])

    items_xml = ""
    for idx, item in enumerate(orden["items"], start=1):
        items_xml += f"""
        <Item>
            <NumeroLinea>{idx}</NumeroLinea>
            <NombreItem>{_esc_xml(item['nombre'])}</NombreItem>
            <CantidadItem>{int(item['cantidad'])}</CantidadItem>
            <PrecioUnitarioItem>{float(item['precio']):.2f}</PrecioUnitarioItem>
            <MontoItem>{float(item['subtotal']):.2f}</MontoItem>
        </Item>"""

    cuerpo_sin_firma = f"""<ECF>
    <Encabezado>
        <Version>1.0</Version>
        <IdDoc>
            <TipoeCF>{tipo_ecf}</TipoeCF>
            <eNCF>{ncf}</eNCF>
            <FechaEmision>{fecha_emision}</FechaEmision>
            <TipoPago>{metodo_pago}</TipoPago>
            <TiempoEntregaEstimado>{_esc_xml(TIEMPO_ENTREGA_MAXIMO)}</TiempoEntregaEstimado>
        </IdDoc>
        <Emisor>
            <RNCEmisor>131998877</RNCEmisor>
            <RazonSocialEmisor>TECHSTORE RD SRL</RazonSocialEmisor>
        </Emisor>
        <Comprador>
            <RNCComprador>{rnc_comprador}</RNCComprador>
            <RazonSocialComprador>{nombre_comprador}</RazonSocialComprador>
        </Comprador>
        <Totales>
            <MontoGravadoTotal>{float(orden['subtotal']):.2f}</MontoGravadoTotal>
            <TotalITBIS>{float(orden['itbis']):.2f}</TotalITBIS>
            <MontoTotal>{float(orden['total']):.2f}</MontoTotal>
        </Totales>
    </Encabezado>
    <DetallesItems>{items_xml}
    </DetallesItems>
</ECF>"""

    firma_digital = firmar_xml_ecf(cuerpo_sin_firma)
    codigo_seguridad = hashlib.sha256(firma_digital.encode("utf-8")).hexdigest()[:6].upper()

    xml_completo = f"""<?xml version="1.0" encoding="UTF-8"?>
{cuerpo_sin_firma.replace('</ECF>', '')}
    <Signature xmlns="http://www.w3.org/2000/09/xmldsig#">
        <SignedInfo>
            <SignatureMethod Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"/>
            <DigestMethod Algorithm="http://www.w3.org/2001/04/xmlenc#sha256"/>
        </SignedInfo>
        <SignatureValue>{firma_digital}</SignatureValue>
        <CodigoSeguridadDGII>{codigo_seguridad}</CodigoSeguridadDGII>
    </Signature>
</ECF>"""
    return xml_completo, ncf, codigo_seguridad


def generar_ubl_xml(orden: dict) -> str:
    """Genera intercambio estándar OASIS UBL 2.1 Invoice XML."""
    lineas_ubl = ""
    for idx, item in enumerate(orden["items"], start=1):
        lineas_ubl += f"""
    <cac:InvoiceLine>
        <cbc:ID>{idx}</cbc:ID>
        <cbc:InvoicedQuantity unitCode="NIU">{int(item['cantidad'])}</cbc:InvoicedQuantity>
        <cbc:LineExtensionAmount currencyID="DOP">{float(item['subtotal']):.2f}</cbc:LineExtensionAmount>
        <cac:Item>
            <cbc:Name>{_esc_xml(item['nombre'])}</cbc:Name>
        </cac:Item>
        <cac:Price>
            <cbc:PriceAmount currencyID="DOP">{float(item['precio']):.2f}</cbc:PriceAmount>
        </cac:Price>
    </cac:InvoiceLine>"""

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:UBLVersionID>2.1</cbc:UBLVersionID>
    <cbc:CustomizationID>urn:cen.eu:en16931:2017</cbc:CustomizationID>
    <cbc:ID>{_esc_xml(orden['id'])}</cbc:ID>
    <cbc:IssueDate>{_esc_xml(orden['fecha'][:10])}</cbc:IssueDate>
    <cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>
    <cbc:DocumentCurrencyCode>DOP</cbc:DocumentCurrencyCode>
    <cbc:Note>{_esc_xml(TIEMPO_ENTREGA_MAXIMO)}</cbc:Note>
    <cac:AccountingSupplierParty>
        <cac:Party>
            <cac:PartyName><cbc:Name>TechStore RD SRL</cbc:Name></cac:PartyName>
        </cac:Party>
    </cac:AccountingSupplierParty>
    <cac:AccountingCustomerParty>
        <cac:Party>
            <cac:PartyName><cbc:Name>{_esc_xml(orden['cliente_nombre'])}</cbc:Name></cac:PartyName>
        </cac:Party>
    </cac:AccountingCustomerParty>
    <cac:TaxTotal>
        <cbc:TaxAmount currencyID="DOP">{float(orden['itbis']):.2f}</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount currencyID="DOP">{float(orden['subtotal']):.2f}</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount currencyID="DOP">{float(orden['total']):.2f}</cbc:TaxInclusiveAmount>
        <cbc:PayableAmount currencyID="DOP">{float(orden['total']):.2f}</cbc:PayableAmount>
    </cac:LegalMonetaryTotal>{lineas_ubl}
</Invoice>"""


@app.route("/")
def index():
    return render_template("index.html", productos=PRODUCTOS)


@app.route("/api/auth/acceso-usuario", methods=["POST"])
@app.route("/api/auth/solicitar-2fa", methods=["POST"])
def acceso_usuario():
    data = request.get_json(silent=True) or {}
    usuario = str(data.get("usuario") or data.get("correo") or "").strip()
    if not usuario:
        return jsonify({"ok": False, "error": "Ingresa tu usuario o correo."}), 400

    es_nuevo = usuario not in USUARIOS_CUENTA
    if es_nuevo:
        USUARIOS_CUENTA[usuario] = {"usuario": usuario, "password_hash": ""}
        notificar_bienvenida_si_correo(usuario)

    session["usuario_activo"] = usuario
    session["otp_correo"] = usuario
    session["autenticado"] = True
    return jsonify({
        "ok": True,
        "usuario": usuario,
        "correo": usuario,
        "tiempo_acceso": TIEMPO_ACCESO_ESTIMADO,
        "mensaje": f"Usuario {usuario} confirmado. {TIEMPO_ACCESO_ESTIMADO}."
    })


@app.route("/api/auth/verificar-2fa", methods=["POST"])
def verificar_2fa():
    data = request.get_json(silent=True) or {}
    usuario = str(data.get("usuario") or data.get("correo") or session.get("usuario_activo") or "Cliente").strip()
    session["usuario_activo"] = usuario
    session["otp_correo"] = usuario
    session["autenticado"] = True
    return jsonify({"ok": True, "usuario": usuario, "correo": usuario})


@app.route("/api/auth/login", methods=["POST"])
def login_usuario_password():
    data = request.get_json(silent=True) or {}
    usuario = str(data.get("usuario", "")).strip()
    password = str(data.get("password", "")).strip()

    if not usuario or not password:
        return jsonify({"ok": False, "error": "Ingresa tu usuario y contraseña."}), 400

    clave_hash = _hash_password(password)
    cuenta = USUARIOS_CUENTA.get(usuario)

    if cuenta is None:
        USUARIOS_CUENTA[usuario] = {"usuario": usuario, "password_hash": clave_hash}
        notificar_bienvenida_si_correo(usuario)
    elif cuenta["password_hash"] and cuenta["password_hash"] != clave_hash:
        return jsonify({"ok": False, "error": "Contraseña incorrecta."}), 401
    elif not cuenta["password_hash"]:
        cuenta["password_hash"] = clave_hash
        notificar_bienvenida_si_correo(usuario)

    session["usuario_activo"] = usuario
    session["otp_correo"] = usuario
    session["autenticado"] = True
    return jsonify({
        "ok": True,
        "usuario": usuario,
        "tiempo_acceso": TIEMPO_ACCESO_ESTIMADO,
        "mensaje": f"Sesión iniciada como {usuario}."
    })


@app.route("/api/auth/registro-bienvenida", methods=["POST"])
def registro_bienvenida():
    data = request.get_json(silent=True) or {}
    usuario = str(data.get("usuario") or data.get("correo") or "").strip()
    password = str(data.get("password") or "").strip()

    if not usuario:
        return jsonify({"ok": False, "error": "Ingresa tu usuario o correo."}), 400

    cuenta = USUARIOS_CUENTA.get(usuario)
    if cuenta is None:
        USUARIOS_CUENTA[usuario] = {
            "usuario": usuario,
            "password_hash": _hash_password(password) if password else ""
        }
    elif password:
        if cuenta["password_hash"] and cuenta["password_hash"] != _hash_password(password):
            return jsonify({"ok": False, "error": "Contraseña incorrecta."}), 401
        cuenta["password_hash"] = _hash_password(password)

    notificar_bienvenida_si_correo(usuario)

    session["usuario_activo"] = usuario
    session["otp_correo"] = usuario
    session["autenticado"] = True
    return jsonify({
        "ok": True,
        "usuario": usuario,
        "tiempo_acceso": TIEMPO_ACCESO_ESTIMADO,
        "bienvenida": f"¡Bienvenido a TechStore RD, {usuario}! {TIEMPO_ACCESO_ESTIMADO}."
    })


@app.route("/api/auth/logout", methods=["POST"])
def cerrar_sesion():
    session.pop("usuario_activo", None)
    session.pop("otp_correo", None)
    session["autenticado"] = False
    return jsonify({"ok": True, "mensaje": "Sesión cerrada correctamente."})


@app.route("/api/auth/recuperar-solicitar", methods=["POST"])
def recuperar_solicitar():
    data = request.get_json(silent=True) or {}
    usuario = str(data.get("usuario", "")).strip()
    if not usuario:
        return jsonify({"ok": False, "error": "Ingresa tu usuario o correo para cambiar la contraseña."}), 400

    codigo = f"{random.randint(100000, 999999)}"
    RECUPERACION_CODIGOS[usuario] = codigo
    return jsonify({
        "ok": True,
        "codigo_demo": codigo,
        "mensaje": f"Código de cambio generado para {usuario}."
    })


@app.route("/api/auth/recuperar-confirmar", methods=["POST"])
def recuperar_confirmar():
    data = request.get_json(silent=True) or {}
    usuario = str(data.get("usuario", "")).strip()
    codigo = str(data.get("codigo", "")).strip()
    nueva_password = str(data.get("nueva_password", "")).strip()

    if not usuario or not codigo or not nueva_password:
        return jsonify({"ok": False, "error": "Completa usuario, código y nueva contraseña."}), 400

    if RECUPERACION_CODIGOS.get(usuario) != codigo:
        return jsonify({"ok": False, "error": "Código inválido."}), 401

    USUARIOS_CUENTA[usuario] = {
        "usuario": usuario,
        "password_hash": _hash_password(nueva_password)
    }
    RECUPERACION_CODIGOS.pop(usuario, None)
    session["usuario_activo"] = usuario
    session["otp_correo"] = usuario
    session["autenticado"] = True
    return jsonify({
        "ok": True,
        "usuario": usuario,
        "mensaje": "Contraseña actualizada correctamente."
    })


@app.route("/api/c2c-c2b", methods=["POST"])
def registrar_oferta_c2c():
    data = request.get_json(silent=True) or {}
    tipo = str(data.get("tipo", "C2C")).strip() or "C2C"
    try:
        precio = float(data.get("precio", 0))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Precio inválido."}), 400

    registro = {
        "id": str(uuid.uuid4())[:8].upper(),
        "tipo": tipo,
        "vendedor": str(data.get("vendedor", "")).strip(),
        "producto": str(data.get("producto", "")).strip(),
        "precio": precio,
        "estado": "Publicado en Marketplace" if tipo == "C2C" else "En evaluación de compra por TechStore"
    }
    PUBLICACIONES_C2C.append(registro)
    return jsonify({"ok": True, "registro": registro, "lista": PUBLICACIONES_C2C})


@app.route("/api/checkout", methods=["POST"])
def procesar_checkout():
    """Cierre de compra con ITBIS, gasto acumulado, envío de factura desde tu correo y emisión e-CF / UBL."""
    data = request.get_json(silent=True) or {}

    if not data.get("acepta_privacidad"):
        return jsonify({"ok": False, "error": "Debes aceptar la Política de Protección de Datos."}), 400

    modelo = data.get("modelo", "B2C")
    items_req = data.get("items", [])
    if not isinstance(items_req, list) or not items_req:
        return jsonify({"ok": False, "error": "El carrito está vacío."}), 400

    items_procesados = []
    subtotal = 0.0

    for item_r in items_req:
        if not isinstance(item_r, dict):
            continue
        prod = next((p for p in PRODUCTOS if p["id"] == item_r.get("id")), None)
        if not prod:
            continue
        try:
            cant = int(item_r.get("cantidad", 0))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": f"Cantidad inválida para '{prod['nombre']}'."}), 400

        if cant <= 0:
            continue

        if modelo == "B2B" and cant < prod["min_b2b"]:
            return jsonify({
                "ok": False,
                "error": f"En modo B2B, '{prod['nombre']}' requiere mínimo {prod['min_b2b']} unidades."
            }), 400

        precio_unit = prod["precio_b2b"] if modelo == "B2B" else prod["precio_b2c"]
        sub = round(precio_unit * cant, 2)
        subtotal = round(subtotal + sub, 2)
        items_procesados.append({
            "id": prod["id"],
            "nombre": prod["nombre"],
            "imagen": prod["imagen"],
            "cantidad": cant,
            "precio": precio_unit,
            "subtotal": sub
        })

    if not items_procesados:
        return jsonify({"ok": False, "error": "No hay productos válidos en el carrito."}), 400

    itbis = round(subtotal * 0.18, 2)
    total = round(subtotal + itbis, 2)
    orden_id = f"ORD-{str(uuid.uuid4())[:6].upper()}"
    secuencia = len(ORDENES) + 1
    usuario_cliente = str(data.get("usuario") or session.get("usuario_activo") or data.get("nombre") or "Cliente").strip()
    correo_factura = str(data.get("correo_factura") or (usuario_cliente if "@" in usuario_cliente else "")).strip()
    metodo_pago = str(data.get("metodo_pago") or "Tarjeta Crédito / Débito").strip()
    detalle_pago = str(data.get("detalle_pago") or "").strip()

    orden = {
        "id": orden_id,
        "secuencia": secuencia,
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "modelo": modelo,
        "usuario": usuario_cliente,
        "cliente_nombre": str(data.get("nombre", "")).strip() or usuario_cliente,
        "cliente_correo": correo_factura or usuario_cliente,
        "rnc": str(data.get("rnc", "")).strip(),
        "direccion": str(data.get("direccion", "")).strip(),
        "metodo_pago": metodo_pago,
        "detalle_pago": detalle_pago,
        "tiempo_entrega": TIEMPO_ENTREGA_MAXIMO,
        "items": items_procesados,
        "subtotal": subtotal,
        "itbis": itbis,
        "total": total,
        "cancelada": False,
        "reembolso_estado": None,
        "estado_entrega": "Pago Confirmado -> En Preparación en Almacén (Entrega en 4 a 6 días como máximo)"
    }

    xml_ecf, ncf, cod_seg = generar_ecf_xml(orden)
    xml_ubl = generar_ubl_xml(orden)

    orden["ncf"] = ncf
    orden["codigo_seguridad"] = cod_seg
    orden["xml_ecf"] = xml_ecf
    orden["xml_ubl"] = xml_ubl
    ORDENES[orden_id] = orden

    gasto_actual = round(GASTO_ACUMULADO.get(usuario_cliente, 0.0) + total, 2)
    GASTO_ACUMULADO[usuario_cliente] = gasto_actual

    detalle_items = "\n".join(
        f"- {it['nombre']} x{it['cantidad']}: RD$ {it['subtotal']:,.2f}" for it in items_procesados
    )
    cuerpo_correo = (
        f"Gracias por tu compra en TechStore RD.\n\n"
        f"Orden: {orden_id} | e-NCF: {ncf} | Código DGII: {cod_seg}\n"
        f"Cliente: {orden['cliente_nombre']}\n"
        f"Método de pago: {metodo_pago}"
        + (f" ({detalle_pago})" if detalle_pago else "")
        + f"\n\nProductos:\n{detalle_items}\n\n"
        f"Subtotal: RD$ {subtotal:,.2f}\n"
        f"ITBIS (18%): RD$ {itbis:,.2f}\n"
        f"Total pagado: RD$ {total:,.2f}\n"
        f"Total gastado en la app: RD$ {gasto_actual:,.2f}\n"
        f"{TIEMPO_ENTREGA_MAXIMO}"
    )
    enviado_correo, detalle_correo = enviar_correo_desde_tu_cuenta(
        correo_factura,
        f"Factura TechStore RD — {orden_id} ({ncf})",
        cuerpo_correo,
    )

    return jsonify({
        "ok": True,
        "orden": orden,
        "correo_enviado": enviado_correo,
        "detalle_correo": detalle_correo,
        "gasto_total_usuario": gasto_actual,
    })


@app.route("/api/orden/<orden_id>/cancelar-reembolso", methods=["POST"])
def cancelar_orden_reembolso(orden_id):
    """Cancela una orden activa, registra el reembolso y resta el monto del gasto acumulado."""
    orden = ORDENES.get(orden_id)
    if not orden:
        return jsonify({"ok": False, "error": "Orden no encontrada."}), 404
    if orden.get("cancelada"):
        return jsonify({"ok": False, "error": "Esta orden ya fue cancelada y reembolsada."}), 400

    orden["cancelada"] = True
    orden["reembolso_estado"] = f"Pedido cancelado · Reembolso emitido por RD$ {orden['total']:,.2f}"
    orden["estado_entrega"] = orden["reembolso_estado"]

    usuario = orden.get("usuario") or "Cliente"
    gasto_restante = round(max(0.0, GASTO_ACUMULADO.get(usuario, 0.0) - float(orden["total"])), 2)
    GASTO_ACUMULADO[usuario] = gasto_restante

    enviar_correo_desde_tu_cuenta(
        orden.get("cliente_correo", ""),
        f"Cancelación y reembolso — Orden {orden_id}",
        f"Tu orden {orden_id} fue cancelada y se procesó el reembolso de RD$ {orden['total']:,.2f}.",
    )

    return jsonify({
        "ok": True,
        "orden": orden,
        "gasto_total_usuario": gasto_restante,
    })


@app.route("/api/orden/<orden_id>/estado", methods=["POST"])
def avanzar_estado(orden_id):
    """Trazabilidad del proceso de compra (Del catálogo a la entrega)."""
    orden = ORDENES.get(orden_id)
    if not orden:
        return jsonify({"ok": False}), 404
    if orden.get("cancelada"):
        return jsonify({"ok": True, "estado": orden["estado_entrega"]})

    estados = [
        "Pago Confirmado -> En Preparación en Almacén (Entrega en 4 a 6 días como máximo)",
        "Despachado -> En Ruta de Entrega (Llegada estimada: 4 a 6 días como máximo)",
        "Entregado al Cliente (Firma Digital Recibida)"
    ]
    actual = orden["estado_entrega"]
    idx = estados.index(actual) if actual in estados else 0
    orden["estado_entrega"] = estados[min(idx + 1, len(estados) - 1)]
    return jsonify({"ok": True, "estado": orden["estado_entrega"]})


@app.route("/api/descargar/<tipo>/<orden_id>")
def descargar_xml(tipo, orden_id):
    orden = ORDENES.get(orden_id)
    if not orden:
        return "Orden no encontrada", 404
    contenido = orden["xml_ecf"] if tipo == "ecf" else orden["xml_ubl"]
    nombre_archivo = f"{orden['ncf']}_eCF_firmado.xml" if tipo == "ecf" else f"{orden['id']}_UBL_2.1.xml"
    return Response(
        contenido,
        mimetype="application/xml",
        headers={"Content-Disposition": f"attachment;filename={nombre_archivo}"}
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))