import os
import xml.sax.saxutils as saxutils
import uuid
import base64
import hashlib
import random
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


# Catálogo de productos (Requisito 2: Producto o servicio)
PRODUCTOS = [
    {
        "id": 1,
        "nombre": "Laptop Empresarial Pro 15\"",
        "categoria": "Computadoras",
        "descripcion": "Intel Core i7, 16GB RAM, 512GB NVMe, Windows 11 Pro.",
        "precio_b2c": 48500.00,
        "precio_b2b": 42000.00,
        "min_b2b": 3,
        "stock": 25,
        "imagen": "💻"
    },
    {
        "id": 2,
        "nombre": "Monitor IPS 27\" 4K UHD",
        "categoria": "Periféricos",
        "descripcion": "Panel IPS antirreflejo, USB-C 65W, ajuste de altura.",
        "precio_b2c": 19500.00,
        "precio_b2b": 16800.00,
        "min_b2b": 5,
        "stock": 40,
        "imagen": "🖥️"
    },
    {
        "id": 3,
        "nombre": "Router Wi-Fi 6 Empresarial Mesh",
        "categoria": "Redes",
        "descripcion": "Doble banda AX3000, soporte VPN y hasta 120 dispositivos.",
        "precio_b2c": 6800.00,
        "precio_b2b": 5400.00,
        "min_b2b": 5,
        "stock": 60,
        "imagen": "📡"
    },
    {
        "id": 4,
        "nombre": "Lector Biométrico USB / 2FA Key",
        "categoria": "Seguridad",
        "descripcion": "Llave física FIDO2 / U2F para autenticación multifactor.",
        "precio_b2c": 3200.00,
        "precio_b2b": 2500.00,
        "min_b2b": 10,
        "stock": 100,
        "imagen": "🔐"
    }
]

# Almacenamiento en memoria para la sesión de demostración
ORDENES = {}
PUBLICACIONES_C2C = []


def firmar_xml_ecf(xml_contenido: str) -> str:
    """Firma digitalmente el contenido XML del e-CF usando SHA-256 + RSA (Requisito 7)."""
    firma_bytes = PRIVATE_KEY.sign(
        xml_contenido.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256()
    )
    return base64.b64encode(firma_bytes).decode("utf-8")


def generar_ecf_xml(orden: dict):
    """Construye el XML de Comprobante Fiscal Electrónico (e-CF) DGII firmado."""
    tipo_ecf = "31" if orden["modelo"] == "B2B" else "32"  # E31 Crédito Fiscal / E32 Consumo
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
    """Genera intercambio estándar OASIS UBL 2.1 Invoice XML (Requisito 8)."""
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


@app.route("/api/auth/solicitar-2fa", methods=["POST"])
def solicitar_2fa():
    """Requisito 5: Seguridad - Autenticación en dos factores (2FA)."""
    data = request.get_json(silent=True) or {}
    correo = str(data.get("correo", "")).strip()
    if not correo:
        return jsonify({"ok": False, "error": "Ingresa un correo válido."}), 400

    codigo = str(random.randint(100000, 999999))
    session["otp_codigo"] = codigo
    session["otp_correo"] = correo
    return jsonify({
        "ok": True,
        "mensaje": f"Código 2FA enviado a {correo}",
        "codigo_demo": codigo
    })


@app.route("/api/auth/verificar-2fa", methods=["POST"])
def verificar_2fa():
    data = request.get_json(silent=True) or {}
    codigo = str(data.get("codigo", "")).strip()
    if codigo and codigo == session.get("otp_codigo"):
        session["autenticado"] = True
        return jsonify({"ok": True, "correo": session.get("otp_correo")})
    return jsonify({"ok": False, "error": "Código 2FA incorrecto."}), 401


@app.route("/api/c2c-c2b", methods=["POST"])
def registrar_oferta_c2c():
    """Requisito 1: Soporte para modelos C2C (venta entre usuarios) y C2B (usuario vende a la empresa)."""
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
    """Requisitos 1, 3, 4, 5, 6, 7 y 8 integrados en el cierre de compra."""
    data = request.get_json(silent=True) or {}
    if not session.get("autenticado"):
        return jsonify({"ok": False, "error": "Debes completar la verificación de seguridad 2FA antes de pagar."}), 403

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
            "nombre": prod["nombre"],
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

    orden = {
        "id": orden_id,
        "secuencia": secuencia,
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "modelo": modelo,
        "cliente_nombre": str(data.get("nombre", "")).strip(),
        "cliente_correo": session.get("otp_correo"),
        "rnc": str(data.get("rnc", "")).strip(),
        "direccion": str(data.get("direccion", "")).strip(),
        "metodo_pago": str(data.get("metodo_pago", "")).strip(),
        "items": items_procesados,
        "subtotal": subtotal,
        "itbis": itbis,
        "total": total,
        "estado_entrega": "Pago Confirmado -> En Preparación en Almacén"
    }

    xml_ecf, ncf, cod_seg = generar_ecf_xml(orden)
    xml_ubl = generar_ubl_xml(orden)

    orden["ncf"] = ncf
    orden["codigo_seguridad"] = cod_seg
    orden["xml_ecf"] = xml_ecf
    orden["xml_ubl"] = xml_ubl
    ORDENES[orden_id] = orden

    return jsonify({"ok": True, "orden": orden})


@app.route("/api/orden/<orden_id>/estado", methods=["POST"])
def avanzar_estado(orden_id):
    """Requisito 3: Trazabilidad del proceso de compra (Del catálogo a la entrega)."""
    orden = ORDENES.get(orden_id)
    if not orden:
        return jsonify({"ok": False}), 404
    estados = [
        "Pago Confirmado -> En Preparación en Almacén",
        "Despachado -> En Ruta de Entrega",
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