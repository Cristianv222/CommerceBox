from django.urls import path

from . import views

app_name = 'licencia'

urlpatterns = [
    path('bloqueado/', views.bloqueado, name='bloqueado'),
    path('comprobante/', views.subir_comprobante, name='subir_comprobante'),
    path('revisar/<str:token>/', views.revisar_pago, name='revisar'),
    path('revisar/<str:token>/archivo/', views.archivo_comprobante, name='archivo'),
    path('ayuda/', views.ayuda, name='ayuda'),
]
