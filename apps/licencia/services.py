"""
Lógica de la licencia mensual (zona horaria de Ecuador).

Calendario de cada mes (corte = día 5, gracia = 3 días):
  día 1-4  -> AVISO      barra amarilla/naranja
  día 5    -> VENCE_HOY  barra roja
  día 6-8  -> GRACIA     barra roja parpadeando + aviso emergente repetido
  día 9+   -> BLOQUEADO  pantalla de bloqueo
Si ya pagó (el corte pasó al mes siguiente) -> OK, sin barra hasta el día 1.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Licencia, PagoLicencia

TZ_EC = ZoneInfo('America/Guayaquil')
DIA_CORTE = 5
DIA_INICIO_AVISO = 1

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio',
         'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']


def hoy_ecuador() -> date:
    return timezone.now().astimezone(TZ_EC).date()


def fecha_larga(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def siguiente_corte(despues_de: date) -> date:
    """Primer día 5 estrictamente posterior a `despues_de`."""
    y, m = despues_de.year, despues_de.month
    if despues_de.day < DIA_CORTE:
        return date(y, m, DIA_CORTE)
    m += 1
    if m > 12:
        y, m = y + 1, 1
    return date(y, m, DIA_CORTE)


def obtener_licencia() -> Licencia:
    lic = Licencia.objects.first()
    if lic is None:
        # Primera vez: el primer corte es el próximo día 5 (no cobra el mes en curso)
        lic = Licencia.objects.create(vencimiento=siguiente_corte(hoy_ecuador()))
    return lic


def licencia_habilitada() -> bool:
    return getattr(settings, 'LICENCIA_ACTIVA', True)


def estado_licencia(hoy: date = None) -> dict:
    hoy = hoy or hoy_ecuador()
    lic = obtener_licencia()
    venc = lic.vencimiento
    fin_gracia = venc + timedelta(days=lic.dias_gracia)
    inicio_aviso = date(venc.year, venc.month, DIA_INICIO_AVISO)

    if hoy < inicio_aviso:
        fase = 'OK'
    elif hoy < venc:
        fase = 'AVISO'
    elif hoy == venc:
        fase = 'VENCE_HOY'
    elif hoy <= fin_gracia:
        fase = 'GRACIA'
    else:
        fase = 'BLOQUEADO'

    # Progreso del ciclo (del corte anterior al próximo) para la barra del encabezado
    ciclo_inicio = date(venc.year - 1, 12, DIA_CORTE) if venc.month == 1 else date(venc.year, venc.month - 1, DIA_CORTE)
    total = max((venc - ciclo_inicio).days, 1)
    porcentaje = min(max(round((hoy - ciclo_inicio).days / total * 100), 0), 100)
    nivel = {'OK': 'ok', 'AVISO': 'aviso'}.get(fase, 'critico')
    if fase == 'GRACIA':
        texto_corto = f"Vencida, bloqueo en {max((fin_gracia - hoy).days + 1, 1)} d"
    elif fase == 'VENCE_HOY':
        texto_corto = 'Vence hoy'
    else:
        d = (venc - hoy).days
        texto_corto = f"{d} día{'s' if d != 1 else ''}"

    pendiente = PagoLicencia.objects.filter(estado='PENDIENTE').exists()
    ultimo = PagoLicencia.objects.first()  # el más reciente
    rechazo = ultimo if (ultimo and ultimo.estado == 'RECHAZADO') else None
    return {
        'ultimo_rechazo_motivo': rechazo.motivo_rechazo if rechazo else '',
        'ultimo_rechazo_numero': rechazo.numero_comprobante if rechazo else '',
        'hay_rechazo': bool(rechazo),
        'porcentaje': porcentaje,
        'nivel': nivel,
        'texto_corto': texto_corto,
        'fase': fase,
        'vencimiento': venc,
        'vencimiento_texto': fecha_larga(venc),
        'fin_gracia': fin_gracia,
        'fin_gracia_texto': fecha_larga(fin_gracia),
        'dias_para_corte': (venc - hoy).days,
        'dias_para_bloqueo': (fin_gracia - hoy).days,
        'pago_pendiente': pendiente,
        'mostrar_barra': fase in ('AVISO', 'VENCE_HOY', 'GRACIA'),
    }


@transaction.atomic
def aprobar_pago(pago: PagoLicencia) -> PagoLicencia:
    pago = PagoLicencia.objects.select_for_update().get(pk=pago.pk)
    if pago.estado != 'PENDIENTE':
        return pago
    lic = Licencia.objects.select_for_update().get(pk=obtener_licencia().pk)
    hoy = hoy_ecuador()
    # El corte siempre es el día 5: pague antes, el mismo día o tarde,
    # queda cubierto hasta el siguiente día 5.
    nuevo = siguiente_corte(max(hoy, lic.vencimiento))
    pago.vencimiento_anterior = lic.vencimiento
    pago.vencimiento_nuevo = nuevo
    lic.vencimiento = nuevo
    lic.save()
    pago.estado = 'APROBADO'
    pago.resuelto_en = timezone.now()
    pago.save()
    return pago


@transaction.atomic
def rechazar_pago(pago: PagoLicencia, motivo: str = '') -> PagoLicencia:
    pago = PagoLicencia.objects.select_for_update().get(pk=pago.pk)
    if pago.estado == 'PENDIENTE':
        pago.estado = 'RECHAZADO'
        pago.motivo_rechazo = (motivo or '').strip()[:500]
        pago.resuelto_en = timezone.now()
        pago.save()
    return pago
