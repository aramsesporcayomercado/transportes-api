from celery import shared_task


# Cada domingo a las 23:00 mueve viajes completados a HistoricoViaje
@app.task
def archivar_viajes_semana():
    viajes_viejos = Viaje.objects.filter(
        status='completado',
        fecha_fin__lt=hace_7_dias
    )
    # INSERT en HistoricoViaje, DELETE de Viaje activo