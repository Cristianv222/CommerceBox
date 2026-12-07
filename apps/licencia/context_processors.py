from .services import estado_licencia, licencia_habilitada


def licencia(request):
    if not licencia_habilitada() or not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {}
    try:
        return {'licencia': estado_licencia()}
    except Exception:
        return {}
