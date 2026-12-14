from datetime import datetime, date
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from usuarios.models import Registro, Acciones, Notificacion, Area, Rubro, UsuarioP, Periodo, TipoVisita
from django.db.models import Count, Q, Avg, IntegerField
from django.db.models.functions import ExtractYear, Substr
from django.http import HttpResponse
import openpyxl as opxl

@login_required
def opc_periodo(request):
    if request.method == 'GET':
        context = {
            'periodo_form': Periodo.objects.all(),
            'tipo_visita_form': TipoVisita.objects.all(),
        }
        return render(request, "estadistica/periodo.html", context)
    else:
        return render(request, "base/error404.html")

@login_required
def general(request):
    if request.method == 'POST':
        
        opc = [str(a.pk) for a in Periodo.objects.all()]
        opc_tv = [str(tv.pk) for tv in TipoVisita.objects.all()]

        seleccion = str(request.POST.get('periodo'))
        seleccion_tv = str(request.POST.get('tipo_visita'))

        if (seleccion not in opc) and (seleccion != 'all'):
            return render(request, "base/error404.html")

        userDataI = UsuarioP.objects.filter(user__username=request.user).first()
        
        registros = Registro.objects.filter(area=userDataI.OR)
        if seleccion in opc:
            registros = registros.filter(periodo__id=int(seleccion))
        if seleccion_tv in opc_tv:
            registros = registros.filter(tipo_visita__id=int(seleccion_tv))

        if userDataI.tipo == "1":
            registros = Registro.objects.all()
            if seleccion in opc:
                registros = registros.filter(periodo__id=int(seleccion))
            if seleccion_tv in opc_tv:
                registros = registros.filter(tipo_visita__id=int(seleccion_tv))
        
        consultarAreas = Area.objects.all()
        consultarRubros = Rubro.objects.all()

        # nombres_areas = [area.nickname for area in consultarAreas]
        # # lista_años = [str(año) for año in range(2020, datetime.now().year + 1)]
        # lista_años = range(2020, datetime.now().year + 1)

        # registros_OR = registros.values('area').annotate(total= Count('idRegistro'))
        # registros_OR_year = registros.values('area', year=ExtractYear('fecha_inicio')).annotate(total= Count('idRegistro')).order_by('area', 'year')

        # for registro in registros_OR:
        #     print(f"{consultarAreas.filter(idArea=registro['area']).first().name}  TOTAL {registro['total']}")

        # for registro in registros_OR_year:
        #     print(f"Área: {consultarAreas.filter(idArea=registro['area']).first().name}, Año: {registro['year']}, Total registros: {registro['total']}")
        
        registro_V_A = []
        visitasT = 0
        acuerdosT = 0
        pendientesT = 0
        atenditosT = 0


        #Tabla 1
        registros_visitas = registros.values('area', 'fecha_inicio', 'tipo_visita', 'tipo_visita__tipo', 'tipo_visita__id').annotate(
            total=Count('idRegistro'),
            pendiente=Count('idRegistro', filter=Q(estado="1")),
            atendido=Count('idRegistro', filter=Q(estado="2")),
            seguimiento = Avg('porcentaje_avance', output_field=IntegerField())
        ).order_by('area', 'fecha_inicio')

        ors_mapa = { area_.name.replace("OR ",""): [] for area_ in consultarAreas[:32]}

        for registro in registros_visitas:
            oficina_ = str(consultarAreas.filter(idArea=registro['area']).first().name).replace("OR ","")
            or_map = str(consultarAreas.filter(idArea=registro['area']).first().nickname).replace("OR ","")
            if oficina_ in ors_mapa:
                ors_mapa[oficina_].append({
                    'fecha': datetime.strftime(registro['fecha_inicio'], "%d/%m/%Y"),
                    'total': registro['total'],
                    'pendiente': registro['pendiente'],
                    'atendido': registro['atendido'],
                    'avance': registro['seguimiento'],
                    'or_map': or_map,
                    'tipo_visita_nombre': registro['tipo_visita__tipo'] or "N/A",
                    'tipo_visita_id': registro['tipo_visita__id'],
                    })
        
        # print(ors_mapa)

        for registro in registros_visitas:
            area_obj = consultarAreas.filter(idArea=registro['area']).first()
            registro_V_A.append({
                'area': str(area_obj.name).replace("OR ",""),
                'fecha': datetime.strftime(registro['fecha_inicio'], "%d/%m/%Y"),
                'total': registro['total'],
                'pendiente': registro['pendiente'],
                'atendido': registro['atendido'],
                'or_map': str(area_obj.nickname).replace("OR ",""),
                'fecha_iso': registro['fecha_inicio'].strftime("%Y-%m-%d"),
                'year': registro['fecha_inicio'].year,
                'tipo_visita_nombre': registro['tipo_visita__tipo'] or "N/A",
                'tipo_visita_id': registro['tipo_visita__id'],
            })

        # registros_years = registros.values( "fecha_inicio", year=ExtractYear('fecha_inicio')).annotate(
        #tabla 2
        registros_years = list(registros.values(year=ExtractYear('fecha_inicio')).annotate(
            total_registros=Count('idRegistro'),
            total_fechas_unicas=Count(Substr('claveAcuerdo', 4), distinct=True),
            total_pendi=Count('idRegistro', filter=Q(estado="1")), 
            total_aten=Count('idRegistro', filter=Q(estado="2")), 
            ).order_by('year'))

        visitas_por_anio = {}
        for item in registro_V_A:
            y = item['year']
            visitas_por_anio[y] = visitas_por_anio.get(y, 0) + 1

        for reg_year in registros_years:
            reg_year['total_fechas_unicas'] = visitas_por_anio.get(reg_year['year'], reg_year['total_fechas_unicas'])
        

        #tabla 3
        registros_rubros = (registros.values("rubro", year=ExtractYear('fecha_inicio'))
             .annotate(
                 total_unico=Count('rubro'),
                 atendidos=Count('rubro', filter=Q(estado="2")),
                 pendientes=Count('rubro', filter=Q(estado="1")),
             )
             .order_by("rubro", 'year'))

        col_años = [info['year'] for info in registros_years]

        rubros_map = {r.idRubro: r.tipo for r in consultarRubros}
        data_by_rubro = {}
        data_by_rubro_year_detail = {}

        for registro in registros_rubros:
            rubro = rubros_map.get(registro["rubro"])
            if not rubro:
                continue
            yearT = registro['year']
            total = registro['total_unico']
            aten = registro['atendidos']
            pend = registro['pendientes']

            if rubro not in data_by_rubro:
                data_by_rubro[rubro] = {
                    'por_anio': {year: 0 for year in col_años},
                    'total': 0,
                    'atendidos': 0,
                    'pendientes': 0,
                }
                data_by_rubro_year_detail[rubro] = {
                    year: {'atendidos': 0, 'pendientes': 0, 'total': 0}
                    for year in col_años
                }

            data_by_rubro[rubro]['por_anio'][yearT] = total
            data_by_rubro[rubro]['total'] += total
            data_by_rubro[rubro]['atendidos'] += aten
            data_by_rubro[rubro]['pendientes'] += pend

            data_by_rubro_year_detail[rubro][yearT] = {
                'atendidos': aten,
                'pendientes': pend,
                'total': aten + pend,
            }

        # Totales por columna para la tabla general de rubros
        tabla3_totales = {
            'por_anio': [sum(d['por_anio'][y] for d in data_by_rubro.values()) for y in col_años],
            'total': sum(d['total'] for d in data_by_rubro.values()),
            'atendidos': sum(d['atendidos'] for d in data_by_rubro.values()),
            'pendientes': sum(d['pendientes'] for d in data_by_rubro.values()),
        }

        # Diapositivas del carrusel: detalle de rubros por cada año
        tabla3_por_anio = []
        for year in col_años:
            filas_anio = []
            tot_aten_anio = 0
            tot_pend_anio = 0
            for rubro, detalle in data_by_rubro_year_detail.items():
                info_y = detalle[year]
                filas_anio.append({
                    'rubro': rubro,
                    'atendidos': info_y['atendidos'],
                    'pendientes': info_y['pendientes'],
                    'total': info_y['total'],
                })
                tot_aten_anio += info_y['atendidos']
                tot_pend_anio += info_y['pendientes']
            tabla3_por_anio.append({
                'year': year,
                'filas': filas_anio,
                'totales': {
                    'atendidos': tot_aten_anio,
                    'pendientes': tot_pend_anio,
                    'total': tot_aten_anio + tot_pend_anio,
                },
            })

        # Datos para el carrusel de rubros por oficina (por año o por visita)
        areas_map = {a.idArea: str(a.name).replace("OR ", "").strip() for a in consultarAreas}
        registros_oficina_rubro = (
            registros.values('area', 'rubro', 'fecha_inicio')
            .annotate(
                atendidos=Count('idRegistro', filter=Q(estado="2")),
                pendientes=Count('idRegistro', filter=Q(estado="1")),
            )
            .order_by('area', 'fecha_inicio', 'rubro')
        )

        rubros_por_oficina = {}
        for row in registros_oficina_rubro:
            oficina_nombre = areas_map.get(row['area'])
            rubro_nombre = rubros_map.get(row['rubro'])
            fecha_ini = row['fecha_inicio']
            if not oficina_nombre or not rubro_nombre or not fecha_ini:
                continue

            if oficina_nombre not in rubros_por_oficina:
                rubros_por_oficina[oficina_nombre] = []

            aten = row['atendidos']
            pend = row['pendientes']
            rubros_por_oficina[oficina_nombre].append({
                'rubro': rubro_nombre,
                'fecha': fecha_ini.strftime("%d/%m/%Y"),
                'fecha_iso': fecha_ini.strftime("%Y-%m-%d"),
                'year': fecha_ini.year,
                'atendidos': aten,
                'pendientes': pend,
                'total': aten + pend,
            })

        rubros_por_oficina = dict(sorted(rubros_por_oficina.items(), key=lambda x: x[0]))

        for registro in registros_years:
            visitasT += registro['total_fechas_unicas']
            acuerdosT += registro['total_registros']
            pendientesT += registro['total_pendi']
            atenditosT += registro['total_aten']
        
        context = {
            "tabla1" : registro_V_A,
            "tabla2" : registros_years,
            "tabla3" : data_by_rubro,
            "tabla3_totales": tabla3_totales,
            "tabla3_por_anio": tabla3_por_anio,
            "rubros_por_oficina": rubros_por_oficina,
            "visitas": len(registro_V_A),
            "acuerdos": acuerdosT,
            # "years": lista_años,
            "years": col_años,
            "seleccion": seleccion,
            "usuario": userDataI,
            "mapa": ors_mapa,
        }

        return render(request, "estadistica/informacion.html", context)
    
    else:
        return render(request, "base/error404.html")

@login_required
def pendientes(request):
    if(request.method == "GET"):

        opc = [str(a.pk) for a in Periodo.objects.all() ]
        userDataI = UsuarioP.objects.filter(user__username=request.user).first()

        registros = Registro.objects.filter(area=userDataI.OR, estado="1").order_by('fecha_inicio')
        # registros = Registro.objects.filter(area=userDataI.OR)
        if userDataI.tipo == "1":
            registros = Registro.objects.filter(estado="1").order_by('fecha_inicio')
            # registros = Registro.objects.all()

        # if userDataI.tipo == "1":
        #     registros = Registro.objects.all()
        
        workbook = opxl.Workbook()
        worksheet = workbook.active
            
        for valor in registros:

            oficina = valor.claveAcuerdo.split("/")
            fecha = valor.fecha_inicio.strftime("%Y")
            clave = valor.claveAcuerdo
            rubro = (valor.rubro.first()).tipo
            hallazgo = (valor.accionR.first()).antecedente
            descripcion = (valor.accionR.first()).descripcion
            avance = valor.porcentaje_avance

            areas1 = ", ".join([area.nickname for area in (valor.accionR.first()).area2.all()])

            # areal = ", ".join([area.nickname for area in valor.accionR])

            # print(f"OR:{oficina[1]} -- {fecha} -- CLAVE:{clave} -- {rubro[:5]} -- {descripcion} -- {avance}")
            worksheet.append([oficina[1], fecha, clave, rubro, hallazgo, descripcion, avance, areas1])
        
        worksheet.append(['Numero de Acuerdos Pendientes: ', registros.count()])

        response = HttpResponse(content = opxl.writer.excel.save_virtual_workbook(workbook), content_type='application/vnd.ms-excel')
        response['Content-Disposition'] = 'attachment; filename= "Acuerdos_Pendientes_a_{fecha1}.xlsx"'.format(fecha1 = date.today())

        return response

        # redirect("estadistica_p")
    
    else:
        return render(request, "base/error404.html")

@login_required
def acuerdosAll(request):
    if(request.method == "GET"):

        opc = [str(a.pk) for a in Periodo.objects.all() ]
        userDataI = UsuarioP.objects.filter(user__username=request.user).first()
        seleccion = request.GET.get('periodo')

        registros = Registro.objects.filter(area=userDataI.OR).order_by('fecha_inicio')
        if seleccion in opc:
            registros = registros.filter(periodo__id=int(seleccion))

        if userDataI.tipo == "1":
            registros = Registro.objects.all().order_by('fecha_inicio')
            if seleccion in opc:
                registros = registros.filter(periodo__id=int(seleccion))
        
        workbook = opxl.Workbook()
        worksheet = workbook.active
            
        for valor in registros:

            oficina = valor.claveAcuerdo.split("/")
            fecha = valor.fecha_inicio.strftime("%Y")
            clave = valor.claveAcuerdo
            rubro = (valor.rubro.first()).tipo
            hallazgo = (valor.accionR.first()).antecedente
            descripcion = (valor.accionR.first()).descripcion
            avance = valor.porcentaje_avance

            areas1 = ", ".join([area.nickname for area in (valor.accionR.first()).area2.all()])

            worksheet.append([oficina[1], fecha, clave, rubro, hallazgo, descripcion, avance, areas1])
        
        worksheet.append(['Numero de Acuerdos Pendientes: ', registros.count()])

        response = HttpResponse(content = opxl.writer.excel.save_virtual_workbook(workbook), content_type='application/vnd.ms-excel')
        response['Content-Disposition'] = 'attachment; filename= "Acuerdos_Totales_a_{fecha1}.xlsx"'.format(fecha1 = date.today())

        return response

        # redirect("estadistica_p")
    
    else:
        return render(request, "base/error404.html")