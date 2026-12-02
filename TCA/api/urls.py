from django.urls import path
from api import views

app_name = 'api'

urlpatterns = [
    path('mapa-datos/', views.mapa_datos, name='mapa_datos'),
    path('grafica-datos/', views.grafica_datos, name='grafica_datos'),
]