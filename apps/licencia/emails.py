"""Envío de correos al administrador (comprobantes de pago y solicitudes de ayuda) vía Resend."""
import html
import logging
import os

from django.conf import settings
from django.urls import reverse

logger = logging.getLogger(__name__)


def _destino():
    return getattr(settings, 'LICENCIA_EMAIL_ADMIN', '')


def _negocio():
    try:
        from apps.system_configuration.models import ConfiguracionSistema
        return ConfiguracionSistema.get_config().nombre_empresa or 'CommerceBox'
    except Exception:
        return 'CommerceBox'


def _enviar(asunto, cuerpo_html, adjuntos):
    import resend
    api_key = str(getattr(settings, 'RESEND_API_KEY', '') or os.getenv('RESEND_API_KEY', '')).strip()
    if not api_key:
        raise RuntimeError('RESEND_API_KEY no configurada')
    if not _destino():
        raise RuntimeError('LICENCIA_EMAIL_ADMIN no configurado')
    resend.api_key = api_key
    resend.Emails.send({
        'from': getattr(settings, 'DEFAULT_FROM_EMAIL', 'onboarding@resend.dev'),
        'to': [_destino()],
        'subject': asunto,
        'html': cuerpo_html,
        'attachments': adjuntos,
    })


def _boton(url, texto, color):
    return (f'<a href="{html.escape(url)}" style="display:inline-block;padding:12px 22px;margin:4px;'
            f'background:{color};color:#fff;text-decoration:none;border-radius:8px;font-weight:bold">{texto}</a>')


def enviar_comprobante(pago, request, estado):
    negocio = _negocio()
    base = request.build_absolute_uri(reverse('licencia:revisar', args=[pago.token]))
    pago.comprobante.open('rb')
    try:
        contenido = pago.comprobante.read()
    finally:
        pago.comprobante.close()
    nombre_archivo = os.path.basename(pago.comprobante.name)
    cuerpo = f"""
    <div style="font-family:sans-serif;max-width:600px;margin:auto;color:#1e293b">
      <h2 style="color:#1A237E">💳 Comprobante de pago de licencia</h2>
      <table style="width:100%;font-size:14px">
        <tr><td><b>Negocio:</b></td><td>{html.escape(negocio)}</td></tr>
        <tr><td><b>Sistema:</b></td><td>{html.escape(request.get_host())}</td></tr>
        <tr><td><b>Subido por:</b></td><td>{html.escape(pago.subido_por or '-')}</td></tr>
        <tr><td><b>N° comprobante:</b></td><td>{html.escape(pago.numero_comprobante or '-')}</td></tr>
        <tr><td><b>Valor pagado:</b></td><td>${pago.monto if pago.monto is not None else '-'}</td></tr>
        <tr><td><b>Corte actual:</b></td><td>{estado['vencimiento_texto']} (fase: {estado['fase']})</td></tr>
        <tr><td><b>Nota:</b></td><td>{html.escape(pago.nota or '-')}</td></tr>
      </table>
      <p>El comprobante va adjunto. Al aprobar, el sistema se desbloquea y la licencia queda hasta el próximo día 5.</p>
      <p>{_boton(base + '?accion=aprobar', '✅ Aprobar pago', '#16a34a')}
         {_boton(base + '?accion=rechazar', '❌ Rechazar', '#dc2626')}</p>
      <p style="font-size:12px;color:#64748b">Se abrirá una página para confirmar. Cada enlace sirve una sola vez.</p>
    </div>"""
    _enviar(f"[{negocio}] Comprobante de pago de licencia", cuerpo,
            [{'filename': nombre_archivo, 'content': list(contenido)}])


def enviar_ayuda(request, motivo, descripcion, foto):
    negocio = _negocio()
    user = request.user
    usuario = (getattr(user, 'get_full_name', lambda: '')() or getattr(user, 'username', '') or str(user))
    email_user = getattr(user, 'email', '') or '-'
    adjuntos = []
    if foto:
        adjuntos.append({'filename': os.path.basename(foto.name), 'content': list(foto.read())})
    cuerpo = f"""
    <div style="font-family:sans-serif;max-width:600px;margin:auto;color:#1e293b">
      <h2 style="color:#1A237E">🆘 Solicitud de ayuda</h2>
      <table style="width:100%;font-size:14px">
        <tr><td><b>Negocio:</b></td><td>{html.escape(negocio)}</td></tr>
        <tr><td><b>Sistema:</b></td><td>{html.escape(request.get_host())}</td></tr>
        <tr><td><b>Usuario:</b></td><td>{html.escape(usuario)} ({html.escape(email_user)})</td></tr>
        <tr><td><b>Motivo:</b></td><td>{html.escape(motivo)}</td></tr>
        <tr><td><b>Página:</b></td><td>{html.escape(request.POST.get('pagina', '-'))}</td></tr>
        <tr><td><b>Navegador:</b></td><td style="font-size:12px">{html.escape(request.META.get('HTTP_USER_AGENT', '-'))}</td></tr>
      </table>
      <h3>Descripción</h3>
      <p style="white-space:pre-wrap;background:#f1f5f9;padding:12px;border-radius:8px">{html.escape(descripcion)}</p>
      <p>{'📎 Captura adjunta.' if foto else 'Sin captura adjunta.'}</p>
    </div>"""
    _enviar(f"[{negocio}] Ayuda: {motivo}", cuerpo, adjuntos)
