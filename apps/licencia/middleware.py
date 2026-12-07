import logging

from django.http import JsonResponse
from django.shortcuts import render

from .services import estado_licencia, licencia_habilitada

logger = logging.getLogger(__name__)

RUTAS_LIBRES = ('/licencia/', '/static/', '/media/', '/health', '/manifest.json', '/favicon.ico', '/logout/')


class LicenciaMiddleware:
    """Bloquea todo el sistema cuando la licencia pasó el periodo de gracia."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if licencia_habilitada() and not request.path.startswith(RUTAS_LIBRES):
            try:
                estado = estado_licencia()
            except Exception as e:  # nunca tumbar el sistema por un fallo aquí (p.ej. migración pendiente)
                logger.error(f"No se pudo verificar la licencia: {e}")
                estado = None
            if estado and estado['fase'] == 'BLOQUEADO':
                es_api = (request.path.startswith('/api/')
                          or request.headers.get('x-requested-with') == 'XMLHttpRequest'
                          or 'application/json' in request.headers.get('accept', ''))
                if es_api:
                    return JsonResponse({'success': False, 'error': 'Licencia vencida. Sistema bloqueado.',
                                         'licencia_bloqueada': True}, status=402)
                return render(request, 'licencia/bloqueado.html', {'licencia': estado}, status=402)
        return self.get_response(request)
