import secrets
import uuid

from django.db import models


class Licencia(models.Model):
    """
    Licencia mensual del sistema (una sola fila).
    `vencimiento` es el día de corte (siempre día 5). Hay `dias_gracia` días
    después del corte antes de bloquear.
    """
    vencimiento = models.DateField(help_text="Fecha de corte (día 5 del mes)")
    dias_gracia = models.PositiveSmallIntegerField(default=3)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Licencia'

    def __str__(self):
        return f"Licencia vence {self.vencimiento}"


def _token():
    return secrets.token_urlsafe(32)


class PagoLicencia(models.Model):
    ESTADOS = [
        ('PENDIENTE', 'Pendiente'),
        ('APROBADO', 'Aprobado'),
        ('RECHAZADO', 'Rechazado'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    creado = models.DateTimeField(auto_now_add=True)
    comprobante = models.FileField(upload_to='licencia/comprobantes/%Y/%m/')
    numero_comprobante = models.CharField(max_length=60, blank=True, db_index=True)
    monto = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    nota = models.TextField(blank=True)
    subido_por = models.CharField(max_length=150, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default='PENDIENTE')
    token = models.CharField(max_length=64, unique=True, default=_token, editable=False)
    email_enviado = models.BooleanField(default=False)
    error_email = models.TextField(blank=True)
    resuelto_en = models.DateTimeField(null=True, blank=True)
    motivo_rechazo = models.TextField(blank=True)
    vencimiento_anterior = models.DateField(null=True, blank=True)
    vencimiento_nuevo = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['-creado']
        verbose_name = 'Pago de licencia'

    def __str__(self):
        return f"Pago {self.creado:%Y-%m-%d} ({self.estado})"
