import logging
import os
from datetime import timedelta

import mimetypes
import uuid

from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from . import emails
from .models import PagoLicencia
from .services import aprobar_pago, estado_licencia, fecha_larga, rechazar_pago

logger = logging.getLogger(__name__)

MAX_BYTES = 5 * 1024 * 1024
EXT_COMPROBANTE = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.pdf'}
EXT_FOTO = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.gif'}


def _validar_archivo(f, extensiones):
    if not f:
        return 'Adjunta un archivo.'
    if os.path.splitext(f.name)[1].lower() not in extensiones:
        return 'Formato no permitido. Usa una imagen (JPG, PNG) o PDF.'
    if f.size > MAX_BYTES:
        return 'El archivo pesa más de 5 MB.'
    return None


@ensure_csrf_cookie
def bloqueado(request):
    return render(request, 'licencia/bloqueado.html', {'licencia': estado_licencia()}, status=402)


@require_POST
def subir_comprobante(request):
    """Lo usa la pantalla de bloqueo (sin sesión) y la barra de aviso (con sesión)."""
    f = request.FILES.get('comprobante')
    error = _validar_archivo(f, EXT_COMPROBANTE)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)

    hace_24h = timezone.now() - timedelta(hours=24)
    if PagoLicencia.objects.filter(creado__gte=hace_24h).count() >= 5:
        return JsonResponse({'success': False,
                             'error': 'Ya se enviaron varios comprobantes hoy. Espera la revisión o contacta a soporte.'},
                            status=429)

    if request.user.is_authenticated:
        quien = request.user.get_full_name() or request.user.get_username()
    else:
        quien = (request.POST.get('nombre') or '').strip()[:150] or 'Sin sesión'

    f.name = f"{uuid.uuid4().hex}{os.path.splitext(f.name)[1].lower()}"
    pago = PagoLicencia.objects.create(
        comprobante=f,
        nota=(request.POST.get('nota') or '').strip()[:1000],
        subido_por=quien,
    )
    try:
        emails.enviar_comprobante(pago, request, estado_licencia())
        pago.email_enviado = True
        pago.save(update_fields=['email_enviado'])
    except Exception as e:
        logger.error(f"Error enviando comprobante de licencia por email: {e}", exc_info=True)
        pago.error_email = str(e)
        pago.save(update_fields=['error_email'])
        return JsonResponse({'success': False,
                             'error': 'El comprobante se guardó pero no se pudo notificar. Contacta a soporte.'},
                            status=502)
    return JsonResponse({'success': True,
                         'mensaje': 'Comprobante enviado. Se activará apenas sea aprobado.'})


@ensure_csrf_cookie
def revisar_pago(request, token):
    """Página a la que llevan los botones del correo. Requiere confirmar con POST."""
    try:
        pago = PagoLicencia.objects.get(token=token)
    except PagoLicencia.DoesNotExist:
        raise Http404('Enlace inválido')

    resultado = None
    if request.method == 'POST' and pago.estado == 'PENDIENTE':
        accion = request.POST.get('accion')
        if accion == 'aprobar':
            pago = aprobar_pago(pago)
            resultado = f"Pago aprobado. Sistema activo hasta el {fecha_larga(pago.vencimiento_nuevo)}."
        elif accion == 'rechazar':
            pago = rechazar_pago(pago)
            resultado = 'Pago rechazado. El cliente deberá subir otro comprobante.'

    return render(request, 'licencia/revisar.html', {
        'pago': pago,
        'accion': request.GET.get('accion', ''),
        'resultado': resultado,
        'es_pdf': pago.comprobante.name.lower().endswith('.pdf'),
        'licencia': estado_licencia(),
    })


@require_POST
def ayuda(request):
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'error': 'Sesión expirada. Vuelve a iniciar sesión.'}, status=401)
    motivo = (request.POST.get('motivo') or 'Otro').strip()[:100]
    descripcion = (request.POST.get('descripcion') or '').strip()[:5000]
    if len(descripcion) < 5:
        return JsonResponse({'success': False, 'error': 'Describe el problema.'}, status=400)
    foto = request.FILES.get('foto')
    if foto:
        error = _validar_archivo(foto, EXT_FOTO)
        if error:
            return JsonResponse({'success': False, 'error': error}, status=400)
    try:
        emails.enviar_ayuda(request, motivo, descripcion, foto)
    except Exception as e:
        logger.error(f"Error enviando solicitud de ayuda: {e}", exc_info=True)
        return JsonResponse({'success': False, 'error': 'No se pudo enviar. Intenta de nuevo en unos minutos.'},
                            status=502)
    return JsonResponse({'success': True, 'mensaje': 'Solicitud enviada. Te contactaremos pronto.'})


def archivo_comprobante(request, token):
    """Sirve el comprobante solo a quien tiene el enlace del correo."""
    try:
        pago = PagoLicencia.objects.get(token=token)
    except PagoLicencia.DoesNotExist:
        raise Http404()
    tipo = mimetypes.guess_type(pago.comprobante.name)[0] or 'application/octet-stream'
    resp = FileResponse(pago.comprobante.open('rb'), content_type=tipo)
    resp['Content-Disposition'] = f'inline; filename="{os.path.basename(pago.comprobante.name)}"'
    resp['X-Content-Type-Options'] = 'nosniff'
    return resp
