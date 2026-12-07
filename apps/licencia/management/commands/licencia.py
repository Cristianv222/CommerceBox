from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.licencia.models import PagoLicencia
from apps.licencia.services import estado_licencia, obtener_licencia, siguiente_corte, hoy_ecuador


class Command(BaseCommand):
    help = ("Gestión manual de la licencia. Ej: "
            "`licencia estado` | `licencia extender` | `licencia hasta 2027-03-05`")

    def add_arguments(self, parser):
        parser.add_argument('accion', choices=['estado', 'extender', 'hasta'])
        parser.add_argument('fecha', nargs='?', help='YYYY-MM-DD (para "hasta")')

    def handle(self, accion, fecha=None, **opts):
        lic = obtener_licencia()
        if accion == 'extender':
            lic.vencimiento = siguiente_corte(max(hoy_ecuador(), lic.vencimiento))
            lic.save()
        elif accion == 'hasta':
            if not fecha:
                raise CommandError('Indica la fecha: licencia hasta 2027-03-05')
            lic.vencimiento = date.fromisoformat(fecha)
            lic.save()
        e = estado_licencia()
        self.stdout.write(f"Hoy (Ecuador): {hoy_ecuador()}")
        self.stdout.write(f"Corte: {e['vencimiento']}  |  Bloqueo desde: día siguiente a {e['fin_gracia']}")
        self.stdout.write(f"Fase: {e['fase']}")
        for p in PagoLicencia.objects.all()[:5]:
            self.stdout.write(f"  - {p.creado:%Y-%m-%d %H:%M} {p.estado} {p.subido_por} email={'ok' if p.email_enviado else p.error_email[:60]}")
