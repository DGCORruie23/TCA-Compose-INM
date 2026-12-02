from django.http import JsonResponse
from django.db.models import Count, Avg, IntegerField, Q, Subquery
from django.db.models.functions import ExtractYear
from usuarios.models import Area, Registro, Periodo
from datetime import datetime

def mapa_datos(request):
    """
    Endpoint público de API para compartir los datos del mapa de seguimiento
    con otros sistemas.
    Devuelve un JSON con la estructura de visitas, acuerdos y avances
    agrupados por cada Oficina de Representación (OR) del INM.
    """
    try:
        consultarAreas = Area.objects.all()
        registros = Registro.objects.filter(
            periodo_id = Subquery(
                Periodo.objects.order_by('-id').values('id')[:1]
            )
        )
        
        registros_visitas = registros.values('area', 'fecha_inicio').annotate(
            total=Count('idRegistro'),
            pendiente=Count('idRegistro', filter=Q(estado="1")),
            atendido=Count('idRegistro', filter=Q(estado="2")),
            seguimiento=Avg('porcentaje_avance', output_field=IntegerField())
        ).order_by('area', 'fecha_inicio')

        ors_mapa = { area_.name.replace("OR ",""): [] for area_ in consultarAreas[:32]}

        for registro in registros_visitas:
            area_obj = consultarAreas.filter(idArea=registro['area']).first()
            if not area_obj:
                continue
            oficina_ = str(area_obj.name).replace("OR ","")
            or_map = str(area_obj.nickname).replace("OR ","")
            if oficina_ in ors_mapa:
                ors_mapa[oficina_].append({
                    'fecha': datetime.strftime(registro['fecha_inicio'], "%d/%m/%Y"),
                    'total': registro['total'],
                    'pendiente': registro['pendiente'],
                    'atendido': registro['atendido'],
                    'avance': registro['seguimiento'],
                    'or_map': or_map,
                })
                
        return JsonResponse(ors_mapa, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


def grafica_datos(request):
    """
    Endpoint de API para compartir los datos de la gráfica de barras,
    la tabla alineada por área y el resumen por año del último periodo registrado.
    """
    try:
        ultimo_periodo = Periodo.objects.order_by('-id').first()
        if not ultimo_periodo:
            return JsonResponse({
                "periodo": None,
                "primera_visita": None,
                "resumen_anios": [],
                "areas": [],
            })

        consultar_areas = {a.idArea: a for a in Area.objects.all()}
        registros = Registro.objects.filter(periodo_id=ultimo_periodo.id)

        # Agrupar por visita real (area, fecha_inicio, tipo_visita)
        registros_visitas = registros.values(
            'area', 'fecha_inicio', 'tipo_visita'
        ).annotate(
            total=Count('idRegistro'),
            pendiente=Count('idRegistro', filter=Q(estado="1")),
            atendido=Count('idRegistro', filter=Q(estado="2")),
        ).order_by('area', 'fecha_inicio')

        primera_visita = None
        visitas_por_anio = {}
        areas_map = {}

        for reg in registros_visitas:
            area_obj = consultar_areas.get(reg['area'])
            if not area_obj:
                continue

            fecha_ini = reg['fecha_inicio']
            if fecha_ini and (primera_visita is None or fecha_ini < primera_visita):
                primera_visita = fecha_ini

            anio = fecha_ini.year if fecha_ini else None
            if anio is not None:
                visitas_por_anio[anio] = visitas_por_anio.get(anio, 0) + 1

            area_name = str(area_obj.name).replace("OR ", "").strip()
            or_map = str(area_obj.nickname).replace("OR ", "").strip()

            if area_name not in areas_map:
                areas_map[area_name] = {
                    "area": area_name,
                    "or_map": or_map,
                    "visitas": 0,
                    "acuerdos": 0,
                    "atendidos": 0,
                    "pendientes": 0,
                }

            areas_map[area_name]["visitas"] += 1
            areas_map[area_name]["acuerdos"] += reg['total']
            areas_map[area_name]["atendidos"] += reg['atendido']
            areas_map[area_name]["pendientes"] += reg['pendiente']

        areas_list = []
        for item in areas_map.values():
            pct_exact = (item["atendidos"] / item["acuerdos"] * 100) if item["acuerdos"] > 0 else 0.0
            item["porcentaje_exacto"] = round(pct_exact, 2)
            item["porcentaje"] = round(pct_exact)
            areas_list.append(item)

        # Ordenar: mayor % avance -> más acuerdos -> orden alfabético
        areas_list.sort(key=lambda x: (-x["porcentaje"], -x["acuerdos"], x["area"].lower()))

        # Resumen por año del último periodo
        registros_years = registros.values(year=ExtractYear('fecha_inicio')).annotate(
            acuerdos=Count('idRegistro'),
            pendientes=Count('idRegistro', filter=Q(estado="1")),
            atendidos=Count('idRegistro', filter=Q(estado="2")),
        ).order_by('year')

        resumen_anios = []
        for ry in registros_years:
            acuerdos = ry['acuerdos']
            atendidos = ry['atendidos']
            avance = round((atendidos / acuerdos) * 100) if acuerdos > 0 else 0
            resumen_anios.append({
                "year": ry['year'],
                "visitas": visitas_por_anio.get(ry['year'], 0),
                "acuerdos": acuerdos,
                "atendidos": atendidos,
                "pendientes": ry['pendientes'],
                "avance": avance,
            })

        return JsonResponse({
            "periodo": {
                "id": ultimo_periodo.id,
                "desc": ultimo_periodo.desc,
            },
            "primera_visita": primera_visita.strftime("%Y-%m-%d") if primera_visita else None,
            "resumen_anios": resumen_anios,
            "areas": areas_list,
        })
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)
